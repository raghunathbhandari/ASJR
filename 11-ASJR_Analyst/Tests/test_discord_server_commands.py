"""Offline authorization and command parsing tests (no VPS execution)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ASJR_Analyst.Utils import discord_server_commands as c


USER = "123456789"
CHANNEL = "567"
GUILD = "890"


class TestDiscordServerCommands(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        # !runSCommand tests already owns the production flock. Offline
        # authorization tests must never contend with its live lock.
        self.lock_patch = patch.object(c, "LOCK_PATH", self.root / "test_scommand.lock")
        self.lock_patch.start()
        self.addCleanup(self.lock_patch.stop)
        (self.root / "ASJR_Analyst" / "DataLake").mkdir(parents=True)
        self.kw = {
            "is_admin": True, "guild_id": GUILD, "channel_id": CHANNEL,
            "repo_root": self.root, "allowed_ids": {USER},
            "allowed_channels": {CHANNEL},
        }

    def tearDown(self):
        self.temp.cleanup()

    def run_command(self, text, user=USER, **updates):
        kw = dict(self.kw)
        kw.update(updates)
        return c.run_scommand(text, user, **kw)

    @patch.object(c, "_run")
    def test_requires_explicit_user_id(self, shell):
        self.assertIn("DENIED", self.run_command("!runSCommand version", "999"))
        shell.assert_not_called()

    @patch.object(c, "_run")
    def test_requires_administrator_permission(self, shell):
        self.assertIn("DENIED", self.run_command(
            "!runSCommand version", is_admin=False))
        shell.assert_not_called()

    @patch.object(c, "_run")
    def test_fails_closed_in_dm(self, shell):
        self.assertIn("DENIED", self.run_command(
            "!runSCommand version", guild_id=None))
        shell.assert_not_called()

    @patch.object(c, "_run")
    def test_channel_lock(self, shell):
        self.assertIn("DENIED", self.run_command(
            "!runSCommand version", channel_id="unapproved"))
        shell.assert_not_called()

    @patch.object(c, "_run")
    def test_shell_injection_and_arbitrary_script_denied(self, shell):
        for payload in (
            "!runSCommand bash -c id",
            "!runSCommand sudo",
            "!runSCommand version; rm -rf /",
            "!runSCommand tests && rm -rf /",
            "!runSCommand rvol --repo /tmp",
            "!runSCommand python -c print(1)",
        ):
            with self.subTest(payload=payload):
                self.assertIn("DENIED", self.run_command(payload))
        # The logs parser rejects a path as invalid syntax (USAGE), without
        # reading arbitrary files or calling a subprocess.
        self.assertIn("USAGE", self.run_command(
            "!runSCommand logs ../../etc/passwd"))
        shell.assert_not_called()

    @patch.object(c, "_run", return_value=(0, "clean"))
    def test_allowed_git_status_fixed_argv(self, shell):
        result = self.run_command("!runSCommand git")
        self.assertIn("exit=0", result)
        argv = shell.call_args.args[0]
        self.assertEqual(argv, ["git", "status", "--short", "--untracked-files=no"])

    @patch.object(c, "_run", return_value=(0, "OK"))
    def test_only_fixed_rvol_script(self, shell):
        self.assertIn("exit=0", self.run_command("!runSCommand rvol"))
        argv = shell.call_args.args[0]
        self.assertEqual(argv[-2:], ["RudraScanner/scan_now.py", "--rvol-status"])

    @patch.object(c, "_run", return_value=(0, "BRIDGE INSTALL | SUCCESS"))
    def test_bridge_start_fixed_admin_operation(self, shell):
        self.assertIn("BRIDGE-START", self.run_command("!runSCommand bridge-start"))
        self.assertEqual(shell.call_args.args[0][-1], "RudraScanner/ResearchBridge/install_bridge.py")

    @patch.object(c, "_run", return_value=(0, "active"))
    def test_bridge_status_fixed_admin_operation(self, shell):
        self.assertIn("exit=0", self.run_command("!runSCommand bridge-status"))
        self.assertEqual(shell.call_args.args[0], ["systemctl", "is-active", "asjr-research-bridge.service"])

    @patch.object(c, "_run", return_value=(0, ""))
    def test_tmux_status(self, shell):
        self.assertIn("RUNNING", self.run_command("!runSCommand bot"))
        self.assertEqual(shell.call_args.args[0],
                         ["tmux", "has-session", "-t", "trading_bot"])

    def test_logs_redact_secrets_and_reject_overlarge_count(self):
        day = self.root / "ASJR_Analyst" / "DataLake" / "2026-10-14"
        reports = day / "reports"
        reports.mkdir(parents=True)
        (reports / "asjr_pipeline_20261014_120000_BST.log").write_text(
            "RUDRA-PREMARKET | WAP ready\n"
            "DISCORD_TOKEN=do-not-disclose\n"
            "ERROR | timeout\n", encoding="utf-8")
        r = self.run_command("!runSCommand logs all 10")
        self.assertIn("WAP ready", r)
        self.assertNotIn("do-not-disclose", r)
        self.assertIn("[redacted sensitive line]", r)
        self.assertIn("DENIED", self.run_command("!runSCommand logs all 999"))

    def test_list_only_permitted_subfolder(self):
        self.assertIn("USAGE", self.run_command(
            "!runSCommand files private"))
        state = self.root / "ASJR_Analyst" / "state"
        state.mkdir()
        (state / "state.json").write_text("{}")
        self.assertIn("state.json", self.run_command(
            "!runSCommand files state"))

    def test_empty_id_allowlist_denied(self):
        self.assertIn("DENIED", self.run_command(
            "!runSCommand help", allowed_ids=set()))

    @patch.object(c, "_run", return_value=(0, "OK"))
    def test_orderflow_fixed_lifecycle(self, shell):
        for action in ("start", "migrate", "off", "status", "logs"):
            self.assertIn("exit=0", self.run_command("!runSCommand orderflow-"+action))
            self.assertEqual(shell.call_args.args[0], ["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", action])
        for action in ("start", "status", "restart"):
            self.assertIn("exit=0", self.run_command("!runSCommand gateway-"+action))
            self.assertEqual(shell.call_args.args[0], ["/bin/bash", "ASJR_OrderFlow_v1/gateway.sh", action])
        shell.reset_mock()
        self.assertIn("DENIED", self.run_command("!runSCommand orderflow-start", "999"))
        self.assertIn("DENIED", self.run_command("!runSCommand gateway-start arbitrary"))
        shell.assert_not_called()

    @patch.object(c, "_run", return_value=(2, "GATEWAY | NOT READY"))
    def test_gateway_restart_fixed_timeout_and_denial(self, shell):
        result = self.run_command("!runSCommand gateway-restart")
        self.assertIn("exit=2", result)
        self.assertIn("NOT READY", result)
        self.assertEqual(shell.call_args.args[0],
                         ["/bin/bash", "ASJR_OrderFlow_v1/gateway.sh", "restart"])
        self.assertEqual(shell.call_args.kwargs["timeout"], 85)
        shell.reset_mock()
        self.assertIn("DENIED", self.run_command("!runSCommand gateway-restart", "999"))
        self.assertIn("DENIED", self.run_command("!runSCommand gateway-restart --force"))
        shell.assert_not_called()
        self.assertIn("gateway-restart", self.run_command("!runSCommand help"))

    @patch.object(c, "_run")
    def test_orderflow_restart_sequence(self, shell):
        gateway = (0, "GATEWAY | PORT 4002 LISTENING | API handshake not tested")
        bot = (0, "ORDERFLOW | TMUX RUNNING\nORDERFLOW | connection=CONNECTED")
        shell.side_effect = [gateway, bot, (0, "STOPPED"), (0, "STARTED"),
                             gateway, bot, (0, "API connection ready")]
        result = self.run_command("!runSCommand orderflow-restart")
        self.assertIn("BOT RESTARTED", result)
        self.assertIn("API connection ready", result)
        self.assertEqual([x.args[0][1:] for x in shell.call_args_list], [
            ["ASJR_OrderFlow_v1/gateway.sh", "status"],
            ["ASJR_OrderFlow_v1/bot.sh", "status"],
            ["ASJR_OrderFlow_v1/bot.sh", "off"],
            ["ASJR_OrderFlow_v1/bot.sh", "start"],
            ["ASJR_OrderFlow_v1/gateway.sh", "status"],
            ["ASJR_OrderFlow_v1/bot.sh", "status"],
            ["ASJR_OrderFlow_v1/bot.sh", "logs"]])

    @patch.object(c, "time")
    @patch.object(c, "_run")
    def test_orderflow_restart_gateway_unready_never_stops_bot(self, shell, clock):
        gateway = (0, "GATEWAY | PORT 4002 NOT LISTENING")
        bot = (0, "ORDERFLOW | TMUX RUNNING")
        shell.side_effect = [gateway, bot, (0, "starting"), gateway,
                             gateway, gateway, gateway, bot, (0, "no logs")]
        result = self.run_command("!runSCommand orderflow-restart")
        self.assertIn("GATEWAY NOT READY", result)
        self.assertFalse(any(x.args[0][1:]==["ASJR_OrderFlow_v1/bot.sh","off"]
                             for x in shell.call_args_list))

    @patch.object(c, "_run")
    def test_orderflow_restart_does_not_start_if_stop_fails(self, shell):
        gateway = (0, "GATEWAY | PORT 4002 LISTENING")
        bot = (0, "ORDERFLOW | TMUX RUNNING")
        shell.side_effect = [gateway, bot, (1, "STOP PENDING"),
                             gateway, bot, (0, "no logs")]
        self.assertIn("BOT STOP FAILED", self.run_command("!runSCommand orderflow-restart"))
        self.assertFalse(any(x.args[0][1:]==["ASJR_OrderFlow_v1/bot.sh","start"]
                             for x in shell.call_args_list))

    @patch.object(c, "_run")
    def test_orderflow_restart_authorization_and_args(self, shell):
        self.assertIn("DENIED", self.run_command("!runSCommand orderflow-restart", "999"))
        self.assertIn("DENIED", self.run_command("!runSCommand orderflow-restart --force"))
        shell.assert_not_called()

    @patch.object(c, "_run", return_value=(2,"ASJR HEALTH CHECK | FAIL"))
    def test_healthcheck_fixed_readonly_command(self,shell):
        self.assertIn("FAIL",self.run_command("!runSCommand orderflow-healthcheck"))
        self.assertEqual(shell.call_args.args[0],[str(c.PYTHON),"ASJR_OrderFlow_v1/diagnostics.py","--compact"])
        shell.reset_mock()
        self.assertIn("DENIED",self.run_command("!runSCommand orderflow-healthcheck --fix"))
        self.assertIn("DENIED",self.run_command("!runSCommand orderflow-healthcheck","999"))
        shell.assert_not_called()

    @patch.object(c,"_run",return_value=(0,"ASJR RESOLVE & RECHECK"))
    def test_resolve_fixed_command(self,shell):
        self.assertIn("RESOLVE",self.run_command("!runSCommand orderflow-resolve"))
        self.assertEqual(shell.call_args.args[0],[str(c.PYTHON),"ASJR_OrderFlow_v1/recovery.py","--compact"])
        shell.reset_mock()
        self.assertIn("DENIED",self.run_command("!runSCommand orderflow-resolve --force"))
        self.assertIn("DENIED",self.run_command("!runSCommand orderflow-resolve","999"))
        shell.assert_not_called()

    @patch.object(c,"_run",return_value=(0,"WATCHDOG | active"))
    def test_watchdog_commands(self,shell):
        self.assertIn("WATCHDOG",self.run_command("!runSCommand watchdog-status"))
        self.assertEqual(shell.call_args.args[0],["/bin/bash","ASJR_OrderFlow_v1/watchdog.sh","status"])
        self.assertIn("DENIED",self.run_command("!runSCommand watchdog-status --force"))

    def test_generic_command_help(self):
        self.assertIn("Read-only", self.run_command("!runSCommand help"))


if __name__ == "__main__":
    unittest.main()
