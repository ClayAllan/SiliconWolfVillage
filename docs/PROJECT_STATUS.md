# SiliconWolfVillage — Project Status

> Snapshot date: 2026-12-02 (UTC)  
> Repository: [ClayAllan/SiliconWolfVillage](https://github.com/ClayAllan/SiliconWolfVillage)  
> Main SHA at snapshot: `39a6e4007bece79bd134b6c2f76bccc5a2a81008`

This file is the compact handoff for future ChatGPT/Codex sessions. It is not a substitute for live GitHub checks: always verify the current main SHA, open PRs/issues, and latest deployment smoke before acting.

## 1. Current deployment state

- Confirmed production recovery: PR #46 fixed the stale recorder-module cache dependency.
- Root cause: Streamlit Cloud's long-running Python 3.14 process retained an old `storage.replay_recorder` module object without `validate_archive_basename`. The current source file contained the function, but the cached module did not.
- Fix: validators now live in the leaf module `storage/path_validation.py`; `storage/save_package.py` and `engine/game_engine.py` import directly from it. `storage.replay_recorder` re-exports the functions for compatibility.
- Confirmed READY evidence:
  - Smoke run [46813564399](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46813564399): `SWV-20261202-PR46-SAVE-READY-V1`, HTTP 200, exact build confirmed.
  - Smoke run [46813872605](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46813872605): same exact READY marker, HTTP 200, exact build confirmed.
- PR #48 removed temporary public diagnostics and changed the marker to `SWV-20261202-PR48-SAVE-READY-V1`.
- PR #48 production verification is complete: smoke run [46814697467](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46814697467) confirmed `SWV-20261202-PR48-SAVE-READY-V1`, HTTP 200, and `Deployed Streamlit build confirmed`. A later main-branch smoke run [46815553974](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46815553974), after PR #49 merged, reconfirmed the same exact READY marker. Another smoke run [46819858045](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46819858045), after PR #52 merged, reconfirmed `SWV-20261202-PR48-SAVE-READY-V1`. PRs #50–#54 changed only documentation/tests, not runtime code; the deployed application remains the PR #48 READY build.
- The app fails closed: if the complete v6 validation API cannot load, save import/restore/export remain disabled. Never bypass schema validation.

## 2. CI and release gates

- Regression matrix: Python 3.11, 3.12, and 3.14.
- PR #48 application cleanup: 303 tests passed on each Python version; wheel builds passed.
- PR #50 documentation-only audit update: Python 3.11/3.12/3.14 each passed 303 tests, wheel build passed, and Browser ZIP download passed.
- PR #52 human gameplay test coverage: Python 3.11/3.12/3.14 each passed 311 tests, wheel build passed, Browser ZIP download passed, and Codex reviewed exact HEAD `16ad53ca9e57dc4baef0876cb4abcc61e6a14d8f` with no findings.
- Browser ZIP download is required on pull requests and skipped on push-to-main (PR #47). This avoids duplicate Chromium installation after the exact source revision has already passed pre-merge.
- Full-app Chromium zero-API preview is a separate PR check.
- Deployment smoke must confirm the exact expected READY marker. HTTP 200 alone is insufficient.
- Code changes go through isolated branches and PRs; request Codex review on the exact final HEAD before merge.

## 3. Recently completed work

| PR | Scope | State |
|---|---|---|
| #40 | SWV-AUD-010 and v6 save schema | Merged |
| #41 | Replay performance optimization | Merged |
| #42–#44 | Save loader guard, import hardening, exact build marker | Merged |
| #45 | Temporary sanitized deployment diagnostics | Merged; instrumentation subsequently removed |
| #46 | Stale recorder-cache root-cause fix | Merged |
| #47 | Run Browser ZIP only on PRs | Merged |
| #48 | Remove temporary public diagnostics; PR48 marker | Merged |
| #49 | Add compact project status handoff | Merged |
| #50 | Record confirmed Streamlit save recovery | Merged |
| #51 | Add contribution and security policies; license intentionally pending | Merged |
| #52 | Expand human role action tests and add live acceptance checklist | Merged |
| #54 | Refresh project handoff after human acceptance coverage | Merged |

SWV-AUD-010 is complete and is not pending work.

## 4. Remaining project work

1. **SWV-AUD-013:** contribution guide and security disclosure policy are merged in PR #51. The LICENSE file remains pending explicit Owner selection; do not choose MIT, Apache, GPL, or another license without approval.
2. **Human gameplay acceptance:**
   - Real-player wolf self-destruct action.
   - Real-player role-specific skills.
   - Verify UI action availability, server-side state transition, replay/event record, and win-condition behavior.
3. After these, continue the next prioritized audit items based on the current repository audit.

## 5. Next actions

1. Complete live online acceptance tracked in [Issue #53](https://github.com/ClayAllan/SiliconWolfVillage/issues/53), using `docs/manuals/真人入座与存档线上验收清单.md`.
2. Obtain Owner's explicit license choice before adding a LICENSE file.
3. Continue the next prioritized audit items after live gameplay/save acceptance.
4. Keep this file updated when the deployment state or next actions materially change.

## 6. Handoff instructions

For a new conversation, use this file plus `docs/audits/2026-12-02-streamlit-deployment-recovery.md`. Read the latest live GitHub state before doing work. Do not re-read every historical PR unless a specific implementation detail is needed.
