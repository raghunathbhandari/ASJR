# ASJR OrderFlow V2 — MckV2.0

Separate development project. Existing ASJR_OrderFlow_v1 stays operational and remains our reference; no runtime integration yet. Paper only. Do not start a second IBKR collector, historical worker or execution owner. Do not copy private databases, runtime logs or credentials.

- `v2_state.py`: P1a offline publication cache.
- `test_v2_state.py`: isolated unit tests.
- `docs/13_ORDERFLOW_V2_MCKV2_PLAN.md`: authoritative V2 plan and progress.

Run offline tests from this folder: `python -m unittest test_v2_state -v`. P0 runtime baseline, P1b incremental aggregation and P1c integration are pending. No installation, deployment or service restart required.
