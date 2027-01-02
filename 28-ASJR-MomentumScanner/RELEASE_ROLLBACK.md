# ASJR release and rollback procedure

## Known-good live baseline: 2.0.67

Raghu confirmed that release 2.0.67 is running successfully live on 2 January 2027.
2.0.68 is a test candidate; 2.0.69 is an isolated safety work-in-progress.
Testing a later version does not advance the known-good live baseline.
Never replace the currently installed 2.0.67 application, configuration or journal during a test.

| Version | Restore ref | Exact source commit | Status |
|---|---|---|---|
| 2.0.67 | release/2.0.67 | 346f8ace7d3028551095b769243786bdedc37d1b | Owner-confirmed live baseline |
| 2.0.68 | release/2.0.68 | 0225c4dca5817b6b16c65971cda65e2db8fecfea | Test release plus planning documentation |
| 2.0.69 | feature/momentum-scanner-2.0.69-safety | Not a released build | Safety work in progress |

Restore refs must not be moved or deleted. Pin the SHA independently in
release_manifest.json and, where repository permissions allow, protect release
refs against deletion and force-push. A Git source ref is not a binary backup.

## Required for every future release

1. Keep the existing approved live binary directory and its matching SDK, settings
   and execution dependencies locally. Keep local, access-restricted copies of
   release binaries, checksums and configuration backups; never commit broker
   credentials, account IDs or journals. Build into a new versioned directory.
2. Pin the precise published source SHA using the next regular release number and
   a separate release branch; record the artifact hashes, dependency versions and
   Windows build/test results. Never reuse or advance a historical reference.
3. Keep a separately recorded known-good live version. Only the owner promotes a
   version after testing. Keep all approved versions available, not just N-1.
4. Keep live and testing settings separate; 67 remains available while 68/69 are
   tested. Do not run two execution instances with the same broker client ID or
   allow both versions to mutate the live account.
5. Rehearse source and binary restore without live broker actions. The restore
   must not change an active checkout, delete logs, reset a working tree, or
   automatically launch an application or place/cancel/modify orders.

## Restore source if the existing binary is unavailable

From a checkout containing this helper (Python 3 and Git installed):

```powershell
python release_worktree.py 2.0.67 --repo "D:\Projects\ASJR" --destination "D:\Projects\ASJR-restore-2.0.67"
```

The helper verifies the remote ref, pinned SHA, and embedded version, then
creates a detached worktree outside the current repo. No existing directory is
overwritten. Build the restored project on Windows with its original matching
SDK/dependencies, into a dedicated versioned output directory. If already present,
reuse the verified archived binary instead. Do not overwrite the live INI with
test configuration or restore stale broker data. The helper does not build or
launch anything.

## Switch back to 67

- Stop trading from the candidate and ensure no uncertain submissions or
  callbacks remain. Verify positions, working orders, protection and fills in
  IBKR directly; an app upgrade/rollback never reverses broker activity.
- Close the candidate, ensuring the connection is closed. Start the verified
  archived 67 executable with its own compatible settings; confirm the displayed
  2.0.67 version, account and environment and re-read IBKR state.
- If there is any ambiguity, use IBKR directly to manage exposure; do not
  recreate orders from journal or snapshots. 67 predates the planned 69 safety
  gates. Do not consider rollback a security remediation.

## Verification evidence

The remote restore refs were checked against the exact commits and their project
version. Five local automated Git tests passed (clean isolated restore with dirty
active checkout, existing directory refusal, unknown version/nested directory
refusal, moved ref refusal, version mismatch refusal). No Windows build,
production binary archive, branch protection or actual workstation switch was
verified in this environment. The user should retain the running 67 installation.

## Prepare 2.0.69 initial test snapshot

The initial development snapshot is pinned at `candidate/2.0.69-initial`
(commit `25e7214fbaa2f38f0231500604596d2b90b81544`). This is not a
published release and does not include the full security requirements.
To prepare this particular snapshot alongside the running 67 installation,
use the updated helper with an explicit candidate opt-in:

```powershell
python release_worktree.py 2.0.69 --repo "D:\Projects\ASJR" --destination "D:\Projects\ASJR-test-2.0.69" --allow-candidate
```

Do not connect the candidate to a live account. Windows build and paper
Gateway testing remain pending. The updated helper's six isolated Git tests
passed, including the candidate opt-in test. Subsequent 69 changes must be
pinned separately; this snapshot never moves or silently updates.
