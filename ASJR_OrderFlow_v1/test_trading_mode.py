"""Mode validation cannot change gateway, account, journal or execution state."""
import asyncio
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock,patch
from visual_trading import VisualTrading

class TradingModeTests(unittest.IsolatedAsyncioTestCase):
    def owner(self):
        v=VisualTrading.__new__(VisualTrading)
        v.enabled=True
        v.account="DU123"
        v.lock=asyncio.Lock()
        v.unresolved=lambda:[]
        v.ib=NS(managedAccounts=lambda:["DU123"],openTrades=lambda:[])
        return v

    async def test_live_always_blocked_without_broker_call(self):
        v=self.owner()
        with patch("paper_account.broker",new_callable=AsyncMock) as broker:
            result=await v.validate_trading_mode("LIVE")
            broker.assert_not_awaited()
        self.assertFalse(result["valid"])
        self.assertFalse(result["switch_ready"])
        self.assertTrue(v.enabled)

    async def test_paper_verified_flat_only(self):
        v=self.owner()
        with patch("paper_account.broker",new=AsyncMock(return_value=([],[]))):
            result=await v.validate_trading_mode("PAPER")
        self.assertTrue(result["valid"])
        self.assertTrue(result["account_verified"])
        self.assertFalse(result["switch_ready"])

    async def test_positions_orders_and_unresolved_block(self):
        v=self.owner()
        v.unresolved=lambda:[("pending",)]
        with patch("paper_account.broker",new=AsyncMock(return_value=([object()],[object()]))):
            result=await v.validate_trading_mode("PAPER")
        self.assertFalse(result["valid"])
        self.assertEqual(len(result["blockers"]),3)

    async def test_wrong_account_fails_closed(self):
        v=self.owner()
        v.ib.managedAccounts=lambda:["U123"]
        with patch("paper_account.broker",new=AsyncMock(return_value=([],[]))):
            result=await v.validate_trading_mode("PAPER")
        self.assertFalse(result["valid"])
        self.assertFalse(result["account_verified"])

    async def test_disconnected_or_disabled_blocks(self):
        v=self.owner()
        with patch("paper_account.broker",new=AsyncMock(side_effect=TimeoutError)):
            self.assertFalse((await v.validate_trading_mode("PAPER"))["valid"])
        v.enabled=False
        with patch("paper_account.broker",new_callable=AsyncMock) as broker:
            self.assertFalse((await v.validate_trading_mode("PAPER"))["valid"])
            broker.assert_not_awaited()

    async def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            await self.owner().validate_trading_mode("live")

if __name__=="__main__":unittest.main()
