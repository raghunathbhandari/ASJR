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


if __name__ == "__main__":
    unittest.main()
