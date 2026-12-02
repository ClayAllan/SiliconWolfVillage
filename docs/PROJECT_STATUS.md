# SiliconWolfVillage — Project Status

> Snapshot date: 2026-12-02 (UTC)  
> Repository: [ClayAllan/SiliconWolfVillage](https://github.com/ClayAllan/SiliconWolfVillage)  
> Main SHA at snapshot: `439e644ba3eeae8dc72cd31b9260046a5d277bf6`

This file is the compact handoff for future ChatGPT/Codex sessions. It is not a substitute for live GitHub checks: always verify the current main SHA, open PRs/issues, and latest deployment smoke before acting.

## 1. Current deployment state

- Confirmed production recovery: PR #46 fixed the stale recorder-module cache dependency.
- Root cause: Streamlit Cloud's long-running Python 3.14 process retained an old `storage.replay_recorder` module object without `validate_archive_basename`. The current source file contained the function, but the cached module did not.
- Fix: validators now live in the leaf module `storage/path_validation.py`; `storage/save_package.py` and `engine/game_engine.py` import directly from it. `storage.replay_recorder` re-exports the functions for compatibility.
- Confirmed READY evidence:
  - Smoke run [46813564399](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46813564399): `SWV-20261202-PR46-SAVE-READY-V1`, HTTP 200, exact build confirmed.
  - Smoke run [46813872605](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46813872605): same exact READY marker, HTTP 200, exact build confirmed.
- PR #48 removed temporary public diagnostics and changed the marker to `SWV-20261202-PR48-SAVE-READY-V1`.
- PR #48 production verification is complete: smoke run [46814697467](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46814697467) confirmed `SWV-20261202-PR48-SAVE-READY-V1`, HTTP 200, and `Deployed Streamlit build confirmed`. A later main-branch smoke run [46815553974](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46815553974), after PR #49 merged, reconfirmed the same exact READY marker. The documentation-only PR #50 does not change runtime code. Current deployed application build: READY.
- The app fails closed: if the complete v6 validation API cannot load, save import/restore/export remain disabled. Never bypass schema validation.

## 2. CI and release gates

- Regression matrix: Python 3.11, 3.12, and 3.14.
- PR #48 application cleanup: 303 tests passed on each Python version; wheel builds passed.
- PR #50 documentation-only audit update: Python 3.11/3.12/3.14 each passed 303 tests, wheel build passed, and Browser ZIP download passed.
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

SWV-AUD-010 is complete and is not pending work.

## 4. Remaining project work

1. **SWV-AUD-013:** contribution guide, security disclosure policy, and license.
   - The license is an Owner decision. Do not choose MIT, Apache, GPL, or another license without explicit approval.
2. **Human gameplay acceptance:**
   - Real-player wolf self-destruct action.
   - Real-player role-specific skills.
   - Verify UI action availability, server-side state transition, replay/event record, and win-condition behavior.
3. After these, continue the next prioritized audit items based on the current repository audit.

## 5. Next actions

1. Review and merge the SWV-AUD-013 contribution/security documentation after CI and exact-HEAD review; the license remains pending explicit Owner selection.
2. Run human gameplay acceptance for wolf self-destruct and role-specific skills, including UI availability, authoritative state transition, replay/event evidence, and win-condition behavior.
3. Complete manual save export/import/restore end-to-end acceptance; READY proves API load, not full workflow correctness.
4. Keep this file updated when the deployment state or next actions materially change.

## 6. Handoff instructions

For a new conversation, use this file plus `docs/audits/2026-12-02-streamlit-deployment-recovery.md`. Read the latest live GitHub state before doing work. Do not re-read every historical PR unless a specific implementation detail is needed.
