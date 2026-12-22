# Changelog

## V1.7 — 19 December 2026 (UK)
- Clean history: fixed RTH PDH/PDL, frozen OVH/OVL, and completed ORH/ORL are the only default historic market-level traces. The historical scope defaults to RTH only; Full trading date is optional.
- Historical developing VAH/VAL/POC/LVN chart traces are OFF by default, but historical calculation and Data Window remain ON.
- Developing overnight history is OFF by default; the latest overhead/underlying overnight values and Data Window values are retained.
- Original gold/purple/amber Monk palette, latest right-aligned histogram, closed-bar touch markers and alerts remain unchanged. Legend OFF.
- Estimated plot count: 58, below TradingView's 64 limit. Runtime compilation / replay verification pending; static checks passed.

## V1.6 — 19 December 2026 (UK)
- Corrected the V1.5 RE10140 error (72 plot counts) by removing eight redundant level Data Window plots and exposing the history plots in the Data Window.
- Estimated 56 plot counts. V1.6 was loaded in the user's chart screenshot; developing historical VP lines caused visual clutter, addressed in V1.7.
- Separate version file, title, short title, and legend.

## V1.5 — 19 December 2026 (UK)
- Introduced per-session historical market-generated levels and confirmed-bar first-touch markers, replacing V1.4 retrospective latest-level touch labels.
- Calculated historical profile snapshots over configurable recent chart-bar history.
- The initial release exceeded TradingView's plot budget. The archived V1.5 file in this folder is the corrected saved V1.5 revision (prior to the separate V1.6 naming release); it is not the original 72-plot draft.
