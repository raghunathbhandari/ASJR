# ASJR folder numbering — migration checklist

This preview preserves the original Git blobs and adds numeric prefixes to the remaining root folders. It is a layout and Markdown-link preview only, not an operational release. Existing production remains on main.

| Previous | Preview |
| --- | --- |
| ASJR_Analyst | [11-ASJR_Analyst](../11-ASJR_Analyst/) |
| ASJR - Small Repeatable (Casion Mdel) | [12-ASJR - Small Repeatable (Casion Mdel)](../12-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/) |
| ASJR 360 View | [13-ASJR 360 View](../13-ASJR%20360%20View/) |
| ASJR-GEX | [14-ASJR-GEX](../14-ASJR-GEX/) |
| ASJR-Gann-Swing | [15-ASJR-Gann-Swing](../15-ASJR-Gann-Swing/) |
| ASJR-MDB | [16-ASJR-MDB](../16-ASJR-MDB/) |
| ASJR-Orderflowwith-History | [17-ASJR-Orderflowwith-History](../17-ASJR-Orderflowwith-History/) |
| ASJR-Three-Candle-Original | [18-ASJR-Three-Candle-Original](../18-ASJR-Three-Candle-Original/) |
| ASJR_OrderFlow_v1 | [19-ASJR_OrderFlow_v1](../19-ASJR_OrderFlow_v1/) |
| ASJR_OrderFlow_v2 | [20-ASJR_OrderFlow_v2](../20-ASJR_OrderFlow_v2/) |
| ASJR_SharedData | [21-ASJR_SharedData](../21-ASJR_SharedData/) |
| AlgoWithRenko | [22-AlgoWithRenko](../22-AlgoWithRenko/) |
| Backtesting | [23-Backtesting](../23-Backtesting/) |
| Candle Patterns | [24-Candle Patterns](../24-Candle%20Patterns/) |
| Design | [25-Design](../25-Design/) |
| Documentation | [26-Documentation](../26-Documentation/) |
| Gann Ideas | [27-Gann Ideas](../27-Gann%20Ideas/) |
| Gann | [28-Gann](../28-Gann/) |
| Renko | [29-Renko](../29-Renko/) |
| Rudra-DDB | [30-Rudra-DDB](../30-Rudra-DDB/) |
| Rudra-FirstGreenEntry | [31-Rudra-FirstGreenEntry](../31-Rudra-FirstGreenEntry/) |
| Rudra-HotSectorHotStock | [32-Rudra-HotSectorHotStock](../32-Rudra-HotSectorHotStock/) |
| RudraEMA5 | [33-RudraEMA5](../33-RudraEMA5/) |
| RudraScanner | [34-RudraScanner](../34-RudraScanner/) |
| TradingChartLab | [35-TradingChartLab](../35-TradingChartLab/) |
| Volume Delta Pressure | [36-Volume Delta Pressure](../36-Volume%20Delta%20Pressure/) |
| three_candle | [37-three_candle](../37-three_candle/) |
| utils | [38-utils](../38-utils/) |

## Before merging

- Migrate Python imports (hyphenated numeric directory names cannot be used directly in normal Python import statements), entry points, and repo-relative data paths. Verify notebook paths and .gitignore rules.
- Update all GitHub Actions workflow paths and validate on an isolated checkout. Do not dispatch existing workflows from this preview.
- Update external VPS Discord handlers, launchers, systemd units, broker gateway scripts and deployment/worktree configuration with the operator. Preserve all live data and state; coordinate a safe maintenance window.
- Update scheduled DataLake cleanup automation and publishing paths; validate the Git publisher and data import/bridge workflows before changing main.
- Validate dashboard/static page asset references, Windows paths, smoke tests and offline backtests. Confirm no live orders or broker connections are started during validation.
- Replace preview-branch absolute documentation links with merge-safe relative links or verified main links; review historical commands and evidence links separately. Historical documents may retain old paths in commands or prose.
- Do not force-push or reset production. Reconcile any new commits/data on main before cutover.
