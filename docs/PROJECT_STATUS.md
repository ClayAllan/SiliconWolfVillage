# SiliconWolfVillage — Project Status

> Snapshot date: 2026-12-30 (Beijing)
> Repository: [ClayAllan/SiliconWolfVillage](https://github.com/ClayAllan/SiliconWolfVillage)  
> Main SHA at snapshot: `b73b011aaeed6780490a30b073046dfb420d340c`

This file is the compact handoff for future ChatGPT/Codex sessions. It is not a substitute for live GitHub checks: always verify the current main SHA, open PRs/issues, and latest deployment smoke before acting. If `main` advances only because of a status/work-log synchronization PR, do not create recursive status-only PRs; record that merge in `WORKLOG.md`.

[PR #96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) integrates the [BUAA optimization handoff](reports/BUAA_OPTIMIZATION_HANDOFF.md) at `d122d24020a672c26c9329ef061abd27dae7dc38` with the snapshot above. The original campus head was `7fa002d5b967441f3117aee59e5cfb70fd84ee38`. The campus work is pending merge. See the [integration report](reports/BUAA_INTEGRATION_REPORT.md) for offline regression, campus isolation, budget protection and browser measurements. [Functional CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51415836859) passed 419 tests per Python version, builds and browser recovery. The follow-up at `39c1e4d` stops metered peers on refusal headers and supports both SDK transports. The next follow-up at `5cb4d0d` pauses after refused campus summaries and suppresses queued requests. Confirm final HEAD checks and review on the PR. The two historical campus 403 responses remain unexplained.

## 1. Current deployment state

- **DEC-033 is live.** [#151](https://github.com/ClayAllan/SiliconWolfVillage/pull/151) completes the [#104 release](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8198121360). [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52611048880) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52611583282) passed. Chrome verified both readers, the neutral writer, 15 playable presets, practice and an offline download on the public site. On rollback keep the latest compatible readers and disable new trial creation first. See [club instructions and verification](manuals/线下俱乐部.md). Keep player usability, physical devices, room audio and balance open.

- **DEC-032 is live.** [#144](https://github.com/ClayAllan/SiliconWolfVillage/pull/144) merged at `8804dc2c62f20bdffb1b09e1b5da4705a28e01c7` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/144#issuecomment-8181525260) of `cb9184dc3511d0808fb328e0a3eb75d823456139`. [PR checks](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52495065081), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52495899248) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52496320623) passed. Meeting pages compare an in-process revision every four seconds. Idle checks use no private-store requests. Changed views share a short-lived read with per-viewer authorization. See [#104 acceptance](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8181759534) for test boundaries and [the guide](manuals/线下俱乐部.md) for edit pauses and manual recovery.

- **DEC-031 is live.** [#142](https://github.com/ClayAllan/SiliconWolfVillage/pull/142) merged at `1cb2d56628bf434fe641c5494aaf721d58fcf516` after [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/142#issuecomment-8180338664) of `1d5d4a22ad3a8862f2e3760348e54c61f1db3af6`. [PR checks](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52488320611), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52489536606) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52489908983) passed. The two-column meeting view shows seat numbers only for the proposed plan. After lock, the judge assistant or electronic table may change seats independently. [#104 acceptance](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8180836389) covers the hosted demo and separate device checks.

- [#140](https://github.com/ClayAllan/SiliconWolfVillage/pull/140) merged at `69d2e77125a023dc8cbfae00f77b22f0bcd12c13`. Codex reviewed `782685f73152bc59520ea3f5b14f4f54523dbca1`. [PR CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52480832110), [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52481701865) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52482062457) passed. Anonymous Chrome confirmed the full registration controls and locator, demo waitlist promotion, no checklist for a human-judged player and one pending acknowledgement on the automatic host screen. No restart.

- **DEC-030 is live.** [#138](https://github.com/ClayAllan/SiliconWolfVillage/pull/138) protects signup consent and [#139](https://github.com/ClayAllan/SiliconWolfVillage/pull/139) resolves gathering links after login. #140 adds private readiness and wake synchronization. [#104 evidence](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8178513350) separates synthetic tests and anonymous examples from the outstanding real-device checks. See the [club manual](manuals/线下俱乐部.md#合成数据验收).

- **Member profiles are live.** [#136](https://github.com/ClayAllan/SiliconWolfVillage/pull/136) passed [main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52416695378) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52416997692). DEC-029 rollout reached `full` after verifying each hosted stage. The anonymous registration page exposes the optional nickname field. No real account was used. See the [member guide](manuals/线下俱乐部.md#个人中心与头像) and [acceptance record](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667). WeChat and in-person checks remain open.

- [#135](https://github.com/ClayAllan/SiliconWolfVillage/pull/135) added mobile and packaged avatar regression coverage. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52413816651) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52414161773) passed. The protected V2 backup and independent comparison passed. DEC-029 authorizes the staged release. Check the [current stage and acceptance evidence](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) before any maintenance.

- [#132](https://github.com/ClayAllan/SiliconWolfVillage/pull/132) and [#133](https://github.com/ClayAllan/SiliconWolfVillage/pull/133) merged the V2 profile reader, gated edits, frozen game records, mobile personal centre and 36 presets. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52405837931) passed 621 tests per Python version and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52406195255) succeeded.
- **Hosted reader and demo verified.** After [#134](https://github.com/ClayAllan/SiliconWolfVillage/pull/134), the old club page persisted despite a passing lobby smoke. One authorized restart under DEC-028 restored the expected reader. [Anonymous checks](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) verified all three avatar sheets, editing and restoration in the disposable demo. At that point live edits were still disabled.

- [#131](https://github.com/ClayAllan/SiliconWolfVillage/pull/131) synchronized the previously verified guide and V2 records.

- [Hosted acceptance for #128–#130](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8165525072) completed on `512160cc1ad1471c10de02fff9f5f490b9d32100`. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52391277545) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52391647615) passed. Anonymous browser checks verified both original portrait sheets, the 16/14/8 role filters, club guide, example picker, V2 marker and two consecutive sample games.
- The private store is now **V2, writable, multiple games enabled**. Full reconciliation passed both before and after enabling writes. Preserve V2 compatibility and independent reports. Never repeat the initial migration or restore a stale V1 snapshot over new activity. See [recovery guidance](manuals/俱乐部数据升级.md). The one-time reboot authorization in DEC-026 was used.

- [#126](https://github.com/ClayAllan/SiliconWolfVillage/pull/126) shipped the field guide, picker and opening notes. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52373388956) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52373757800) passed. Hosted examples after one authorized reboot confirmed all three modes and the new presets. The root-relative portrait URL returned HTML. Recheck the actual JPEG and visible cards after the mount-path fix.
- [#125](https://github.com/ClayAllan/SiliconWolfVillage/pull/125) merged the smaller mechanical presets and dual guard. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52370130790) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52370503808) passed.

- [#124](https://github.com/ClayAllan/SiliconWolfVillage/pull/124) corrected pause audio and dawn reports. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52366511484) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52366863904) passed. Hosted examples matched the new recording and completed the morning result after one authorized reboot.

- [#123](https://github.com/ClayAllan/SiliconWolfVillage/pull/123) shipped the mechanical wolf and medium. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52358631075), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52358999164) and the [hosted examples](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8160419984) passed after a separately authorized reboot.

- [#122](https://github.com/ClayAllan/SiliconWolfVillage/pull/122) shipped mobile results, recorded seat calls and three-second handovers. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52350998174) and [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52351372315) passed. [Hosted example](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8159272429) verified the new audio, timing and recap after one Owner-authorized reboot.

- [#121](https://github.com/ClayAllan/SiliconWolfVillage/pull/121) shipped breaks, private cues and role practice. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52177472024), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52177723565) and [hosted example evidence](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8131507948) cover that release.

- [#120](https://github.com/ClayAllan/SiliconWolfVillage/pull/120) shipped 8–12 seats, optional elections and updated death handling. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52170709263), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52170980739) and the [hosted example](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8130454011) passed after one authorized reboot.

- [#119](https://github.com/ClayAllan/SiliconWolfVillage/pull/119) shipped the shared wolf choice and personal night acknowledgments. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52164662854), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52164916060) and the [hosted example](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8129513736) were checked.

- [#118](https://github.com/ClayAllan/SiliconWolfVillage/pull/118) shipped the two-column club table. [Main tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52158684509) and [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52158953261) passed. The [hosted example](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8128566895) showed the new layout after the authorized reboot.
- [#117](https://github.com/ClayAllan/SiliconWolfVillage/pull/117) put actions on numbered portraits. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52147878150), [smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52148115613) and [hosted checks](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8126749471) passed without a reboot.
- [#116](https://github.com/ClayAllan/SiliconWolfVillage/pull/116) shipped opt-in automatic referee audio. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52126376048), [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52126582466) and [hosted audio retest](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8123450645) passed after the authorized reboot.
- [#115](https://github.com/ClayAllan/SiliconWolfVillage/pull/115) unified club and lobby examples. [Hosted retest](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8119868035) covered both modes without a reboot.
- [#114](https://github.com/ClayAllan/SiliconWolfVillage/pull/114) added electronic human and automatic hosting. [Main CI](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52100441856), [lobby smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/52100653864) and [hosted demo after authorized reboot](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8119116641) passed. Check the actual club page separately from the lobby marker.

- Confirmed production recovery: PR #46 fixed the stale recorder-module cache dependency.
- Root cause: Streamlit Cloud's long-running Python 3.14 process retained an old `storage.replay_recorder` module object without `validate_archive_basename`. The current source file contained the function, but the cached module did not.
- Fix: validators now live in the leaf module `storage/path_validation.py`; `storage/save_package.py` and `engine/game_engine.py` import directly from it. `storage.replay_recorder` re-exports the functions for compatibility.
- Confirmed READY evidence:
  - Smoke run [46813564399](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46813564399): `SWV-20261202-PR46-SAVE-READY-V1`, HTTP 200, exact build confirmed.
  - Smoke run [46813872605](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46813872605): same exact READY marker, HTTP 200, exact build confirmed.
- PR #48 removed temporary public diagnostics and changed the marker to `SWV-20261202-PR48-SAVE-READY-V1`.
- PR #48 smoke run [46814697467](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46814697467) confirmed `SWV-20261202-PR48-SAVE-READY-V1` and HTTP 200. Subsequent changes through PR #60 left that runtime marker unchanged.
- [Deployment smoke 51364370160](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364370160) confirmed HTTP 200 with the visible `SWV-20261202-PR48-SAVE-READY-V1` marker and the 390 px remote lobby on #101. This covers the deployed main only. No rooms were created.
- The app fails closed: if the complete v6 validation API cannot load, save import/restore/export remain disabled. Never bypass schema validation.

## 2. CI and release gates

- Regression matrix: Python 3.11, 3.12, and 3.14.
- PR #48 application cleanup: 303 tests passed on each Python version; wheel builds passed.
- PR #50 documentation-only audit update: Python 3.11/3.12/3.14 each passed 303 tests, wheel build passed, and Browser ZIP download passed.
- PR #52 human gameplay test coverage: Python 3.11/3.12/3.14 each passed 311 tests, wheel build passed, Browser ZIP download passed, and Codex reviewed exact HEAD `16ad53ca9e57dc4baef0876cb4abcc61e6a14d8f` with no findings.
- Main run [46820351608](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46820351608) on `e360815155a3f2c14a3a076613a680708bda86ab`: Python 3.11/3.12/3.14 each passed 311 tests and wheel build; Browser ZIP is intentionally skipped on push-to-main.
- PR #56 exact HEAD `06fa2b6b5ecb7c674bcd9ee75def94725ea12ddb` passed Python 3.11/3.12/3.14 and Browser ZIP checks; Codex re-reviewed that exact final HEAD with no findings after a P3 link correction.
- Main run [46823170626](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823170626) on `5eb747930b59eb5d0d718e3d8d5d39b112cda146`: 311 tests and wheel build passed on all three Python versions.
- Main run [46823888155](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46823888155) on `43d5a232ad1307e539ad35ac292818bce77719a6`: 311 tests and wheel build passed on all three Python versions.
- Earlier main run [46824520982](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46824520982) and [deployment smoke](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/46824643094) passed on `7aca27aab9c950666027875522f4b0dccd93d1e5`.
- [PR #60 checks](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/47187213096) passed on `b98edcdc4458ed1ae9bdf14d08a6a4fec75c4707`, including Browser ZIP. [Main run 47187597846](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/47187597846) on `bf9a2caec2b07477e5278af55a2d581fae5833c4` passed 318 tests and the wheel build on all three versions.
- [PR #61 tests](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51310428442), [preview](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51310428452) and [review](https://github.com/ClayAllan/SiliconWolfVillage/pull/61#issuecomment-7989177116) passed on `0ca99fa8932e8b94c16fdeca349e0985e9fbfb3d`. [Main run 51310989144](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51310989144) passed 322 tests and built the wheel on each of Python 3.11, 3.12 and 3.14.
- [PR #63](https://github.com/ClayAllan/SiliconWolfVillage/pull/63) closed [#62](https://github.com/ClayAllan/SiliconWolfVillage/issues/62). The required PR job `Browser ZIP download` now runs both ZIP downloads and synthetic two-session v6 recovery. [Both steps passed](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51314465589/job/158521740577). Push runs skip this job. [Main run 51314966159](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51314966159) passed 322 tests and built the wheel on each of Python 3.11, 3.12 and 3.14.
- [PR #65](https://github.com/ClayAllan/SiliconWolfVillage/pull/65) upgraded five workflows to Node.js 24 actions. [Main CI 51316200132](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51316200132) passed 322 tests and wheel builds on each of Python 3.11, 3.12 and 3.14. [Issue #64](https://github.com/ClayAllan/SiliconWolfVillage/issues/64) closed after deployment verification.
- [PR #67](https://github.com/ClayAllan/SiliconWolfVillage/pull/67) fixed private download formatting at the 16 MiB limit. [Main CI 51321222470](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51321222470) passed 323 tests and wheel builds on each of Python 3.11, 3.12 and 3.14. [Issue #66](https://github.com/ClayAllan/SiliconWolfVillage/issues/66) closed after deployment verification.
- [PR #69](https://github.com/ClayAllan/SiliconWolfVillage/pull/69) fixed the manual save writer at the same boundary. [Main CI 51326826761](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51326826761) passed 324 tests and wheel builds on each of Python 3.11, 3.12 and 3.14. [Issue #68](https://github.com/ClayAllan/SiliconWolfVillage/issues/68) closed after deployment verification.
- [PR #71](https://github.com/ClayAllan/SiliconWolfVillage/pull/71) isolated symlink-dependent tests. [Main CI 51328043603](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51328043603) passed 331 tests and wheel builds on each Linux Python version. The [independent Windows retest](https://github.com/ClayAllan/SiliconWolfVillage/issues/70) passed 326 tests and skipped only the five real-link cases on WinError 1314.
- Full-app Chromium zero-API preview is a separate PR check.
- [PR #73](https://github.com/ClayAllan/SiliconWolfVillage/pull/73) tightened deployment verification. [Main CI 51329052408](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51329052408) passed 336 tests and wheel builds on each Python version. [Issue #72](https://github.com/ClayAllan/SiliconWolfVillage/issues/72) closed after the updated smoke passed.
- [PR #75](https://github.com/ClayAllan/SiliconWolfVillage/pull/75) — Clear the ZIP cache on metadata errors. [Main CI 51330041097](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51330041097) passed 338 tests and wheel builds on each Python version. [Issue #74](https://github.com/ClayAllan/SiliconWolfVillage/issues/74) closed after deployment verification.
- [PR #77](https://github.com/ClayAllan/SiliconWolfVillage/pull/77) — Publish the MIT license under DEC-003. [Main CI 51336783396](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51336783396) passed 338 tests and wheel builds on each Python version. [Issue #76](https://github.com/ClayAllan/SiliconWolfVillage/issues/76) closed after deployment verification.
- [PR #79](https://github.com/ClayAllan/SiliconWolfVillage/pull/79) — Guide first-game setup, seating and actions. [Main CI 51338233080](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51338233080) passed 341 tests and wheel builds on each Python version. [Issue #78](https://github.com/ClayAllan/SiliconWolfVillage/issues/78) closed after deployment verification.
- [PR #81](https://github.com/ClayAllan/SiliconWolfVillage/pull/81) — Seek to authorized replay phase boundaries. [Main CI 51341626592](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51341626592) passed 346 tests and wheel builds on each Python version. [Issue #80](https://github.com/ClayAllan/SiliconWolfVillage/issues/80) closed after deployment verification.
- [PR #83](https://github.com/ClayAllan/SiliconWolfVillage/pull/83) — Filter the loaded public archive timeline. [Main CI 51342782559](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51342782559) passed 349 tests and wheel builds on each Python version. [Issue #82](https://github.com/ClayAllan/SiliconWolfVillage/issues/82) closed after deployment verification.
- [PR #85](https://github.com/ClayAllan/SiliconWolfVillage/pull/85) — Bind each human action to its single seat (H0). [Main CI 51344234040](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51344234040) passed 356 tests and wheel builds on each Python version. [Issue #84](https://github.com/ClayAllan/SiliconWolfVillage/issues/84) closed after deployment verification.
- [PR #87](https://github.com/ClayAllan/SiliconWolfVillage/pull/87) — Isolate player grants and static seats (H1). [Main CI 51346175190](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51346175190) passed 360 tests and wheel builds on each Python version. [Issue #86](https://github.com/ClayAllan/SiliconWolfVillage/issues/86) closed after deployment verification.
- [PR #89](https://github.com/ClayAllan/SiliconWolfVillage/pull/89) — Serialize seat-bound human turns (H2). [Main CI 51347142208](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51347142208) passed 363 tests and wheel builds on each Python version. [Issue #88](https://github.com/ClayAllan/SiliconWolfVillage/issues/88) closed after deployment verification.
- [PR #91](https://github.com/ClayAllan/SiliconWolfVillage/pull/91) — Isolate private role channels and vote outcomes (H3). [Main CI 51349047044](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51349047044) passed 373 tests and wheel builds on each Python version. [Issue #90](https://github.com/ClayAllan/SiliconWolfVillage/issues/90) closed after deployment verification.
- [PR #93](https://github.com/ClayAllan/SiliconWolfVillage/pull/93) — Play mixed local games with offline agents and public replay (H4). [Main CI 51350797086](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51350797086) passed 378 tests and wheel builds on each Python version. [Issue #92](https://github.com/ClayAllan/SiliconWolfVillage/issues/92) closed after deployment verification.
- [PR #97](https://github.com/ClayAllan/SiliconWolfVillage/pull/97) — Stabilize four-process browser regression. [Main CI 51355872008](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51355872008) passed 389 tests and wheel builds on each Python version. [Issue #94](https://github.com/ClayAllan/SiliconWolfVillage/issues/94) closed after deployment verification.
- [PR #99](https://github.com/ClayAllan/SiliconWolfVillage/pull/99) — Isolate hosted games in expiring process memory. [Main CI 51359277662](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51359277662) passed 398 tests and wheel builds on each Python version. [Issue #98](https://github.com/ClayAllan/SiliconWolfVillage/issues/98) closed after deployment verification.
- [PR #101](https://github.com/ClayAllan/SiliconWolfVillage/pull/101) added the invite-only remote lobby and desktop/mobile play under DEC-007. [Main CI 51364026389](https://github.com/ClayAllan/SiliconWolfVillage/actions/runs/51364026389) passed on Python 3.11, 3.12 and 3.14.
- Deployment smoke must confirm HTTP 200 and the exact visible READY marker on the same navigation. See the [deployment audit](audits/2026-12-02-streamlit-deployment-recovery.md).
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
| #51 | Add contribution and security policies; license pending at that time | Merged |
| #52 | Expand human role action tests and add live acceptance checklist | Merged |
| #54 | Refresh project handoff after human acceptance coverage | Merged |
| #55 | Refresh project handoff after deployment smoke | Merged |
| #56 | Establish GitHub-backed project memory and agent workflow | Merged |
| #57 | Record project memory system merge and verified main state | Merged |
| #58 | Synchronize project memory after PR57 | Merged |
| #59 | Close the status synchronization loop | Merged |
| #60 | Add seven human action form tests | Merged |
| #61 | Select new v6 saves and imports, add browser recovery and comparison tools, record DEC-002 | Merged |
| #63 | Run synthetic v6 recovery on PRs and check save selection after rejected uploads | Merged |
| #65 | Upgrade checkout, setup-python and upload-artifact to v7 | Merged |
| #67 | Keep validated v6 downloads within the existing size limit | Merged |
| #69 | Write compact manual saves and test UTF-8 round trips at 16 MiB | Merged |
| #71 | Isolate Windows symlink privilege skips and retain Linux real-link coverage | Merged |
| #73 | Require HTTP 200 and visible READY on the same attempt | Merged |
| #75 | Clear the ZIP cache on metadata errors | Merged |
| #77 | Publish the MIT license under DEC-003 | Merged |
| #79 | Guide first-game setup, seating and actions | Merged |
| #81 | Seek to authorized replay phase boundaries | Merged |
| #83 | Filter the loaded public archive timeline | Merged |
| #85 | Bind each human action to its single seat (H0) | Merged |
| #87 | Isolate player grants and static seats (H1) | Merged |
| #89 | Serialize seat-bound human turns (H2) | Merged |
| #91 | Isolate private role channels and vote outcomes (H3) | Merged |
| #93 | Play mixed local games with offline agents and public replay (H4) | Merged |
| #97 | Stabilize four-process browser regression | Merged |
| #99 | Isolate hosted games in expiring process memory | Merged |
| #101 | Invite-only remote play on desktop and mobile | Merged |

SWV-AUD-010 is complete. SWV-AUD-013 is complete with the policies from #51 and the [MIT License](../LICENSE) from #77.

## 4. Remaining project work

1. The remote website shipped in #101 under DEC-007. The Owner handles Secrets. [#102](https://github.com/ClayAllan/SiliconWolfVillage/issues/102) tracks optional cross-network observations. [#95](https://github.com/ClayAllan/SiliconWolfVillage/issues/95) and draft [#96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96) track the separate [local BUAA profile](manuals/北航校园版.md) (see [campus results](reports/北航校园实测.md) and [reproduction steps](manuals/北航实测复现.md); two historical campus DeepSeek HTTP 403 responses remain unexplained).
2. The Owner waived the ten live checks in [Issue #53](https://github.com/ClayAllan/SiliconWolfVillage/issues/53) under [DEC-002](decisions/OWNER_DECISIONS.md). They remain unperformed. The local two-session Chrome regression uses synthetic data and a simulated provider.
3. [Issue #53](https://github.com/ClayAllan/SiliconWolfVillage/issues/53) is closed as not planned. The #61 save panel caption “保存或导入成功后会自动选中新存档” was not checked by the production smoke.

[Draft #103](https://github.com/ClayAllan/SiliconWolfVillage/pull/103) releases the corresponding remote session on explicit observer exit. Loopback verification only. The deployed site and optional cross-network checklist are unchanged.

## 5. Next actions

1. For [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104), check live configuration and the [rollout manual](manuals/俱乐部数据升级.md) before any further changes. Preserve V2 and multi-game writes. Check WeChat, screen wake and table audibility separately with players. Keep #103 separate. For [#96](https://github.com/ClayAllan/SiliconWolfVillage/pull/96), verify exact final HEAD, CI and review; investigate the two historical 403 responses only with authorized campus-side evidence and do not replay rejected content.
2. Preserve the copyright and permission notices in distributed copies.
3. Keep the automated lobby smoke separate from optional live game evidence.
4. Keep this file updated when the deployment state or next actions materially change.

## 6. Handoff instructions

Repository-wide agent rules are in [`AGENTS.md`](../AGENTS.md). Start with [`docs/PROJECT_MEMORY.md`](PROJECT_MEMORY.md), then verify live `main`, open PRs/issues, current checks, and latest deployment smoke. Use [`docs/SESSION_HANDOFF_TEMPLATE.md`](SESSION_HANDOFF_TEMPLATE.md) when opening a new ChatGPT session. Record Owner decisions in [`docs/decisions/OWNER_DECISIONS.md`](decisions/OWNER_DECISIONS.md) and significant completed work in [`docs/WORKLOG.md`](WORKLOG.md). Historical audit reports are evidence, not current status. The memory workflow was merged in PR #56; follow-up state synchronization is recorded in this entry.
