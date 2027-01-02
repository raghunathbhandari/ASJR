# ASJR release and rollback procedure

## Normal workflow: one installation, one regular branch

Owner approved the regular in-place workflow on 2 January 2027. Use
`feature/momentum-scanner-v2` in the normal existing repo
`D:\Projects\ASJR`; no separate test checkout is required. The latest
published release is the default. Restore an older version only at the owner's
explicit request. The previous known-good running release is 2.0.67.

| Version | Restore ref | Status |
|---|---|---|
| 2.0.67 | release/2.0.67 | Owner-confirmed known-good live baseline |
| 2.0.68 | release/2.0.68 | Historical source, includes planning documentation |
| 2.0.69 | regular branch / release/2.0.69 | Owner-approved internal security release; runtime not verified |

Keep exact versioned Git source refs; do not move/delete them. A Git reference
is not an executable backup. Retain private local copies of the previous known-good
binary, settings and SDK so an emergency restore can run without rebuilding.
Do not commit account data, credentials, broker journals or local profiles.

## Regular update (PowerShell)

Stop ASJR manually after checking broker positions and uncertain orders;
do not cancel/flatten positions merely for an update. Keep the prior executable
and settings recoverable. Use the same project folder:

```powershell
$ErrorActionPreference = "Stop"
if (Get-Process -Name "ASJR.Scanner" -ErrorAction SilentlyContinue) {
    throw "Please close ASJR before updating."
}
Set-Location "D:\Projects\ASJR"
git switch feature/momentum-scanner-v2
if ($LASTEXITCODE -ne 0) { throw "Branch switch failed" }
git pull --ff-only origin feature/momentum-scanner-v2
if ($LASTEXITCODE -ne 0) { throw "Update failed" }
Set-Location "28-ASJR-MomentumScanner"
dotnet build -c Release
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
Start-Process ".\bin\Release\net8.0-windows\ASJR.Scanner.exe"
```

## Emergency restore only when requested

The owner can restore the archived binary with matching local settings or the
exact recorded source commit. Git refs for 67 and 68 are pinned in the manifest.
The optional worktree helper is for emergency source recovery only, not routine
updates. No automatic rollback, no automatic broker action; reconcile current
positions, working orders and fills directly with IBKR. The application version
does not undo broker-side actions. Preserve journals and never recreate orders
from them. Older versions lack newer privacy changes.

## Verification

Six local Git fixture tests passed including isolated restore, moved-ref refusal,
existing-directory refusal, version mismatch and explicit candidate opt-in.
The older initial 69 snapshot remains an archival development reference, not the
regular release. No Windows build, production executable backup or actual broker
execution was verified in this environment.
