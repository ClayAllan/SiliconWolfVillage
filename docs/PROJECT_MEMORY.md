# Project Memory — SiliconWolfVillage

> **GitHub is the project's long-term memory. ChatGPT conversations are temporary work sessions.**
>
> Repository: [ClayAllan/SiliconWolfVillage](https://github.com/ClayAllan/SiliconWolfVillage)

## Purpose

This page is the entry point for every future ChatGPT, Codex, Antigravity, or human work session. It defines where durable knowledge lives, which source wins when records disagree, and how work is handed off without replaying long conversations.

Read [AGENTS.md](../AGENTS.md) before acting. It contains the mandatory collaboration and engineering rules.

## Canonical memory map

| Record | Responsibility | Update rule |
|---|---|---|
| [AGENTS.md](../AGENTS.md) | Repository-wide rules for AI and human contributors | Change only when the collaboration/governance process changes |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Current state, exact snapshot SHA, open work, CI/deployment evidence, next actions | Update after every material state change |
| [decisions/OWNER_DECISIONS.md](decisions/OWNER_DECISIONS.md) | Explicit Owner decisions, deferred decisions, constraints and supersession history | Append; never invent or silently rewrite a decision |
| [WORKLOG.md](WORKLOG.md) | Significant milestones and evidence | Append concise dated entries; not a chat transcript |
| [SESSION_HANDOFF_TEMPLATE.md](SESSION_HANDOFF_TEMPLATE.md) | Minimal prompt for a fresh ChatGPT session | Update only if the startup protocol changes |
| [pull_request_template.md](../.github/pull_request_template.md) | Enforces issue linkage, exact-SHA test evidence, review status, and durable-record updates on every PR | Use for every pull request |
| [User-facing README](../README.md) | User-facing project introduction and capabilities | Update for user-visible product changes |
| [audits/](audits/) | Dated technical findings, evidence, fixes and residual risks | Preserve historical context; append status updates rather than falsifying the original baseline |
| [manuals/](manuals/) | Current operational and technical procedures | Update when procedures or acceptance criteria change |
| [reports/](reports/) | Historical implementation/design reports | Retain as supporting history; do not assume they describe current code |

GitHub Issues are the task/acceptance ledger. Pull requests are the proposed-change and review ledger. GitHub Actions and deployment smoke runs are the test/deployment evidence ledger.

## Source-of-truth rules

When records disagree:

1. The current verified commit and code define what is implemented.
2. The Owner decision ledger defines what the Owner explicitly authorized.
3. An open Issue defines the current task and its acceptance criteria.
4. A PR's exact HEAD diff, reviews, unresolved threads and checks define its review state.
5. The latest successful deployment smoke and exact marker define what is confirmed in production.
6. PROJECT_STATUS is a convenient snapshot, not an authority over live GitHub.
7. WORKLOG and dated audit reports explain how the project reached its current state.
8. Chat history and model memory are temporary context. They must never be the only place where an important decision or result exists.

If a record is stale, correct it through a focused PR and state the exact SHA it describes.

## Start-of-session protocol

1. Read `AGENTS.md`, this file, and `PROJECT_STATUS.md`.
2. Query GitHub for the current `main` SHA; do not trust the SHA printed in a previous conversation.
3. List open Issues and PRs. For the active task, read the Issue, current PR, exact base/head SHAs, diff, review threads, review submissions, and required checks.
4. Read the latest deployment smoke only if the task affects production, or if production state is relevant to acceptance.
5. Read only the specific source files, tests, manuals and audit records needed for the task.
6. Continue the existing task. Do not repeat completed audits or reopen closed work without new evidence.

## End-of-session protocol

Before handing off:

1. Ensure every change is committed through a PR; report whether it is open, merged, or blocked.
2. Verify the final `main` SHA after merge. If the merge changes substantive project state, refresh PROJECT_STATUS. If the merge itself is only a status/work-log synchronization, record its merge SHA in WORKLOG and do not open a recursive status-only PR.
3. Append one WORKLOG entry for the meaningful milestone, with exact SHA, PR/Issue, CI run and deployment evidence as applicable.
4. Record actual Owner decisions and their scope in OWNER_DECISIONS. Keep proposals and deferred decisions clearly distinguished.
5. Update the active Issue checklist only when evidence supports a state change.
6. State exactly what remains, who must act, and what evidence will close it.
7. Provide the next session with the short prompt in SESSION_HANDOFF_TEMPLATE; do not paste a long transcript.

## Evidence and privacy

Store durable project facts, not secrets or private player data. Never commit API keys, access tokens, room invitations, raw private saves, real player identities, private reasoning, or unredacted runtime logs. Link to GitHub Actions runs and PRs instead of copying large logs.

Do not mark human-in-the-loop tasks complete based on offline tests. The Owner waived the live testing requested by Issue #53 on 2026-12-23. See [DEC-002](decisions/OWNER_DECISIONS.md). Keep unperformed checks unchecked.

## Current task entry point

- [Issue #53 — historical live acceptance scope, waived by DEC-002](https://github.com/ClayAllan/SiliconWolfVillage/issues/53)
- [Optional live checklist and local browser regression](manuals/真人入座与存档线上验收清单.md)
- [Current project status](PROJECT_STATUS.md)
- [Issue #104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) · [Club V2 release and recovery](manuals/俱乐部数据升级.md) · DEC-025

This index intentionally avoids duplicating live status values. Always re-query GitHub before acting.
