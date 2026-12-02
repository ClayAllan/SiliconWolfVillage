# Contributing to SiliconWolfVillage

Thank you for considering a contribution. SiliconWolfVillage is a Python/Streamlit implementation of a 12-player AI Werewolf game. The Python engine is authoritative for game rules and state; model output is untrusted input that must be validated before it can affect the game.

## Before starting

- Check the open pull requests and recent commits before duplicating work.
- For a substantial change, open or discuss an issue first so its scope and acceptance criteria are clear.
- Do not change canonical game rules, role behavior, win conditions, privacy boundaries, or save formats without explicit maintainer approval.
- Do not include API keys, credentials, private player saves, session directories, real user data, or unredacted logs in commits, issues, fixtures, or screenshots.

## Development setup

Use Python 3.11 or newer. The CI matrix currently covers Python 3.11, 3.12, and 3.14.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m streamlit run app.py
```

Tests must not call paid model APIs or depend on real player data. Use deterministic fakes and synthetic fixtures. If a change affects browser behavior, run the relevant browser check or explain why it cannot be run.

## Pull requests

- Use a focused branch and keep each PR limited to one coherent change.
- Describe the problem, intended behavior, affected boundaries, and any migration or compatibility implications.
- Add regression tests for bug fixes and security-sensitive behavior.
- Report the exact commit SHA tested and the Python versions/checks that passed. Do not describe a check as passing unless its result is visible in CI.
- Request review for the exact final HEAD. Address or explicitly disposition review findings before merge.
- Do not bypass required checks or branch protection. Do not merge a PR with unresolved blocking findings.
- Update relevant documentation and the project status handoff when a material milestone or acceptance state changes.

## Security and privacy expectations

Treat model responses, uploaded saves, replay files, room invitations, and browser-provided values as untrusted. Preserve server-side authorization and validation; UI hiding alone is not an access-control boundary. Keep private game state and role information isolated by the existing view/permission model.

Never weaken save schema validation, path validation, secret handling, or spectator authorization to make a test pass. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Licensing

A repository license has not yet been selected by the project owner. Until a LICENSE file is added, do not assume that the repository grants permission to redistribute, relicense, or reuse its code beyond rights provided by applicable law. Contributions are submitted for review; no additional contributor license agreement is implied by this guide.
