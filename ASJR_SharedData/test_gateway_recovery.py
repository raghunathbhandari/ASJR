"""Offline Gateway preflight tests; no real broker or process operations."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from ASJR_OrderFlow_v1 import gateway_recovery as g


class GatewayRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_managed_calls_fixed_ensure_every_retry(self):
        with patch.dict(os.environ, {"OF_IB_HOST":"127.0.0.1","OF_IB_PORT":"4002"}), patch.object(g, "_command", new=AsyncMock(side_effect=[False, True])) as run:
            self.assertFalse(await g.ensure_gateway(g.MANAGED_RUNTIME))
            self.assertTrue(await g.ensure_gateway(g.MANAGED_RUNTIME))
            self.assertEqual([x.args for x in run.await_args_list], [("ensure",), ("ensure",)])

    async def test_remote_or_test_runtime_never_managed(self):
        with patch.object(g, "_command", new=AsyncMock()) as run:
            with patch.dict(os.environ, {"OF_IB_HOST":"192.0.2.1","OF_IB_PORT":"4002"}):
                self.assertTrue(await g.ensure_gateway(g.MANAGED_RUNTIME))
                await g.acknowledge_gateway(g.MANAGED_RUNTIME)
            self.assertTrue(await g.ensure_gateway(Path("/tmp/test-runtime")))
            run.assert_not_awaited()

    async def test_handshake_acknowledges_only_managed_runtime(self):
        with patch.dict(os.environ, {"OF_IB_HOST":"127.0.0.1","OF_IB_PORT":"4002"}), patch.object(g, "_command", new=AsyncMock()) as run:
            await g.acknowledge_gateway(g.MANAGED_RUNTIME)
            run.assert_awaited_once_with("acknowledge")

    async def test_fixed_argv_and_timeout(self):
        with patch.object(g.subprocess, "run", return_value=SimpleNamespace(returncode=2, stdout="GATEWAY AUTO | WAIT")) as run:
            self.assertFalse(await g._command("ensure"))
            self.assertEqual(run.call_args.args[0], ["/bin/bash", str(g.SCRIPT), "ensure"])
            self.assertEqual(run.call_args.kwargs["timeout"], 85)

    async def test_command_failure_does_not_connect(self):
        with patch.object(g.subprocess, "run", side_effect=OSError):
            self.assertFalse(await g._command("ensure"))


class GatewayShellTests(unittest.TestCase):
    """Exercise the actual shell state machine in a disposable fake runtime."""
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.trace = self.root / "trace"
        self.trace.touch()
        self.launcher = self.root / "ibcstart.sh"
        self.launcher.touch()
        self.launcher.chmod(0o700)
        dispatcher = self.bin / "fake"
        dispatcher.write_text("""#!/bin/bash
set -eu
name=${0##*/}
case "$name" in
 ss) if [[ -e "$FAKE_ROOT/port" ]]; then echo "LISTEN fixture"; fi ;;
 date) echo 100000 ;;
 sleep) echo "sleep $*" >> "$FAKE_ROOT/trace" ;;
 pgrep) exit 1 ;;
 fake-python) [[ ! -e "$FAKE_ROOT/maintenance" ]] ;;
 systemctl)
   if [[ "$1" == is-active ]]; then
     [[ "${@: -1}" == ibgateway.slice && -e "$FAKE_ROOT/slice" ]]
   elif [[ "$1" == stop ]]; then
     echo "stop slice" >> "$FAKE_ROOT/trace"
     rm -f "$FAKE_ROOT/slice" "$FAKE_ROOT/port"
   else exit 2; fi ;;
 tmux)
   case "$1" in
     has-session) [[ "${@: -1}" == '=ibgateway' && -e "$FAKE_ROOT/session" ]] ;;
     kill-session) echo "kill session" >> "$FAKE_ROOT/trace"; rm -f "$FAKE_ROOT/session" ;;
     new-session)
       echo "start session" >> "$FAKE_ROOT/trace"
       touch "$FAKE_ROOT/session" "$FAKE_ROOT/slice"
       if [[ ! -e "$FAKE_ROOT/auth" ]]; then touch "$FAKE_ROOT/port"; fi ;;
     *) exit 2 ;;
   esac ;;
 *) exit 2 ;;
esac
""")
        dispatcher.chmod(0o700)
        for name in ("ss", "date", "sleep", "pgrep", "fake-python", "systemctl", "tmux"):
            (self.bin / name).symlink_to(dispatcher)
        source = g.SCRIPT.read_text()
        source = source.replace("/root/trading/ASJR_OrderFlow_runtime", str(self.runtime))
        source = source.replace("/root/ibc/scripts/ibcstart.sh", str(self.launcher))
        source = source.replace("/root/trading/venv_new/bin/python", str(self.bin/"fake-python"))
        source = source.replace("/tmp/.X99-lock", str(self.root/"X99-lock"))
        source = source.replace("/tmp/.X11-unix/X99", str(self.root/"X99-socket"))
        self.script = self.root / "gateway.sh"
        self.script.write_text(source)
        self.env = dict(os.environ, PATH=str(self.bin)+os.pathsep+os.environ["PATH"], FAKE_ROOT=str(self.root))

    def call(self, action="ensure"):
        import subprocess
        return subprocess.run(["/bin/bash", str(self.script), action], env=self.env,
                              text=True, capture_output=True, timeout=5)

    def touch(self, *names):
        for name in names:
            (self.root/name).touch()

    def test_healthy_port_no_restart(self):
        self.touch("port", "session", "slice")
        self.assertEqual(self.call().returncode, 0)
        self.assertEqual(self.trace.read_text(), "")

    def test_down_stale_session_clean_restart_then_handshake_ack(self):
        self.touch("session", "slice")
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual(self.trace.read_text().splitlines(),
                         ["stop slice", "kill session", "sleep 5", "start session", "sleep 10"])
        state = self.runtime/"gateway-auto-recovery.state"
        self.assertTrue(state.is_file())
        self.assertEqual(self.call("acknowledge").returncode, 0)
        self.assertFalse(state.exists())

    def test_authentication_grace_no_restart_loop(self):
        self.touch("auth")
        self.assertEqual(self.call().returncode, 2)
        prior = self.trace.read_text()
        result = self.call()
        self.assertEqual(result.returncode, 2)
        self.assertIn("allow login/authentication", result.stdout)
        self.assertEqual(self.trace.read_text(), prior)

    def test_maintenance_and_manual_hold(self):
        self.touch("maintenance")
        self.assertEqual(self.call().returncode, 1)
        (self.root/"maintenance").unlink()
        (self.runtime/"gateway_auto_hold").touch()
        self.assertEqual(self.call().returncode, 1)
        self.assertEqual(self.trace.read_text(), "")

    def test_budget_and_residual_lock(self):
        state = self.runtime/"gateway-auto-recovery.state"
        state.write_text("3 99000\n")
        self.assertEqual(self.call().returncode, 2)
        self.assertEqual(self.trace.read_text(), "")
        state.unlink()
        self.touch("X99-lock")
        result = self.call()
        self.assertEqual(result.returncode, 1, result.stdout+result.stderr)
        self.assertNotIn("start session", self.trace.read_text())


if __name__ == "__main__":
    unittest.main()
