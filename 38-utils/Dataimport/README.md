# ASJR Data Import

Historical IBKR research data importer, relocated from the repository root. Existing data loaders and cache directories remain in Backtesting.

Run from ASJR repository root:

```bash
python3 utils/Dataimport/IBKR_import.py --help
python3 utils/Dataimport/IBKR_import.py --interval 5m --years 1
```

The importer requires the appropriate IBKR Python dependencies and a configured Gateway. It downloads historical data and is not part of live trading execution. The relocation changes only import path setup and usage examples; no historical data was downloaded or broker connection opened during the move.

[IBKR data-loader documentation](../../23-Backtesting/DataLoader/IBKR_24H_IMPORT.md) · [Common research requirements](../requirements.txt)
