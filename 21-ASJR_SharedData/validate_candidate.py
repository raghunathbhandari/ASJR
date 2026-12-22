"""Run existing import regression fixtures against the isolated V2 candidate.

Compatibility aliases exist only inside this offline test interpreter.
Production V1 imports and startup scripts remain unchanged.
"""
import importlib
import sys
import unittest
from pathlib import Path

MODULES=["collector","engine","gapfill","futuresfeed","tickbackfill","referencefill","december_ohlcv","resource_guard","chartarchive","sessionprofiles","swingprofile","maintenance","institutional_data"]
SUITES=["test_gapfill","test_tickbackfill","test_referencefill","test_futuresfeed",
        "test_futures_tick","test_december_ohlcv","test_chartarchive",
        "test_sessionprofiles","test_swingprofile","test_incremental_flow",
        "test_profile_memo","test_institutional_data","test_maintenance","test_watchlist"]

def main():
    root=Path(__file__).resolve().parent.parent
    sys.path.insert(0,str(root/"ASJR_OrderFlow_v1"))
    for name in MODULES:
        sys.modules[name]=importlib.import_module("ASJR_SharedData."+name)
    loader=unittest.TestLoader()
    suite=loader.loadTestsFromNames(SUITES+["ASJR_SharedData.test_candidate","ASJR_SharedData.test_live_writer","ASJR_SharedData.test_coordination","ASJR_SharedData.test_history_session","ASJR_SharedData.test_reconnect","ASJR_SharedData.test_gateway_recovery","ASJR_SharedData.test_health","ASJR_SharedData.test_replay","ASJR_SharedData.test_repair","ASJR_SharedData.test_integration","ASJR_SharedData.test_startup","ASJR_SharedData.test_recovery_mode","ASJR_SharedData.test_chart_analytics","ASJR_SharedData.test_ticker_registry","ASJR_SharedData.test_candle_worker","ASJR_SharedData.test_multi_ticker_import","ASJR_SharedData.test_secondary_chart","ASJR_SharedData.test_execution_rules","ASJR_SharedData.test_paper_market","ASJR_SharedData.test_activate_secondary_pilot","ASJR_SharedData.test_recovered_capture"])
    suite.addTests(loader.discover(str(root/"ASJR_OrderFlow_v1"/"tests"),pattern="test_engine.py"))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    print("SHARED IMPORT CANDIDATE | cases=%d | failures=%d | errors=%d" %
          (result.testsRun,len(result.failures),len(result.errors)))
    # Report the independent synthetic benchmark even when a fixture fails.
    # Neither result can hide a failed release gate.
    from .benchmark_import import main as benchmark
    benchmark()
    return 0 if result.wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(main())
