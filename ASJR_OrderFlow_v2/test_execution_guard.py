import unittest
from execution_guard import execute, validate_command

RID = '12345678-1234-4123-8123-123456789abc'
BASE = dict(action='open', symbol='MES', confirmed=True, request_id=RID,
            conId=42, quantity=1, side='BUY', kind='LIMIT', entry=100, tp=115, sl=90)

class Collector:
    selected = 'MES'
    demo = False
    market = dict(status='RECEIVING', age=1, demo=False, contract='MESZ6')
    def snapshot(self, symbol, minutes):
        return self.market

class Owner:
    enabled = True
    def __init__(self): self.calls = []
    def chart_contract(self, symbol): return 42, 'MESZ6', object()
    async def command(self, data):
        self.calls.append(data)
        return {'outcome': 'pending'}

class Tests(unittest.IsolatedAsyncioTestCase):
    def test_mes_quantity(self):
        for n in (0, 2, True, 1.0, '1', None):
            with self.subTest(n=n), self.assertRaises(ValueError):
                validate_command(dict(BASE, quantity=n))
        self.assertEqual(validate_command(BASE)['quantity'], 1)
        self.assertEqual(validate_command(dict(BASE, symbol='COHR', quantity=5))['quantity'], 5)

    def test_confirmation_and_identity(self):
        for changes in (dict(confirmed=False), dict(conId=0), dict(request_id='bad'),
                        dict(symbol='SPY'), dict(action='unknown'), dict(sl=110), dict(tp=float('nan'))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_command(dict(BASE, **changes))

    async def test_disabled_and_demo(self):
        o, c = Owner(), Collector()
        with self.assertRaises(ValueError): await execute(o,c,BASE,False)
        c.demo=True
        with self.assertRaises(ValueError): await execute(o,c,BASE,True)
        self.assertEqual(o.calls, [])

    async def test_stale_and_contract_mismatch(self):
        o,c=Owner(),Collector()
        for changes in (dict(status='ERROR'),dict(age=31),dict(contract='MESH7')):
            c.market=dict(Collector.market,**changes)
            with self.assertRaises(ValueError): await execute(o,c,BASE,True)
        self.assertEqual(o.calls,[])

    async def test_delegate_once_and_keep_pending(self):
        o,c=Owner(),Collector()
        self.assertEqual(await execute(o,c,BASE,True),{'outcome':'pending'})
        self.assertEqual(o.calls,[BASE])

    async def test_no_resend_on_failure(self):
        o,c=Owner(),Collector()
        async def fail(data):
            o.calls.append(data)
            raise TimeoutError()
        o.command=fail
        with self.assertRaises(TimeoutError): await execute(o,c,BASE,True)
        self.assertEqual(o.calls,[BASE])

    async def test_dynamic_exact_registered_contract(self):
        o,c=Owner(),Collector()
        o.supports_symbol=lambda s:s=="NVDA"
        o.chart_contract=lambda s:(101,"NVDA",object())
        c.selected="NVDA"
        c.market=dict(status="RECEIVING",age=1,demo=False,data_mode="candles",con_id=101,contract="NVDA")
        data=dict(BASE,symbol="NVDA",conId=101,quantity=5)
        await execute(o,c,data,True)
        self.assertEqual(o.calls,[data])
        c.market["con_id"]=102
        with self.assertRaises(ValueError):await execute(o,c,data,True)
        self.assertEqual(o.calls,[data])
    async def test_management_available_with_stale_market(self):
        o,c=Owner(),Collector();c.market=dict(status='ERROR')
        data=dict(BASE,action='cancel',order_id=7,expected_role='ENTRY')
        await execute(o,c,data,True)
        self.assertEqual(o.calls,[data])
        c.selected='MNQ'
        with self.assertRaises(ValueError): await execute(o,c,data,True)
        self.assertEqual(len(o.calls),1)

if __name__ == '__main__': unittest.main()
