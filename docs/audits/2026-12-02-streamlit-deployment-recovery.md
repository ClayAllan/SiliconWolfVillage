# Streamlit Cloud deployment recovery — 2026-12-02

- Main baseline: 1ed47196706c62f68270434e5cbf47d0ea19f228
- Fix branch: fix/streamlit-save-package-import-guard
- Validated branch HEAD: 28485422fbd4144bf34d8bfcd7631ab5b546c619
- Triggering deployment smoke runs: 46795007975 and 46799804804
- Failed-job retry: run 46799804804, job 143198669696
- Validation run: 46805588141

## 1. Observed production symptom

After PR #40 introduced the v6 private-save package import, the Streamlit deployment smoke began failing. The browser received HTTP 200, but the app's Streamlit frame displayed a startup error. The visible traceback consistently pointed to the top-level import in app.py:

\`from storage.save_package import store_uploaded_save, load_save_file, MAX_SAVE_PACKAGE_BYTES\`

The same symptom was observed on two separate deployment smoke runs and again after retrying the latest failed run.

The Streamlit Cloud page redacts the underlying exception. The available browser evidence therefore identifies the failing import boundary but does not prove whether the underlying cause is a stale module, an incomplete rollout, or another import-time exception. This report deliberately does not claim a more specific root cause than the evidence supports.

## 2. Recovery behavior

The app now loads the private-save API through a guarded module loader. A Codex P2 finding caught a subtle flaw in the first draft: `importlib.reload()` retains names removed from a newer module. The final implementation executes the tracked source into an isolated namespace, and a regression test seeds an incomplete stale module in `sys.modules` to prove that retained names cannot satisfy the API check:

- Resolve the tracked source file directly and execute it into a fresh module namespace using `spec_from_file_location` / `module_from_spec`; do not trust a retained `sys.modules` object or use `importlib.reload()`.
- Require the complete API surface: upload, read, validation, byte limit, and explicit API version.
- Reject unsupported API versions or invalid size limits.
- Log the underlying import exception server-side for diagnosis.
- If the module is absent, stale, incomplete, or raises during import, keep the main game UI available in degraded mode.
- In degraded mode, disable private-save upload, restore, and export. Existing session save files are retained; no unsafe fallback parser is used.
- Keep an explicit guard in load_game() so callers cannot bypass the disabled UI.

The current save module exposes SAVE_PACKAGE_API_VERSION = 1. The app uses distinct READY and DEGRADED build markers.

## 3. Deployment smoke behavior

The deployment smoke now requires:

\`SWV-20261202-PR41-SAVE-READY-V1\`

It fails immediately if the app starts in degraded mode with:

\`SWV-20261202-PR41-SAVE-DEGRADED-V1\`

This distinguishes a running but incomplete app from a fully deployed app. The smoke check no longer treats a successful HTTP response as sufficient evidence of a healthy Streamlit application.

## 4. Regression coverage and CI

The branch adds tests for:

- App startup when storage.save_package is unavailable.
- Disabled private-save import controls in degraded mode.
- The degraded build marker.
- The explicit save-package API version and required functions.
- Existing save/restore round trips and the existing archive-download consent flow.

At validated HEAD d43304cd9cfb6ffcc394f826ba5ac5d3fc9600c5:

- Python 3.11: 300 tests passed; wheel built.
- Python 3.12: 300 tests passed; wheel built.
- Browser ZIP download check: passed.
- Full app zero-API preview in Chromium: passed.

No model API requests, real player data, game-rule changes, or production save-file mutations were involved.

## 5. Acceptance boundary

The code-level startup guard and CI validation are complete. Production deployment is not yet accepted until a post-merge Streamlit smoke run confirms the READY marker.

If the deployment shows the DEGRADED marker, private-save operations remain intentionally disabled. The next diagnostic step is to inspect Streamlit Cloud's server logs or restart the app from its Manage app controls, then rerun the deployment smoke. Do not mark deployment healthy solely because the page returns HTTP 200.


## 6. Exact-build marker follow-up — 2026-12-02

After PR #43 merged as `accfbc22697e8e12e3a273ed08a140ee2b02b9c0`, deployment smoke run `46808796004` still observed the PR #41 DEGRADED marker. PR #43 had not changed the marker, so that observation could not distinguish whether Streamlit Cloud was serving the PR #42 or PR #43 source tree. It is therefore not evidence that the PR #43 code itself was deployed and failed.

The next verification uses a unique `SWV-20261202-PR44-SAVE-READY-V1` / `SWV-20261202-PR44-SAVE-DEGRADED-V1` pair. A READY result will prove the new build is serving with the complete save API; a DEGRADED result will prove the new build is serving but the save loader still fails; absence of both markers will indicate the expected build has not reached Streamlit Cloud within the smoke window.


## 7. Runtime diagnostic follow-up — 2026-12-02

The PR #44 exact-build smoke confirms that Streamlit Cloud serves the PR #44 app but reports the save package as DEGRADED. The browser-visible marker alone does not expose the server-side exception, and the GitHub Actions job cannot access Streamlit Cloud's private server logs.

This follow-up adds a temporary, path-redacted diagnostic caption when the save loader fails. It reports only:
- Python major/minor version;
- whether the expected `storage/save_package.py` source file exists;
- the loader class;
- the final traceback frame basename and line;
- a sanitized exception category/message (module names and import errors only; no absolute paths or traceback).

The deployment smoke captures a screenshot and prints that diagnostic when it observes the exact PR #44 DEGRADED marker. This is diagnostic instrumentation only: it does not enable save operations, weaken schema validation, or claim to fix the underlying import failure. Remove the temporary UI diagnostic after the production failure is resolved.


## 8. Exact diagnostic-build identity

The diagnostic instrumentation is itself versioned as `SWV-20261202-PR45-SAVE-READY-V1` / `SWV-20261202-PR45-SAVE-DEGRADED-V1`. The deployment smoke requires these PR #45 markers so it cannot mistake the previously deployed PR #44 app for the diagnostic build. The PR #44 markers remain historical evidence only.


## 9. Root cause confirmed by PR #45 diagnostic deployment

Deployment smoke run `46811844862` served the exact PR #45 build and captured the following sanitized diagnostic:

```text
python=3.14
source=present
loader=SourceFileLoader
at=save_package.py:18
ImportError: cannot import name 'validate_archive_basename' from 'storage.replay_recorder'
```

This confirms a stale `storage.replay_recorder` object in the long-running Streamlit process: the current tracked source contains both validators, but the cached module object did not expose them. The failure is not caused by a missing `save_package.py` file or by an absent validator in the current repository source.

## 10. Cache-boundary repair — PR #46

The two shared path validators now live in the leaf module `storage/path_validation.py`. The save-package loader and game engine import them directly from this module rather than relying on the potentially stale `storage.replay_recorder` cache. `storage.replay_recorder` re-exports the same functions for compatibility with existing callers.

A regression test loads `save_package.py` while deliberately placing an incomplete stale `storage.replay_recorder` module in `sys.modules`; the save package must still load and expose the full validation API.

The new deployment identity is `SWV-20261202-PR46-SAVE-READY-V1` / `SWV-20261202-PR46-SAVE-DEGRADED-V1`. This repair remains unaccepted for production until the exact PR #46 build is observed in READY mode. The temporary public diagnostic must be removed after the production recovery is confirmed.


The CI matrix is expanded to Python 3.14 as well as 3.11 and 3.12 because the production diagnostic identified Streamlit Cloud's runtime as Python 3.14.

## 11. Post-merge CI efficiency

The real-browser ZIP download check remains required on pull requests, where it validates the candidate code before merge. It is skipped on push-to-main because the same exact source has already passed the required pre-merge check. This avoids repeating Chromium installation after merge and allows the post-merge deployment smoke to start promptly. Python 3.11 / 3.12 / 3.14 regression suites and wheel builds still run on both PR and main pushes.


## 12. Production recovery confirmed — 2026-12-02

Two post-merge deployment smoke runs confirmed the exact PR #46 READY marker:
- Run `46813564399`, main application merge `9b40de17bdac4bfe8daacd4e41472313090566b1`.
- Run `46813872605`, latest main at that point `d503f6ed24c5b729019ee5ed6a2cecc9c68b91d7`.

Both reported `SWV-20261202-PR46-SAVE-READY-V1`, HTTP 200, and `Deployed Streamlit build confirmed`. The degraded-mode screenshot step was skipped, as expected for READY. This is the first confirmed production recovery after the stale recorder-cache failure.

PR #48 removes the temporary public diagnostic caption and diagnostic helper. The loader continues to log the full exception server-side and continues to fail closed. The next exact-build smoke will require `SWV-20261202-PR48-SAVE-READY-V1`.


## 13. Final production recovery — PR #48 — 2026-12-02

The production root cause was confirmed by the exact PR #45 diagnostic deployment (run `46811844862`): Streamlit Cloud was running Python 3.14 and the cached `storage.replay_recorder` module did not expose `validate_archive_basename`, although the tracked source defined the validator. The save package therefore failed while importing a shared path validator from a stale long-running module object.

PR #46 moved the shared path validators into the leaf module `storage/path_validation.py`. Both `storage/save_package.py` and the game engine now import from that leaf module; `storage.replay_recorder` retains compatibility re-exports. A regression test deliberately seeds an incomplete stale `storage.replay_recorder` object in `sys.modules` and confirms that the save API still loads.

Production recovery was confirmed by exact READY markers:
- PR #46 main run `46813564399`, marker `SWV-20261202-PR46-SAVE-READY-V1`.
- PR #46 follow-up main run `46813872605`, same READY marker.
- PR #48 main run `46814697467`, marker `SWV-20261202-PR48-SAVE-READY-V1`, HTTP 200, job `deployed-build` success.

PR #48 removed the temporary public diagnostic caption/helper after recovery. Normal server-side exception logging and fail-closed behavior remain. Current main at this audit update: `2a5109c6f393689646ea24ffd15fc9ec16a8e9a0`.

**Disposition:** production deployment recovery is accepted. This confirms the save validation API loaded in the deployed application; it does not replace separate end-to-end acceptance of manual human gameplay workflows.

## 2026-12-23 — Deployment smoke response status

[Issue #72](https://github.com/ClayAllan/SiliconWolfVillage/issues/72) records a synthetic Chromium response that returned HTTP 503 with the expected READY text. The prior workflow logged the 503 but exited successfully. This reproduction used a local interception and does not invalidate the HTTP 200 results above.

The smoke check now requires HTTP 200 from the top-level navigation and the exact visible READY marker in a page frame on that attempt. Missing and non-200 responses retry within the existing budget. An observed degraded build or startup error remains terminal. Run `python -m unittest discover -s tests -p test_deployment_smoke.py -v` to exercise the workflow with offline fixtures.
