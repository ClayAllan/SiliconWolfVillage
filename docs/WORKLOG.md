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
- **2026-12-23 UTC · Remote spectator exit** — [#102](https://github.com/ClayAllan/SiliconWolfVillage/issues/102) follow-up on main `b0648dc9877b0deac96e3d26440ccf2360ad5129`. The previous Exit button cleared local state but left the observer token valid and the slot occupied.
- `15dcfaddd84a037d2d62834c7a22d2d737b12c7c` releases only the matching token and browser through the existing registry. The invitation, other spectators and idle deadline remain unchanged. No change to disconnect policy or permissions.
- 15 remote service/UI tests passed. On loopback, a 390 px Chromium touch session joined and explicitly exited 35 times with one invitation, beyond the 32 concurrent slots. Closure and credential residue checks passed. No production action or live player acceptance. CI and review tracked on the draft PR.
- [Draft #103](https://github.com/ClayAllan/SiliconWolfVillage/pull/103) at `10cfc8b3bdb5ee1ef46fc64b46e0b4c2368e02f7` passed [409 tests and wheels per version plus browser recovery](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51426417589), [preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51426417699) and [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/103#issuecomment-8007067961). The remote notes are kept separate from the campus handoff.
- `6741b02b8acb8e5dc6025f16eee82e120007623d` adds [optional long recovery](manuals/远程联机.md). It passed on loopback with 33 different observer sessions followed by two 194-second disconnects, successful player and host reconnect, complete play and immediate room closure. No production room was created. An additional 5,451-second in-process check passed three cycles of observer exit near the idle limit, room cleanup and final timer shutdown.

### 2026-12-23 — Local BUAA workbench proposal

- Verified main `6e6e27368c1c4fdc2c3d54b2a42d717a538d4fc0` after [#93](https://github.com/ClayAllan/SiliconWolfVillage/pull/93). [Main CI 51350797086](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51350797086) passed on three Python versions. [Smoke 51351112933](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51351112933) confirmed HTTP 200 and visible `SWV-20261202-PR48-SAVE-READY-V1` for that baseline.
- [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) adds an opt-in loopback launcher, fixed campus gateway, five model presets, manual progression by default and a one-request synthetic vote. Local checks covered the offline model boundary, Streamlit controls, ZIP and recovery browsers and Chromium zero-API preview. See the issue for final branch evidence. No campus request, paid API call or deployment. Real campus latency remains open.

## 2026-12-26 — Moonlit Table interface, local verification

- Based on `b0648dc9877b0deac96e3d26440ccf2360ad5129` ([#101](https://github.com/ClayAllan/SiliconWolfVillage/pull/101)). [Main CI 51364026389](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364026389) and [deployment smoke 51364370160](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364370160) cover the base only.
- Under [DEC-008](decisions/OWNER_DECISIONS.md), `feat/moonlit-table` adds the lobby, responsive day and night table, 14 illustrated roles, flip control, vote charts and timeline. The engine, authorization and save format are unchanged.
- At `2c63b95965ce326a24479bf4542c17d4ca6eccd6`, Python 3.12.3 and Streamlit 1.57 passed 418 of 423 local tests. Five skipped for missing Windows symlink privileges. The wheel built and bundled assets matched the sources.
- Local Chrome checks during development covered 320/390/768/1440 px layouts, example scenes, local and remote multiplayer through game end, reconnect and revocation, replay isolation, v6 save recovery and two ZIP downloads. The local table run timed out once and passed an unchanged rerun. No paid model requests. No UI issue or PR opened, branch CI, review and deployment pending. Cross-network observations in [#102](https://github.com/ClayAllan/SiliconWolfVillage/issues/102) remain separate.

## 2026-12-27 — Physical club and paper judge

- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) builds on main `b0648dc9877b0deac96e3d26440ccf2360ad5129` via the local UI branch `06a88008df63f60658c0c9013df5df540f78c15b`. DEC-009 covers separate private club persistence, synthetic demos, voluntary judges, local drafts and confirmed terminal reports.
- Local checks exercised queue races, two-session membership and revocation, Chrome mobile signup through settlement, fully offline drafts, vote weights and exports. The [guide](manuals/线下俱乐部.md) covers group activation. The baseline [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364370160) predates this work. Use the linked PR for final checked SHA, CI and review. No real group or WeChat acceptance claimed.
- [PR #105](https://github.com/ClayAllan/SiliconWolfVillage/pull/105) at `f2ded4e2cc9b64c7046887b7eed92f6ddd0e3e9b` passed [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51982030330) and [preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51982030310). Independent review found a pending report surviving draft removal. The follow-up clears the parent confirmation, keeps the prompt visible and tests reimport of the downloaded JSON. See the PR for superseding checks.

### 2026-12-27 — Physical club release and follow-up

- [#105](https://github.com/ClayAllan/SiliconWolfVillage/pull/105) shipped from `44547d7e828c3298c9751f94c415f17a6a7635d0` ([PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51982547165)) to `b39874c0a74850a01c8f10ba749f63e0f745183f` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51982902587), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51983114457)). Hosted synthetic roster and waitlist verified. Hosted registration awaits Owner setup.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up under DEC-010 adds judge review of duplicate ballots and revocable event organizers. Tests cover legacy data, authorization during conflicting writes and mobile ballot decisions. See the linked PR for final SHA, checks and independent review.

### 2026-12-27 — Compact club credentials

- [#106](https://github.com/ClayAllan/SiliconWolfVillage/pull/106) shipped from `a5d73f783471f4d2919490088b06d6cda2ae9c2c` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51988775884)) to `ed77de0c0224fa7b10f5d648ff100ad4efaa9cf3` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51989073764), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51989269380)).
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) under DEC-011 supports 22-character base64url club codes with 16 random bytes. Existing long codes and member digests remain valid. The hosted signup form is visible. Real credentials, registration and group-device acceptance are excluded from automated testing. See the linked PR for final SHA, checks and review.

### 2026-12-27 — Mobile entry follow-up

- [#107](https://github.com/ClayAllan/SiliconWolfVillage/pull/107) shipped from `d49b043a80e7b304230bac55966aa8eaf580b49d` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51992469501)) to `0efdfb24bc6b80ef8696c01dcbfd3690fd25f568` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51992778393), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51992972980)).
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up to DEC-011 supports 11-character codes generated from eight random bytes for mobile entry. Both earlier formats remain valid. No automatic rotation. See the linked PR for final checks and review.

### 2026-12-27 — Club substitutions without the Owner present

- [#108](https://github.com/ClayAllan/SiliconWolfVillage/pull/108) shipped from `31c265c23eb4a0c87303995523925e1bdeebf2b1` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51993160330)) to `43162f5508b2c7d2b1d4a370a3f463bff7ec6513` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51993486687), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51993689747)). [Hosted enrollment and cleanup](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8102491718) verified.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) under DEC-013 extends reopening to current event organizers. Regression coverage includes confirmation, stale rosters, revocation, relocking and rejecting mismatched reports. See the linked PR for final SHA, CI and review.

### 2026-12-27 — Physical club member passwords

- [#109](https://github.com/ClayAllan/SiliconWolfVillage/pull/109) shipped from reviewed `1ebcb94bf6fa7ad6a94ca9faf4e42994a6c5cfd8` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52004873283), 453 tests on each of Python 3.11, 3.12 and 3.14) to `e64f483f874f82d162c2295e7829c672ab576e48` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52005261371), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52005449515)).
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) under DEC-014 keeps invitations at enrollment only. Members can change their passwords and the Owner can reset them. Existing credentials work until replaced. Synthetic verification covers mobile login, reset, stale sessions and retained signups. See the linked PR for final evidence. Group-device and WeChat acceptance remain open.

### 2026-12-27 — Mobile meetup navigation and language

- [#110](https://github.com/ClayAllan/SiliconWolfVillage/pull/110) shipped from reviewed `129664fa1db6944e2eda3384594e3618a6645472` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52011679878), 458 tests on each of Python 3.11, 3.12 and 3.14) to `7f4da015cedd0e1a6c04a56f1715dbaa903d5550` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52012024978), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52012238315)).
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up moves personal signup controls above the roster, groups member and Owner settings, and binds judge actions to the selected event. Retains the separate Owner identity, existing permissions and data formats. See the linked PR for SHA, CI, review and deployment evidence. WeChat and group-device acceptance remain open.

### 2026-12-27 — Member-created meetups

- [#111](https://github.com/ClayAllan/SiliconWolfVillage/pull/111) shipped from reviewed `a44af3efa7d7d398508ac569b57d99c16576ea5d` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52020611100), 461 tests per Python version) to `2fb1b6a59bb00bea09ab7366cfb67c9c3d3a285f` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52020977125), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52021173273), [hosted demo](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8105557378)).
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) under DEC-015 allows members to publish and adjust their own open events. Optional creator metadata on active club records grants no judge or reopening powers. Legacy tables remain organizer-managed. See the linked PR and Issue for exact verification and deployment results. WeChat and group-device checks remain open.

### 2026-12-27 — Meetup selector and README entry points

- [#112](https://github.com/ClayAllan/SiliconWolfVillage/pull/112) merged reviewed `f4446a4ff29d22f641c47c44595b58fea445b9fc` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52085941049), 465 tests per Python version) as `58915a9b93ee251750ed0f9a1f82383cca7f41bb` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52086263367), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52086470845)). The [hosted demo](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8116696331) confirmed publishing and management after an approved restart.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up reproduced a stale selector label on a demo identity change in Chrome. Refresh the selector when displayed options change, retain the chosen event by ID, and document all four entry points and creator controls in the README. No change to permissions or data. See the linked PR and Issue for final checks and hosted results.

### 2026-12-27 · In-person electronic tables ([#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104))

- [#113](https://github.com/ClayAllan/SiliconWolfVillage/pull/113) merged reviewed `11f825c5062efe853ce00e69894a6f7e092b0ae0` ([PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52094221816), 466 tests per version, [preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52094221782)) as `3ec9856bb5231f09214fc9a9855076ec0c629aac` ([main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52094671994), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52094871577)). [Hosted demo](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8118078178) verified ownership labels in both directions.
- DEC-016 retains paper play and adds two electronic modes on this base. Synthetic coverage includes simultaneous seat selection, private views, full rounds, exile PK, reconnect, missing process state, judge-only drafts and terminal write retry. See the linked issue for exact release checks. Hosted demo and real group-device acceptance are distinct.

### 2026-12-27 · Hosting examples ([#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104))

- [#114](https://github.com/ClayAllan/SiliconWolfVillage/pull/114) merged reviewed `a81d4765c6dd4cd90c6a5754401cc10c600481dc` as `c6c9f1ce25a245b2e054e00f7eb95f0c4865454a`. [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52099544884) and [main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52100441856) passed 489 per version. [Preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52099544876), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52100653864) and [both hosted synthetic tables](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8119116641) verified, the latter after a separate Owner-approved reboot.
- Add a mode switcher to the club example and let the lobby preview open either electronic example. Reuse the isolated synthetic tables. See #104 for release evidence. No changes to real accounts, game rules or persistent data.

### 2026-12-27 · Automatic referee audio ([#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104))

- [#115](https://github.com/ClayAllan/SiliconWolfVillage/pull/115) merged independently reviewed `252657f781bebfd185fd9dc877b5967dcc3813d4` as `c1f94f543861bdadfa77ea41177e99cc668acc61`. [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52105102540) ran 492 cases per version. [Main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52105424559), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52105643318) and [hosted examples](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8119868035) passed.
- Add opt-in public announcements to the organizer’s own automatic table, its demo and the existing public display. The bundled Mandarin cues and effects were produced with Sound and edited locally. Only the public script and public timer drive playback. No changes to roles, game timing, rules, credentials or persisted data. See #104 for exact release evidence and remaining group-device checks.

### 2026-12-27 UTC — Club seating and registration ([#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104))

- Verified main `bd609737cade8fa36a6667c68e06462af57da993` after [#116](https://github.com/ClayAllan/SiliconWolfVillage/pull/116). Reviewed head `822200a707e10362c6f21c933a351b553cf7f71c` passed [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52125875794) with 496 tests per interpreter. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52126376048), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52126582466) and [hosted audio](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8123450645) passed.
- Put attendance and signup above the roster. Reuse twelve original numbered portraits on automatic, public and human judge screens. Day votes start on a portrait. Night actions and private history stay concealed until opened. Keep server projections, action validation, rules and persistence unchanged. Local mobile checks covered promotion, archive, mode switching, reselection, privacy reset, contested seating and public visibility. Track exact release evidence and outstanding in-person testing on #104.

### 2026-12-27 UTC — Two-column in-person table ([#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104))

- Verified main `faeb1cac8fd84a2584b181ce5a41d086f9b80743` after [#117](https://github.com/ClayAllan/SiliconWolfVillage/pull/117), reviewed head `efbbad8593f877d9906b74ada03cd0e243a89c52`. [PR](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52147563137) and [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52147878150) passed 496 tests per interpreter. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52148115613) and [hosted check](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8126749471) passed.
- Implement DEC-017 across all three hosting modes and their examples. Current-seat cues are separate from previous messages. The same opted-in speaker can give one anonymous reminder, recorded with the existing Sound voice and trimmed locally. No automatic choices or change to the data store. Chrome exercised the 320/390 px examples, desktop and mobile judge, private masking and the overdue guard window. See #104 for release checks and remaining on-device observations.

### 2026-12-27 UTC — Automatic night confirmations ([#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104))

- Verified main `36547f834e3bfac4d48fa70884b5c018eece5845` after [#118](https://github.com/ClayAllan/SiliconWolfVillage/pull/118), reviewed HEAD `b60831d88cc7fec0a8aff176ace198433c11c6c6`. [PR](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52157981237) and [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52158684509) ran 497 tests per interpreter. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52158953261) passed before the [authorized reboot and hosted check](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8128566895).
- DEC-018 makes one eligible wolf's first valid choice final and keeps the seer and hunter waiting for personal acknowledgment. The shared example uses the same actions. Synthetic tests cover concurrent decisions, late confirmation, reconnection, pause and privacy. See #104 for release and hosted evidence. Group phone checks remain open.

### 2026-12-27 UTC — In-person board sizes, election settlement and example controls

- Verified main `2676b086b9b3a2c2ae8b91d84fe85769156837e5` after [#119](https://github.com/ClayAllan/SiliconWolfVillage/pull/119), reviewed HEAD `910aec9c945206ac0d9a5b9ad69a7eb3648b1598`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52164332088) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52164662854) ran 502 tests each on Python 3.11/3.12/3.14. [Deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52164916060) and [hosted observations](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8129513736) cover different surfaces.
- DEC-019 extends all in-person modes and examples to 8–12 seats. The example follows pending players without acting. A local Chrome walkthrough using a synthetic clock reached the report and stats after 90 actions, including sheriff PK, shooting, last words and badge transfer. The judge browser suite covered both explosion thresholds. See [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) for release evidence and group testing still open.

### 2026-12-27 UTC — In-person breaks, private cues and practice

- [#120](https://github.com/ClayAllan/SiliconWolfVillage/pull/120) merged as `de99c3833e567f228fe00c5dac931d09f17137c5`. Reviewed HEAD `2f3023547fca0a152cf0545cf7cf05f6235593b2`, [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52170400251) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52170709263) passed 516 tests per Python 3.11/3.12/3.14 job. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52170980739) and [hosted evidence](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8130454011) cover the previous release.
- DEC-020 adds timed breaks, role practice, night cues and exile PK interruption. Synthetic verification covers individual confirmations, concealed hands during breaks, 8–12 player practice and multi-session Chrome. See [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) for exact release evidence and open group acceptance.

### 2026-12-28 UTC — Mobile results and spoken seat numbers

- [#121](https://github.com/ClayAllan/SiliconWolfVillage/pull/121) merged as `1de720c94e539836e82019137719edc7b0297563`. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52177472024), [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52177723565) and [hosted checks](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8131507948) apply to that base.
- The [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up separates archived results from the live polling grid, replaces the twelve seat calls and adds DEC-021 night handovers. Synthetic Chrome checks covered 320–430 px, the last public announcement, refresh, recap navigation, audio timing and local speech fallback. See the issue for release checks. WeChat playback and live group use require separate observation.

### 2026-12-28 UTC — Hosted handovers verified and mechanical board in development

- [#122](https://github.com/ClayAllan/SiliconWolfVillage/pull/122) merged as `46615a1280334b2e1ccabfc5fc9c4bcf907070f5`. [Reviewed](https://github.com/ClayAllan/SiliconWolfVillage/pull/122#issuecomment-8158937327) HEAD `fc14a9d44f63494ee4fe32de8cf485c7c9bbf978`, [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52350226908) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52350998174) passed 531 tests per Python 3.11/3.12/3.14 job. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52351372315) passed while the club still showed old assets. After one authorized reboot, the [hosted example](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8159272429) confirmed the audio bytes, 3 s handovers, mobile result and recap.
- DEC-022 adds a separate 12-seat preset for three hosting modes, practice and public rules. Only new mechanical events need a board field. Keep production writes and deployment separate from synthetic checks. See [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) for review and test evidence.

### 2026-12-28 UTC — Mechanical board release preparation

- [#123](https://github.com/ClayAllan/SiliconWolfVillage/pull/123) code HEAD `d4a9ffbc7ff15319b4482d677ad4c63d2e7afe4e` against `46615a1280334b2e1ccabfc5fc9c4bcf907070f5` passed [551 tests and wheel builds per Python version](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52355991463), [preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52355991474) and [synthetic browser checks](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8159932044).
- DEC-023 preflight verified encrypted backup recovery, byte equality and identical normalized reads using both revisions, without a production write. Synthetic checks showed old readers reject even cancelled mechanical events. [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) tracks final review, merge and deployment evidence.

### 2026-12-28 UTC — Mechanical release verified and audio follow-up

- [#123](https://github.com/ClayAllan/SiliconWolfVillage/pull/123) merged as `8b0423fa3ae344965670d3eb9e4c5cdc13c15dd7` after [review of `3d605c5e702e049d2078e36b4933591c0791425c`](https://github.com/ClayAllan/SiliconWolfVillage/pull/123#issuecomment-8160125593). [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52358013475) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52358631075) passed 551 tests per Python 3.11/3.12/3.14 job. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52358999164) and [hosted examples](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8160419984) verified the release.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up corrects the pronunciation of 暂停 in three clips and protects already-public morning results when the next prompt arrives early. No change to disclosure timing, action windows, referee rules or storage.

### 2026-12-28 UTC — Audio release and variable mechanical decks

- [#124](https://github.com/ClayAllan/SiliconWolfVillage/pull/124) merged as `ff005d616bb7d5e949bfd5a6c0b35ed59bfdbf59` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/124#issuecomment-8161297720). [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52365181006) passed 552 cases per Python 3.11/3.12/3.14 job. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52366511484) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52366863904) passed. Mobile Chrome examples verified both audio files, the 3 s handover and the dawn announcement. WeChat listening remains open.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) DEC-024 adds the smaller mechanical variants and dual guard to both judges. Existing event and report fields are retained. Preserve the expanded reader after the first smaller mechanical event.

### 2026-12-28 UTC — Mechanical variants merged and illustrated club guide

- [#125](https://github.com/ClayAllan/SiliconWolfVillage/pull/125) merged as `a51876954f2fb03f5d1adce66e27cd6c246cc409` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/125#issuecomment-8161947299) on `cf45030d0bf278266923299b19778c8681e1b117`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52369539552) passed 555 tests on each of Python 3.11, 3.12 and 3.14. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52370130790) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52370503808) passed. Two fresh hosted club examples still showed the prior catalog. Check both phases together.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) now has illustrated public role information, card-based choices, a fixed reference for each table and a shortcut into isolated practice. No new persistent fields or decisions. Group listening and manual WeChat acceptance remain open.

### 2026-12-28 UTC — Hosted club guide and portrait path

- [#126](https://github.com/ClayAllan/SiliconWolfVillage/pull/126) merged as `71ef81af7e1bb23bf8cf2b47db6f517a507d227d`. [Reviewed head](https://github.com/ClayAllan/SiliconWolfVillage/pull/126#issuecomment-8162397888) `e8c6aa1daaa95cc4f1ed186cd916ca637b77fd60` passed [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52372556559) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52373388956) with 559 tests per Python 3.11/3.12/3.14 job. [Lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52373757800) passed.
- Hosted public demos confirmed 9-seat paper, 10-seat digital human hosting, 9-seat practice and 11-seat automatic hosting after one authorized reboot. The portrait URL returned HTTP 200 with HTML at the site root. Resolving it within the app mount returned the exact JPEG. [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up covers both card views, URL regression and browser decoding. No storage or gameplay changes.

### 2026-12-28 UTC — Unified public role catalogue

- [#127](https://github.com/ClayAllan/SiliconWolfVillage/pull/127) merged as `bc992186b2e21d5ff10c63653920e706d0c2151b`. [Reviewed head](https://github.com/ClayAllan/SiliconWolfVillage/pull/127#issuecomment-8162686692) `9dd623a0032d1f887c13c17bc281fbf634e8259e` passed [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52374795426) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52375357194), 560 tests per interpreter. [Smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52375728882) passed but [hosted art](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8162877208) remained stale.
- DEC-025 starts with the 16-role library, shared illustrated sheets, original SVG fallback and browser verification. Player hands and engine registries remain separate. V2 storage and multiple games follow independently.

## 2026-12-28 UTC · [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) · Catalogue and club V2

- [#128](https://github.com/ClayAllan/SiliconWolfVillage/pull/128) [reviewed](https://github.com/ClayAllan/SiliconWolfVillage/pull/128#issuecomment-8163756025) HEAD `002b310502983f560198b1459cd69124102345b0`, merged as `452321515ffccbd2d57cb81501981f005d14f8d3`. [Tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52381924229) passed 562 per Python 3.11/3.12/3.14 job. [Preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52381924220), [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52382416685) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52382707398) passed. Local browser confirmed the 16/14/8 catalogue and fallback. Three public sessions still showed the older build.
- DEC-025 follow-up on this base adds stable IDs, sequential games, immutable terminal reports and a two-step migration. Synthetic tests cover stale phones, changing attendance and judges, mobile replay and fenced recovery. A read-only rehearsal verified protected backup recovery and complete reconciliation. Keep production on V1 until the hosted V2 marker, unmodified source and full readback pass. Track release evidence on #104.

## 2026-12-28 UTC · [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) · Multi-game acceptance

- [#129](https://github.com/ClayAllan/SiliconWolfVillage/pull/129) [reviewed](https://github.com/ClayAllan/SiliconWolfVillage/pull/129#issuecomment-8164265286) HEAD `e3d86a0629787637344fc9cc7703d20a24d42f98`, merged as `c9a6f254375e81dbcefb78993a80d30dc3a2597b`. [PR](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52385303985) and [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52389562770) passed 592 tests and built wheels on each of Python 3.11/3.12/3.14. [Preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52385304038) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52389961334) passed. Windows had timeout failures during regression testing. Isolated reruns passed and the final main suite passed with five skips.
- Two anonymous hosted checks still showed the old lobby, no decodable club guide art and no V2 marker. V1 retained. Mobile acceptance identified odd seats stacked before even seats. Render one pair per row and check physical coordinates and DOM order at 320, 390 and 768 px.

## 2026-12-28 UTC · [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8165525072) · Production V2 cutover

- [#130](https://github.com/ClayAllan/SiliconWolfVillage/pull/130) [reviewed](https://github.com/ClayAllan/SiliconWolfVillage/pull/130#issuecomment-8165075948) HEAD `1511575afdaf7f6e6bcbd1b32144e6e51408f066`, merged as `512160cc1ad1471c10de02fff9f5f490b9d32100`. [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52390736466) and [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52391277545) each passed 592 tests and built wheels per Python 3.11/3.12/3.14 job. [Preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52390736487) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52391647615) passed.
- The old runtime persisted. After protected backup recovery, rehearsal and a clear locked-game check, the single restart in DEC-026 was used. Hosted V2 marker and both decoded portrait sheets passed. Switched to read-only V2, verified each report and restored the original logical snapshot for comparison, then enabled writes and reconciled again. App store reads passed. No active game data or credentials recorded here.
- Hosted mobile demo completed two games with attendance changes, new judge, seat assignment, per-game replay, stats and closure. Actual group acceptance remains separate.

## 2026-12-29 Beijing · [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) · Member profiles

- [#131](https://github.com/ClayAllan/SiliconWolfVillage/pull/131) landed at `9e65c5e5e2002635dc63db1c67f2eb19f87247c1`. [Main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52394315809) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52394699543) succeeded. Anonymous hosted guide and picker verification passed separately.
- DEC-027 approves staged development. Synthetic tests cover normalized registration, credential continuity, conflict recovery, locked rosters, schema 3 and 4, swapped seats, old exports and ID totals. The protected V2 preflight uses read-only operations. Production backup, rollout and real-device checks remain separate.

## 2026-12-29 (Beijing) — Club profile reader and mobile UI

- [#132](https://github.com/ClayAllan/SiliconWolfVillage/pull/132) merged as `6be098d8c608eca78f431886e9a55791ec2d2aca`. On `453e38503fd32109166d5d9d06c91a352878eb52` the Codex review completed without findings. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52404330193) passed Python 3.11/3.12/3.14 (614 each), wheels and browser checks.
- Companion work for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) covers 36 presets, the personal centre, public table cards and offline exports. Synthetic Chrome checks exercised 320/360/390/430 widths, decoded WebP, fallback, duplicate portraits, swaps, local preferences and two polling intervals. WeChat hardware, hosted release, live backup and staged enablement remain unverified. No production configuration or data operation.

## 2026-12-29 (Beijing) — Profile UI merged, hosted update pending

- [#133](https://github.com/ClayAllan/SiliconWolfVillage/pull/133) merged as `90aa038448309c3591695ac5afe0390df7ccecc0` after a clean Codex review of `57295ce65dfa384bcd58c6a6f8371eaa782a586a`. [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52405363854), [full app preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52405363858) and [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52405837931) passed, including 621 tests each on Python 3.11, 3.12 and 3.14. The standalone browser and wheel content checks passed locally. Existing Actions workflows are unchanged.
- [Lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52406195255) passed. [#104 checklist](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) records the missing hosted profile marker and anonymous demo controls. Production backup, enablement and WeChat acceptance remain open.

## 2026-12-29 (Beijing) — Hosted profile reader verified

- [#134](https://github.com/ClayAllan/SiliconWolfVillage/pull/134) merged as `923d7a7a2036655ba4a2a9e5268bb74ae8bb6a7b`. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52407021452) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52407356792) passed. The club still served the old page.
- After the DEC-028 no-lock check and one restart, `python tests/run_club_personal_browser.py --hosted` passed in Chrome. [#104 evidence](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) covers the anonymous profile card, three decoded sheets, 36 choices, save, restore, preferences and history. Live edits, protected backup and WeChat device acceptance remain separate.

- In the hosted anonymous 390 px examples, the automatic and human electronic tables each decoded all 12 seat portraits and made zero additional WebP requests over 3.4 seconds after loading.
- [#135](https://github.com/ClayAllan/SiliconWolfVillage/pull/135) adds the isolated profile and table browser tests to pull requests, plus packaged asset verification on all three Python versions. The workflow uses read-only repository permissions and no production credentials. The [first mobile job](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52412998425/job/162129446961) passed on `7c862760ec4b74a3682af9f38f049245f1d0d7ba`.

### 2026-12-29 Beijing — Protected club rollout

- [#135](https://github.com/ClayAllan/SiliconWolfVillage/pull/135) merged at `e6d7410c701f577ca9cc36e11bd3743fc889e92f` after review of `516634a4e43b5eadfba8783741dd6cad6b9deff9` and [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52413316606). [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52413816651) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52414161773) passed.
- Under DEC-029, the encrypted backup and read-back matched the V2 manifest, archives, member associations and statistics. No games were locked at verification. Added a separate setting with commit-bound checks for registration, locks and edits. See [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) for deployment evidence. Live device acceptance remains separate.

### 2026-12-29 — Club profiles enabled under DEC-029

- [#136](https://github.com/ClayAllan/SiliconWolfVillage/pull/136) merged at `cca21f77c80cfcadf8203423627c7ee1e8a59776`. Review on `a6de8cc429d4e7b26d86e5334b6cddb0b39fa60f` completed without findings. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52416297181) and [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52416695378) passed 627 tests per Python version (3.11, 3.12, 3.14) and packaged assets. PR browser jobs, [zero-API preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52416297184) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52416997692) passed.
- [#104 evidence](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) records hosted verification of `off`, `snapshots`, `avatars` and `full`. Only the separate private setting changed. The hosted demo passed portrait selection and restoration. No restart or credential change was needed. Real member writes and physical device acceptance were not exercised.

### 2026-12-29 — Reproduce stale signups and bind consent to the displayed game

- [#137](https://github.com/ClayAllan/SiliconWolfVillage/pull/137) merged at `f23d20a6715f3ade8deea1ceda55262be334de01`. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52418309025) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52418597839) passed. Anonymous registration was still full. The hosted app received the synthetic extra event parameter and rejected it under the old allowlist.
- [DEC-030 acceptance](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8178513350). Before editing production code, `SignupReviewTest.test_original_five_and_single_changes` failed for all seven changed arrangements on that base. Both controls passed. The fix checks every storage attempt, including a synthetic 409, before changing queues or bench intentions. No schema change.

### 2026-12-29 — [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8178513350) · DEC-030 A

- [#138](https://github.com/ClayAllan/SiliconWolfVillage/pull/138) merged at `62b4c579b69c0a940784b534c171aea6c9e06504`. Codex reviewed `581143e4d96c9322cb3f176f37494ca1a34fe0ee`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52476486458), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52477535264) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52477934420) passed. Anonymous Chrome verified the signup-review marker, full registration controls, waitlisting and promotion in the paper example without a restart.

### 2026-12-29 — [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8178513350) · DEC-030 B

- [#139](https://github.com/ClayAllan/SiliconWolfVillage/pull/139) merged at `b89c1507b7794724f7cbf869a4d96d2769091f11`. Codex reviewed `16b9e75f97c8313681126ae71945da42a75e0eca`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52478168519), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52478698781) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52479113101) passed. The hosted anonymous page retained the locator without revealing a target. Full registration controls and the paper demo queue passed. No restart.

### 2026-12-29 — [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8178513350) · DEC-030 C

- [#140](https://github.com/ClayAllan/SiliconWolfVillage/pull/140) merged at `69d2e77125a023dc8cbfae00f77b22f0bcd12c13`. Codex reviewed `782685f73152bc59520ea3f5b14f4f54523dbca1`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52480832110), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52481701865) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52482062457) passed. Anonymous Chrome confirmed the full registration controls and locator, demo waitlist promotion, no checklist for a human-judged player and one pending acknowledgement on the automatic host screen. No restart.

- On the first #140 head, simultaneous navigation and a stale button could write to the old event while showing success on the new one. Reproduced with Streamlit AppTest before adding the switch and action-selection guards. [Final review](https://github.com/ClayAllan/SiliconWolfVillage/pull/140#issuecomment-8179385044) cleared the revised head. PR tests passed 645 cases per Python version plus packaged assets and the 8/12-seat four-session Chromium journeys.
- The 8-seat fixture archived a game, preserved its profile snapshot and required fresh readiness in game two. The 12-seat fixture lost its in-memory deal and retained the manual void gate. Local Chrome also passed offline paper export and reimport, human judgment, denied audio/wake, old-command rejection and foreground resync. Within the cache window, ten polling rounds with either display used one read and zero writes at both sizes. Real players, WeChat and speaker audibility remain unverified.

### 2026-12-29 — Meeting layout follow-up

- [#141](https://github.com/ClayAllan/SiliconWolfVillage/pull/141) reviewed at `bd20f40e69704fe439f1102d9d3ef1a096d95504`, merged at `98755074302f0855cb2801da3c365c4650952c83`. [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52482618165), [main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52483212697) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52483575923) passed.
- [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) Owner follow-up requested a synchronized two-column signup view. A single plan now drives the personal seat, meeting chart and editor. The lock dialog uses the same ordering function. Synthetic checks cover a first signup assigned seat 04, planned substitutes, odd sizes and a post-lock electronic swap.
- [#142](https://github.com/ClayAllan/SiliconWolfVillage/pull/142) merged at `1cb2d56628bf434fe641c5494aaf721d58fcf516` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/142#issuecomment-8180338664) of `1d5d4a22ad3a8862f2e3760348e54c61f1db3af6`. [PR checks](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52488320611), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52489536606) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52489908983) passed. Python 3.11, 3.12 and 3.14 each passed 649 regression and two packaging tests. Two browser sessions verified the move to 04 on refresh, then a move to 12 and reload. Anonymous hosted Chrome verified the unnumbered queue and one mirrored chart after shuffling the disposable example. See [#104 acceptance](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8180836389) for coverage and remaining real-player and WeChat checks.

### 2026-12-29 — [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) · DEC-032 meeting synchronization

- [#143](https://github.com/ClayAllan/SiliconWolfVillage/pull/143) reviewed at `c18b800dcf2bf5d814f009ec3db8b608dabf7d5f`, merged at `8c2c262f1b63517596e48388764980d24ed5d3c7`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52490777625), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52491304706), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52491756667) and the [hosted example](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8180836389) passed.
- Four-second foreground checks compare a local counter. In the synthetic private store, 12 sessions × 150 idle checks made zero requests. A burst of 12 readers shared two GETs for one document read. Interactive requests, profile settings and transaction retries retain their existing checks. No heartbeat writes. Offline tests cover failed responses, revocation, read/write races, second confirmation, promotion and seat edits.
- [#144](https://github.com/ClayAllan/SiliconWolfVillage/pull/144) merged at `8804dc2c62f20bdffb1b09e1b5da4705a28e01c7` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/144#issuecomment-8181525260) of `cb9184dc3511d0808fb328e0a3eb75d823456139`. [PR checks](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52495065081), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52495899248) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52496320623) passed. Python 3.11, 3.12 and 3.14 each passed 654 tests and two packaging checks. The v6 recovery timeout passed on local replay and the unchanged CI retry. Anonymous Chrome verified the deployed entry marker and isolated demo. See [#104 acceptance](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8181759534) for the three-session checks and separate manual acceptance.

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

### 2026-12-30 · DEC-033 meeting workflow

- [#104 scope](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8198121360) confirmed on main `61510d4688d8cc5001e08ecd193f2af8ae92ce6c` after #145 (CI 52497469249, smoke 52497914114). Separate event creation from signup. Direct organizers to share or check attendance. Remove empty signup placeholders and preserve seating, stale consent and the automatic update budget.
- Isolated 8/12-seat browser journeys exercised four sessions, role separation, reconnect, lock, archive or process loss. Two-device tests covered last-place consent, promotion, seat changes and draft protection across five widths and two themes. No live credentials or players in tests.

### 2026-12-30 · Meeting UI deployed, prepare read compatibility

- #146 final 6319d19c510522c93c98643b31de0e79578f040a, review 8198192474 and PR CI 52602697850 (656 tests per Python). Merged as 831dd89de6d26d39f21006d14fde80e2f4dd5054. Anonymous 390 px demo exercised tentative signup, waitlist, promotion and draft return. Main CI 52603932127 launched.
- #104 read-first stage accepts neutral frozen cards and six trial combinations. Keep old defaults and nine enabled presets. Validate server write fences, frozen choices, old reports and wolf team scoring.

### 2026-12-30 · #104 · Rollout check after #147

- [#147](https://github.com/ClayAllan/SiliconWolfVillage/pull/147) merged at `8f43727cba9cf2658cf8db351578b7e7b5b9d775` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/147#issuecomment-8198483676) of `c984a92ac9a063f5ad88928a3f62f9ac5501eabe`. [CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52604410988), [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52605236563) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52605638867) passed. #146 [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52603932127) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52604389272) passed too.
- Multiple anonymous club reads showed old dependencies. An isolated hot update from 831dd89 preserved synthetic login throttling, the open deal, sync feed and existing session, then started all nine existing automatic presets. No process restart or production writes.

### 2026-12-30 · #104 · Reader gate passed

- [#148](https://github.com/ClayAllan/SiliconWolfVillage/pull/148) merged at `71cc220bb1e745b015ddc1b2f3b0bc39ff563cca`. [Review](https://github.com/ClayAllan/SiliconWolfVillage/pull/148#issuecomment-8198852212) covered `87e0234e08ec09e844f167916b4122445e211e49`. [CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52606911456) passed 664 tests on each Python. The hosted public entry showed both readers, nine playable decks and the old writer. Chrome completed the anonymous profile example. No restart.

### 2026-12-30 · #104 · Neutral profile release

- #148 [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52607774428) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52608279908) passed. [#149](https://github.com/ClayAllan/SiliconWolfVillage/pull/149) merged at `0d94d5b7117fde89eee4f3db4a3121175c0d05d8` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/149#issuecomment-8199046049) of `d7cd5d5bf4f3055a0bb83620c85f64a7037746ed`. [CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52608218038) passed 667 tests per Python. The hosted entry showed both readers and the new writer with nine playable decks. Anonymous Chrome checked neutral art, gallery, save, cancel, old snapshots and restoration. Local 8/12-player isolated sessions exercised swaps and reconnection.

### 2026-12-30 · #104 · Guard trial release

- #149 [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52609288305) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52609719943) passed. [#150](https://github.com/ClayAllan/SiliconWolfVillage/pull/150) merged at `2cd28192e0d95cb8fb957856b86fda24b976eac9` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/150#issuecomment-8199236810) of `e05d48e5ca39deba2713e0448f1ac84aa9b04fd9`. [CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52609500423) ran 678 tests per Python including two not yet enabled. Anonymous Chrome saw 12 playable decks, rejected a stale size change and started 8-seat guard practice. Twelve local human-judge simulations reached the result screen.

### 2026-12-30 · #104 · Six opt-in trials deployed

- #150 [main](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52610169017) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52610667336) passed. [#151](https://github.com/ClayAllan/SiliconWolfVillage/pull/151) merged at `b73b011aaeed6780490a30b073046dfb420d340c` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/151#issuecomment-8199368050) of `378a96b0024198ea50aa75370d8f0453124587ff`. [PR tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52610367015) ran 697 tests on each of Python 3.11, 3.12 and 3.14. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52611048880) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52611583282) passed.
- Local synthetic checks covered 90 service paths, 24 new human-judge games in offline Chrome, private trials, the original judge and table suites, two-game rotation, archive integrity, reconfiguration and 8/12-seat multi-session journeys. Twelve synthetic viewers together needed no idle repository calls and one two-request refresh after a change.
- Anonymous Chrome confirmed 15 playable presets and practiced guard, White Wolf King and Grave Keeper. The hosted blank assistant matched local output byte for byte (SHA-256 `4d81e426edadd35f56b99ca7db979d02bea7b0046765ec69f11a7b2501e5e605`) and worked offline. No production write, restart, settings change or paid request. Real players, WeChat, speaker quality and balance remain separate.
- For later club source updates, keep the matching MEETING_LAYOUT constants in app.py and ui/club_ui.py in sync. Revisit the explicit module list and shared state contract in ui/club_release.py when changing dependencies or session types. Verify actual anonymous entry markers and the downloadable catalogue separately from lobby smoke. Never restart to clear a cache without authorization.
