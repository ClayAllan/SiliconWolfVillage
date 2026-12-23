# Engineering Work Log

> Append-only milestone record for durable engineering continuity. Keep entries concise and evidence-backed; this is not a transcript of every tool call or chat message.

## 2026-12-02 — Baseline established for durable project memory

- **Verified main:** `e360815155a3f2c14a3a076613a680708bda86ab`.
- **Current open task:** [Issue #53 — Live acceptance: human gameplay and v6 save recovery](https://github.com/ClayAllan/SiliconWolfVillage/issues/53).
- **Open PRs at verification:** 0.
- **Recent merged work:** PR #50 (save recovery audit evidence), PR #51 (CONTRIBUTING/SECURITY; license deferred), PR #52 (human-skill UI/engine tests and manual acceptance checklist), PR #54 and #55 (handoff/status refresh).
- **Main CI:** [Run #46820351608](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46820351608) — 311 tests and wheel build passed on Python 3.11, 3.12, and 3.14. Browser ZIP is skipped on push-to-main by workflow design.
- **Production smoke:** [Run #46820492246](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46820492246) — exact marker `SWV-20261202-PR48-SAVE-READY-V1`, HTTP 200.
- **Not established:** real human gameplay acceptance and end-to-end v6 browser save export/import/restore. These remain open in Issue #53.
- **Owner decision still deferred:** repository license selection; see [DEC-001](decisions/OWNER_DECISIONS.md).

## 2026-12-02 — GitHub-backed project memory merged

- **Merge commit / main SHA:** `5eb747930b59eb5d0d718e3d8d5d39b112cda146`.
- **PR:** [#56 — Establish GitHub-backed project memory and agent workflow](https://github.com/ClayAllan/SiliconWolfVillage/pull/56), merged.
- **Exact reviewed PR HEAD:** `06fa2b6b5ecb7c674bcd9ee75def94725ea12ddb`. Codex final exact-HEAD review completed with no findings; the one P3 README-path finding was corrected and its review thread resolved.
- **PR checks:** [Run #46822865142](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46822865142) — Python 3.11/3.12/3.14 and Browser ZIP download all passed.
- **Post-merge main CI:** [Run #46823170626](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823170626) — 311 tests and wheel build passed on Python 3.11, 3.12, and 3.14.
- **Post-merge deployment smoke:** [Run #46823301694](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823301694) — exact `SWV-20261202-PR48-SAVE-READY-V1` marker confirmed, HTTP 200.
- **Durable records now in repository:** root `AGENTS.md`; `docs/PROJECT_MEMORY.md`; append-only `docs/decisions/OWNER_DECISIONS.md` and `docs/WORKLOG.md`; `docs/SESSION_HANDOFF_TEMPLATE.md`; `.github/pull_request_template.md`; refreshed status, docs index and audit status.
- **Current open work:** Issue #53 remains open for manual human gameplay and v6 browser save export/import/restore. The license selection remains deferred under DEC-001.

## 2026-12-02 — Project memory status synchronization merged

- **Merge commit / main SHA:** `43d5a232ad1307e539ad35ac292818bce77719a6`.
- **PR:** [#57 — Record project memory system merge and verified main state](https://github.com/ClayAllan/SiliconWolfVillage/pull/57), merged.
- **Exact reviewed PR HEAD:** `b0c0df474bf790c7101d42d7bd7164ad5e079432`; Codex exact-HEAD review completed with no findings.
- **PR checks:** [Run #46823631739](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823631739) — Python 3.11/3.12/3.14 and Browser ZIP download passed.
- **Post-merge main CI:** [Run #46823888155](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823888155) — 311 tests and wheel build passed on Python 3.11, 3.12, and 3.14.
- **Deployment evidence:** latest smoke remains [Run #46823301694](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823301694), which confirmed the exact READY marker and HTTP 200 on the prior runtime-equivalent main. PR #57 was documentation-only and introduced no runtime change.
- **Current open work:** Issue #53 remains the only open issue; no open PRs. Manual gameplay and browser v6 save export/import/restore acceptance remain unverified.

## 2026-12-02 — Status snapshot and work-log loop closed

- **Merge commit / main SHA:** `7aca27aab9c950666027875522f4b0dccd93d1e5`.
- **PR:** [#58 — Synchronize project memory after PR57](https://github.com/ClayAllan/SiliconWolfVillage/pull/58), merged.
- **Exact reviewed PR HEAD:** `0c388ec4f492bcebabef3f85a792d022ec759b1a`; Codex exact-HEAD review completed with no findings.
- **PR checks:** [Run #46824202018](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46824202018) — Python 3.11/3.12/3.14 and Browser ZIP download passed.
- **Post-merge main CI:** [Run #46824520982](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46824520982) — 311 tests and wheel build passed on Python 3.11, 3.12, and 3.14.
- **Post-merge production smoke:** [Run #46824643094](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46824643094) — exact READY marker confirmed, HTTP 200.
- **Process refinement:** status/work-log-only PRs no longer trigger recursive status-only PRs. Each session must query live GitHub; the snapshot SHA records the state described, while a status-only merge SHA is recorded in this append-only log.
- **Current open work:** Issue #53 remains the only open issue; no open PRs. Manual human gameplay and browser v6 save acceptance remain unverified.

## 2026-12-23 — Issue #53 browser recovery and selection fix

- Verified main `bf9a2caec2b07477e5278af55a2d581fae5833c4`. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/47187597846) passed 318 tests on Python 3.11/3.12/3.14. [Deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/47187831808) timed out on the sleep page. A separate 2026-12-23 visit confirmed the PR48 READY marker and human-mode controls.
- [Issue #53](https://github.com/ClayAllan/SiliconWolfVillage/issues/53) branch commits `bd4153530e0607f5667a5e83c9fe5cbcd46e8c88` and `3183297aff7b763bcf881525cb13c2db25b93aa7` add a private local comparison tool, a browser regression and automatic selection after save/import. Previously, downloading after saving could return the earlier imported file.
- Chrome on Windows with Python 3.12 passed two-session v6 download, import, paused restore, four invalid uploads, state comparison, next-night guard selection and private confirmation. The new AppTest passed. Two unrelated archive tests require symlink permissions unavailable locally. See the associated PR for final CI and review.
- [DEC-002](decisions/OWNER_DECISIONS.md) waives the live test request. No player game, paid model calls or private saves were used.

## 2026-12-23 — Main verification and automated save recovery

- [PR #61](https://github.com/ClayAllan/SiliconWolfVillage/pull/61) merged as `6bdd0f90e4ab7bf8838102364e3bd1b651d3a2a8`. [Main CI 51310989144](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51310989144) and a fresh Cloud checkout each passed 322 tests and wheel builds on Python 3.11, 3.12 and 3.14. [Smoke 51311227847](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51311227847) confirmed HTTP 200 and `SWV-20261202-PR48-SAVE-READY-V1`.
- Local Linux Chromium passed two ZIP downloads, three zero-API previews and synthetic v6 recovery. [Issue #53](https://github.com/ClayAllan/SiliconWolfVillage/issues/53) closed as not planned under DEC-002. No live checks were performed.
- [Issue #62](https://github.com/ClayAllan/SiliconWolfVillage/issues/62) tracks `e19fe2f6bfa867a0deb9ca0ad455f13312003722`. The updated browser test passed locally with multiple saves and verifies that four rejected uploads preserve selection. See the linked PR for final CI and review evidence.

## 2026-12-23 — PR #63 merged and deployed

- [PR #63](https://github.com/ClayAllan/SiliconWolfVillage/pull/63) closed [#62](https://github.com/ClayAllan/SiliconWolfVillage/issues/62). [Codex review](https://github.com/ClayAllan/SiliconWolfVillage/pull/63#issuecomment-7989753313) found no issues on `eb6d1292bb90d68b1448f603012443214a9782c0`. [PR run 51314465589](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51314465589) passed the matrix, ZIP downloads and two-session v6 recovery.
- Squash commit `c3b295dc0cd4182734d70fd0a1ec8e8620592616` has the same tree. [Main CI 51314966159](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51314966159) passed 322 tests and wheel builds on each of Python 3.11, 3.12 and 3.14. [Smoke 51315146474](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51315146474) confirmed HTTP 200 and `SWV-20261202-PR48-SAVE-READY-V1`.
- Both workflows reported deprecated Node.js 20 actions. [Issue #64](https://github.com/ClayAllan/SiliconWolfVillage/issues/64) tracks replacing the references in five workflows and checking the updated runs.

## 2026-12-23 — Node.js 24 deployment verified and v6 download limit reproduced

- [PR #65](https://github.com/ClayAllan/SiliconWolfVillage/pull/65) merged as `0bcf27036b5f5cfd6788862238ec8dd35c80f67f` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/65#issuecomment-7989982627) and [tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51315577020) on `9c7f596a35323c4890e227a6647996752723d736`. [Main CI 51316200132](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51316200132) passed 322 tests and wheel builds on Python 3.11, 3.12 and 3.14. [Smoke 51316421215](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51316421215) used setup-python v7 and confirmed HTTP 200 and `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#64](https://github.com/ClayAllan/SiliconWolfVillage/issues/64).
- [Issue #66](https://github.com/ClayAllan/SiliconWolfVillage/issues/66) records an accepted 16 MiB save whose indented export exceeded the cap. AppTest reproduced the missing download before `d13e930804fadac8a4525a3f17ebe308fc87cd62` and passed with compact JSON. Local Chromium downloaded the exact synthetic bytes and rejected one byte over the limit. See the linked PR for final CI and review.

## 2026-12-23 — PR #67 verified and manual save boundary reproduced

- [PR #67](https://github.com/ClayAllan/SiliconWolfVillage/pull/67) merged as `4e775f196d4e557ed105873b605e625ccfc7d39b` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/67#issuecomment-7990227523) and [tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51317219040) on `adf80a6a556373df481a6d72bf8e548920332607`. [Main CI 51321222470](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51321222470) passed 323 tests and wheel builds on Python 3.11, 3.12 and 3.14. [Smoke 51321466268](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51321466268) confirmed HTTP 200 and `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#66](https://github.com/ClayAllan/SiliconWolfVillage/issues/66).
- [#68](https://github.com/ClayAllan/SiliconWolfVillage/issues/68) tracks the separate manual writer. The same normalized fixture produced a 16,780,900-byte manual file before `84bb061c937d89cd58c854b8a387e9ce64d98750`. Compact output passed the 16,777,216-byte readback and import/download tests locally.

## 2026-12-23 — Manual v6 saves deployed and Windows privilege failure reproduced

- [PR #69](https://github.com/ClayAllan/SiliconWolfVillage/pull/69) merged as `151383c81889d58d2b001e3fc1fcba29d4cdd678` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/69#issuecomment-7990978942) and [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51322131804) on `69867e23f98d0e1ee2ec98c2ea075862d08ba88e`. [Main CI 51326826761](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51326826761) passed 324 tests and wheel builds on Python 3.11, 3.12 and 3.14. [Smoke 51327087282](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51327087282) confirmed HTTP 200 and `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#68](https://github.com/ClayAllan/SiliconWolfVillage/issues/68).
- [#70](https://github.com/ClayAllan/SiliconWolfVillage/issues/70) tracks `57275fb51972ce5f536fb741f2851653865d347f`. Simulated WinError 1314 reproduced two ZIP errors on Linux. After isolation, only the five link-dependent cases skipped under simulation. Real Linux file and directory links passed. Native Windows was not run in Cloud.

## 2026-12-23 — Symlink tests verified and smoke false positive reproduced

- [PR #71](https://github.com/ClayAllan/SiliconWolfVillage/pull/71) merged as `c2b2e8c43d6a21d2498ee833a1d2d218d4f791aa` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/71#issuecomment-7991825696) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51327560428) on `2bf408cec5102498f54205403180868cacaa9cb7`. An independent native Windows Python 3.12.3 retest of that HEAD passed 326 tests with only the five real links skipped for WinError 1314. [Main CI 51328043603](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51328043603) passed 331 tests and wheels on Python 3.11, 3.12 and 3.14. [Smoke 51328262916](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51328262916) confirmed HTTP 200 and `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#70](https://github.com/ClayAllan/SiliconWolfVillage/issues/70).
- [#72](https://github.com/ClayAllan/SiliconWolfVillage/issues/72) tracks `36806c4c753592c6098dd7cc5aaec5627163f1c5`. An intercepted Chromium response with READY and HTTP 503 previously passed. The corrected workflow retried and accepted the subsequent 200 with READY. See the issue for the final CI and deployment evidence.

## 2026-12-23 — Deployment verification and ZIP cache recovery

- [PR #73](https://github.com/ClayAllan/SiliconWolfVillage/pull/73) merged as `9b7034e99e873387596cd5581411a99007d02442` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/73#issuecomment-7991990017) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51328601775) on `c4571562244183d7653a420ffbd193dceb2a43cf`. [Main CI 51329052408](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51329052408) passed 336 tests and wheels on Python 3.11, 3.12 and 3.14. [Smoke 51329282505](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51329282505) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1` in the same attempt. Closed [#72](https://github.com/ClayAllan/SiliconWolfVillage/issues/72).
- [#74](https://github.com/ClayAllan/SiliconWolfVillage/issues/74) tracks `593d211fa63de7d9bce5fa327cbf6014e0aa1ca2`. Two offline regressions reproduced stale ZIP bytes after a metadata error. The UI already disabled the download. Both helpers now clear the failed selection's cache. All 13 focused tests passed on Python 3.11, 3.12 and 3.14, including recovery with the selected ZIP. See the issue for final review, CI and deployment results.

## 2026-12-23 — ZIP recovery verified and MIT selected

- [PR #75](https://github.com/ClayAllan/SiliconWolfVillage/pull/75) merged as `9ac8397c9d4056d9e30a5c52d34e3831851f3316` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/75#issuecomment-7992154660) and [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51329648856) on `6560bc3ac9868106235e2818e271a3d2ed9ea182`. [Main CI 51330041097](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51330041097) passed 338 tests and wheels per version. [Smoke 51330279604](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51330279604) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#74](https://github.com/ClayAllan/SiliconWolfVillage/issues/74).
- [#76](https://github.com/ClayAllan/SiliconWolfVillage/issues/76) records the Owner's MIT selection, superseding the earlier deferral under DEC-003. The main history starts in 2026 and lists Clay Allan as the sole author across 225 commits. See the issue for release artifact and deployment checks.

## 2026-12-23 — MIT release verified and first-game guidance

- [PR #77](https://github.com/ClayAllan/SiliconWolfVillage/pull/77) merged as `409ccfa92eff457c10bcbdaee1b36b8bdf818f0e` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/77#issuecomment-7993205120) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51336386459) on `65391462dd9a1f54b87bf80679c7aeb53b19ef89`. GitHub identified MIT. The sdist and wheel included the exact LICENSE. [Main CI 51336783396](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51336783396) passed 338 tests and wheels per version. [Smoke 51337010464](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51337010464) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#76](https://github.com/ClayAllan/SiliconWolfVillage/issues/76).
- [#78](https://github.com/ClayAllan/SiliconWolfVillage/issues/78) tracks DEC-004. The original 390 px view placed start below the fold and told a manual player to wait. Local Chromium with simulated models reached the first guard submission from the landing page in manual (390 px) and automatic (1280 px) modes. See the issue for final review, CI and smoke results. No live acceptance claimed.

## 2026-12-23 — First game verified and replay phase navigation

- [PR #79](https://github.com/ClayAllan/SiliconWolfVillage/pull/79) merged as `07cbf997e05a96a6caed7a70c8f645e351a4b339` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/79#issuecomment-7993433046) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51337851568) on `717d14c676a4ab9111d7eaab8526fb22a549a744`. [Main CI 51338233080](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51338233080) passed 341 tests and wheels per version. [Smoke 51338493644](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51338493644) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#78](https://github.com/ClayAllan/SiliconWolfVillage/issues/78).
- [#80](https://github.com/ClayAllan/SiliconWolfVillage/issues/80) restores phase seeking per §7.2. Local Chromium exercised a synthetic public invitation, playback, phase seek, next event, live return and revocation. See the issue for final checks.

## 2026-12-23 — Seek to authorized replay phase boundaries

- [PR #81](https://github.com/ClayAllan/SiliconWolfVillage/pull/81) merged as `3be421239195045a6c8f9890c6d1f053f7387f70` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/81#issuecomment-7993940513) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51341107696) on `5165561aa3c819cdbb891198bbbf335e6320e70d`. [Main CI 51341626592](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51341626592) passed 346 tests and wheels per version. [Smoke 51341888434](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51341888434) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#80](https://github.com/ClayAllan/SiliconWolfVillage/issues/80).
- [#82](https://github.com/ClayAllan/SiliconWolfVillage/issues/82) adds speech, vote and keyword filters. Local Chromium checked match navigation, adjacent public context, empty results and switching archives with no remote image loads. See the issue for final evidence.

## 2026-12-23 — Filter the loaded public archive timeline

- [PR #83](https://github.com/ClayAllan/SiliconWolfVillage/pull/83) merged as `170684a3167e073516d83a6bbba8ce7a0158ad53` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/83#issuecomment-7994106776) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51342144938) on `6c55482dcdd7a83e5bb659245fbb85bb699a1c0f`. [Main CI 51342782559](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51342782559) passed 349 tests and wheels per version. [Smoke 51343001206](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51343001206) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#82](https://github.com/ClayAllan/SiliconWolfVillage/issues/82).
- [#84](https://github.com/ClayAllan/SiliconWolfVillage/issues/84) implements DEC-005 for the single human seat only. The server retains the validator and rejects stale or forged submissions. H1 and later phases remain outside scope.

## 2026-12-23 — Bind each human action to its single seat (H0)

- [PR #85](https://github.com/ClayAllan/SiliconWolfVillage/pull/85) merged as `a920d8516009ba29250e865dbcf8118099c6899c` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/85#issuecomment-7994358024) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51343778625) on `188bb9a26575f777c4ef5e02e1bfbb89b92bd74a`. [Main CI 51344234040](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51344234040) passed 356 tests and wheels per version. [Smoke 51344491242](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51344491242) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#84](https://github.com/ClayAllan/SiliconWolfVillage/issues/84).
- [#86](https://github.com/ClayAllan/SiliconWolfVillage/issues/86) introduces independent, expiring player credentials with explicit replacement and per-seat projection. No public entry point.

## 2026-12-23 — Isolate player grants and static seats (H1)

- [PR #87](https://github.com/ClayAllan/SiliconWolfVillage/pull/87) merged as `83db586a4c6b22ea97003ae4e0e9a5284e317ddc` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/87#issuecomment-7994667471) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51345755381) on `828b4e4ff391803bd3b3924e1c998de50d437958`. [Main CI 51346175190](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51346175190) passed 360 tests and wheels per version. [Smoke 51346413054](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51346413054) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#86](https://github.com/ClayAllan/SiliconWolfVillage/issues/86).
- [#88](https://github.com/ClayAllan/SiliconWolfVillage/issues/88) binds the existing service to fixed human seats, checks session-bound forms and preserves host pause. Concurrent duplicate submissions consume at most one turn.

## 2026-12-23 — Serialize seat-bound human turns (H2)

- [PR #89](https://github.com/ClayAllan/SiliconWolfVillage/pull/89) merged as `e36e874a9eac77fb5a0d040174cbe47b8421797d` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/89#issuecomment-7994803951) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51346634394) on `0a7f5713b3620e3d438365b2ffab565d49ed8a2d`. [Main CI 51347142208](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51347142208) passed 363 tests and wheels per version. [Smoke 51347429482](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51347429482) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#88](https://github.com/ClayAllan/SiliconWolfVillage/issues/88).
- [#90](https://github.com/ClayAllan/SiliconWolfVillage/issues/90) checks each role and isolates private channels. It also separates technical misses from human abstentions in live and archived vote reports.

## 2026-12-23 — Isolate private role channels and vote outcomes (H3)

- [PR #91](https://github.com/ClayAllan/SiliconWolfVillage/pull/91) merged as `cfdf23ee3c32f77d54924c25c75884a39375cb2d` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/91#issuecomment-7994957966) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51348562213) on `a9c5cb6202a6ca708a8014ea754f1a803b1881e1`. [Main CI 51349047044](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51349047044) passed 373 tests and wheels per version. [Smoke 51349292043](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51349292043) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#90](https://github.com/ClayAllan/SiliconWolfVillage/issues/90).
- [#92](https://github.com/ClayAllan/SiliconWolfVillage/issues/92) adds an opt-in loopback table with offline agents, owner controls, expiring player sessions, pause on timeout, local access and action audit records, public replay and reproducible browser checks.

## 2026-12-23 — Play mixed local games with offline agents and public replay (H4)

- [PR #93](https://github.com/ClayAllan/SiliconWolfVillage/pull/93) merged as `6e6e27368c1c4fdc2c3d54b2a42d717a538d4fc0` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/93#issuecomment-7995343363) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51350053745) on `194d5426e6ef1e339c169ca987ed79342d935b35`. [Main CI 51350797086](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51350797086) passed 378 tests and wheels per version. [Smoke 51351112933](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51351112933) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#92](https://github.com/ClayAllan/SiliconWolfVillage/issues/92).
- [#94](https://github.com/ClayAllan/SiliconWolfVillage/issues/94) tracks a Windows refresh race in the local browser runner. The Owner reported that a temporary workaround completed the mixed Chrome and Edge run, including public replay and the archive scan. The committed fix still needs its own Windows rerun.

## 2026-12-23 — Browser runner verification and remote room authorization

- [PR #97](https://github.com/ClayAllan/SiliconWolfVillage/pull/97) merged as `dcff4bd70a6077a3dfc0d476a2b866c11f3fb201` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/97#issuecomment-7996144776) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51354963004) on `b076d192036f4d8bad2c6409f6c162170c18348c`. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51355872008) passed 389 tests and wheels on each version. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51356200248) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. [#94](https://github.com/ClayAllan/SiliconWolfVillage/issues/94) closed after the four-process Chromium game passed on main.
- [DEC-007](decisions/OWNER_DECISIONS.md) authorizes a separate invite-only website mode. [#98](https://github.com/ClayAllan/SiliconWolfVillage/issues/98) covers process memory isolation and automatic expiry before the website entry.

## 2026-12-23 — Isolate hosted games in expiring process memory

- [PR #99](https://github.com/ClayAllan/SiliconWolfVillage/pull/99) merged as `3091b4ea41d5fcdf2954b696276ba4180a494a27` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/99#issuecomment-7996749810) and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51358781891) on `ff5ed53ec3e6c73a18ae5da560da8bde3711fbc0`. [Main CI 51359277662](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51359277662) passed 398 tests and wheels per version. [Smoke 51359643030](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51359643030) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1`. Closed [#98](https://github.com/ClayAllan/SiliconWolfVillage/issues/98).
- [#100](https://github.com/ClayAllan/SiliconWolfVillage/issues/100) tracks website integration, independent invite flows and a multi-session mobile and desktop game. The Owner configures Secrets. [#102](https://github.com/ClayAllan/SiliconWolfVillage/issues/102) tracks optional live observations, with no assigned tester or release gate.

### 2026-12-23 — Local BUAA workbench proposal

- Verified main `6e6e27368c1c4fdc2c3d54b2a42d717a538d4fc0` after [#93](https://github.com/ClayAllan/SiliconWolfVillage/pull/93). [Main CI 51350797086](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51350797086) passed on three Python versions. [Smoke 51351112933](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51351112933) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1` for that baseline.
- [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) adds an opt-in loopback launcher, fixed campus gateway, five model presets, manual progression by default and a one-request synthetic vote. Local checks covered the offline model boundary, Streamlit controls, ZIP and recovery browsers and Chromium zero-API preview. See the issue for final branch evidence. No campus request, paid API call or deployment. Real campus latency remains open.

## Append new entries

For each meaningful milestone, record:

- Date and exact main SHA (or PR head SHA if not merged).
- What changed and why.
- Issue and PR links.
- Exact CI run(s), test counts/versions, review status and deployment evidence where relevant.
- What is still unverified and who/what must provide the next evidence.

Never claim a manual acceptance, review, test, or deployment succeeded without a corresponding result. Do not store secrets or private game data.

## 2026-12-23 UTC — BUAA campus benchmark on an isolated branch

- Verified main b0648dc9877b0deac96e3d26440ccf2360ad5129 with [CI 51364026389](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364026389) and [smoke 51364370160](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364370160). [Draft #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) had head 7fa002d5b967441f3117aee59e5cfb70fd84ee38, base 6e6e27368c1c4fdc2c3d54b2a42d717a538d4fc0 and passing [CI 51354048492](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51354048492).
- [Issue #95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) remains open. The [report](reports/北航校园实测.md) covers five models, 366 calls, 1,671,751 receipted tokens and 135,728 reserved for missing receipts. Only Qwen solo finished. Two BUAA DeepSeek 403 responses interrupted the remaining matchups. No further requests after the second rejection.
- Python 3.12.3 on 695317e40d389a31a95e2a13c6103e538e4a5c17 passed 383 tests with 5 skips. Wheel and ZIP browser checks passed. Two-session recovery passed twice at 72c1468f1d2c8cb5adecf1666db6e5083a552ff3 after a wait for a unique control. One full rerun reported one unidentified error. All four module groups subsequently passed with 383 passes and 5 skips. Retain the intermittent failure for investigation.
- Local code c00858a5472eae1c16d697fa59b26e9cd96123f2 includes campus-only prompt, scheduling and rendering changes and [reproduction scripts](manuals/北航实测复现.md). Nine budget and batch checks passed. No remote checks, review or deployment of this branch. Investigate gateway refusals before any new live round.

## 2026-12-23 UTC — BUAA optimization handoff for cloud Codex

- Verified main `b0648dc9877b0deac96e3d26440ccf2360ad5129` ([CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364026389), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364370160)). Preserved the ten commits after [draft #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) head `7fa002d5b967441f3117aee59e5cfb70fd84ee38` for [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95). Added the [handoff](reports/BUAA_OPTIMIZATION_HANDOFF.md) and [offline charts](reports/BUAA_BENCHMARK.html).
- Retested `aae293761fedd5675e290abda02787c201078f85` on Windows Python 3.12.3. Three full runs each passed 383 with 5 symlink skips. The earlier unidentified error did not recur. All 9 budget checks, wheel build after adding temporary build tools, ZIP, two recovery runs, campus preview, simulated human, scheduler and rendering checks passed.
- No live model requests or deployment. [Branch CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/workflows/tests.yml?query=branch%3Abench%2Fbuaa-96) runs on push. Cloud integration, conflict resolution, final review and campus 403 diagnosis remain open.

## 2026-12-23 UTC — BUAA integration and offline regression

- Integrated [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) in [draft #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) at `faa106114dcdb6e421e4850696802c4715570c6d` with parents `b0648dc9877b0deac96e3d26440ccf2360ad5129` and `d122d24020a672c26c9329ef061abd27dae7dc38`. Reconciled the README, project status and both histories. The original optimization branch, reports and main are unchanged.
- `6023a0389be7062bf089ed861d4bebc48d181739` isolates campus and remote entry points and retains refusal status during body read failures. Three fresh Python 3.12 processes each passed 419 tests without skips. The unidentified historical error did not recur. [PR CI 51415836859](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51415836859) passed.
- [Review follow-up](https://github.com/ClayAllan/SiliconWolfVillage/pull/96#discussion_r5037439699) in `fedb165cdb6299065004babdd0ae6f01f7e627fc` interrupts trickling responses at the metered deadline. 14 offline budget checks, four local socket-pair cases, [matrix, wheel and recovery 51416906542](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51416906542) and [preview 51416906537](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51416906537) passed. See the [integration report](reports/BUAA_INTEGRATION_REPORT.md) and PR for final documentation HEAD, checks and review.
- No live model access or deployment. The [main smoke 51364370160](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364370160) covers #101 only. The campus 403 cause remains unknown. Keep #95 open.

### 2026-12-23 UTC · Shared refusal and SDK checks

- [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) / [draft #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) follow-up on `3723205e89a27edcfc764218c341af140a604be6` ([prior CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51418715925)). Main verified at `b0648dc9877b0deac96e3d26440ccf2360ad5129`.
- `39c1e4db2b52551ddc79ac2a84475ad031e54555` publishes terminal responses before body reads, rechecks the stop before dispatch and selects the SDK-compatible transport. [Incremental evidence](reports/BUAA_INTEGRATION_REPORT.md) covers 19 offline checks on each SDK, 25 targeted tests and browser runs through campus vote, simulated refusal and remote game end. No live calls, merge or deployment. Final checks and review tracked on #96.

### 2026-12-23 UTC · BUAA night summary refusal

- [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) / [draft #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) on verified main `b0648dc9877b0deac96e3d26440ccf2360ad5129`. [Earlier PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51424038079) and [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/96#issuecomment-8006803093) cover `e25921f7a412c537b3e1be6aebd703d62d153a01`.
- `5cb4d0da8b7771ac304d9a184c5a933950decc4c` handles denied summary requests before the next action. 101 targeted tests with 75 subtests passed. The loopback campus workbench paused after a single synthetic denial with one transport slot. See [reproduction](reports/BUAA_INTEGRATION_REPORT.md). No live calls or deployment. Final HEAD checks and review on the PR.

### 2026-12-23 UTC · Campus and hosted lifecycle checks

- [Draft #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) at `e16d7f000f6961765b118a695489957336aa0c4c` passed [424 tests per Python version, wheels and recovery](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51426704716), [preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51426704760) and [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/96#issuecomment-8007107229). Separate [development-tree soak](reports/BUAA_INTEGRATION_REPORT.md) completed 192 synthetic summary batches in 10,349 seconds. No live provider requests.
- [Draft #103](https://github.com/ClayAllan/SiliconWolfVillage/pull/103) tracks the independent remote spectator fix. Both branches target `b0648dc9877b0deac96e3d26440ccf2360ad5129`. The status introduction was moved below the handoff note so both branches can update their snapshots without replacing each other's evidence. No merge or deployment.
