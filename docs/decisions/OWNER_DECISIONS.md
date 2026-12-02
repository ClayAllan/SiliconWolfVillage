# Owner Decisions Register

> This is the durable record of explicit Owner decisions and deferred Owner choices. It is not a place to turn an assistant recommendation into approval.
>
> Append new records. Do not delete or silently rewrite prior decisions. If a decision is superseded, add a new record linking the earlier one.

## Decision states

- **APPROVED** — explicit Owner approval is recorded, with scope and constraints.
- **DEFERRED** — the Owner decision is still outstanding; no implementation may assume a choice.
- **REJECTED** — the Owner explicitly declined the proposal.
- **SUPERSEDED** — a later explicit decision replaced this one; retain both records.
- **PROPOSED** — recommendation only; not authorized.

## Current decisions

### DEC-001 — Repository license selection

- **State:** DEFERRED
- **Recorded:** 2026-12-02
- **Decision:** No repository license has been selected. Do not add a LICENSE file or describe the repository as open source until the Owner explicitly selects and authorizes a license.
- **Scope:** Repository licensing and redistribution/reuse permissions.
- **Constraints:** Do not infer MIT, Apache-2.0, GPL, or any other license from public visibility, contribution, or assistant recommendations.
- **Evidence:** [CONTRIBUTING.md](../../CONTRIBUTING.md), [README.md](../../README.md), [initial audit](../audits/2026-12-02-initial-audit.md), PR #51.
- **Next action:** Ask the Owner for an explicit license choice only when licensing becomes relevant. Until then, keep the decision deferred.

## Standing governance constraints

These are repository rules, not substitutes for a specific Owner approval:

1. Do not change canonical game rules, role behavior, win conditions, privacy boundaries, or save formats without explicit maintainer/Owner approval.
2. The Python game engine is authoritative for rules and state. Model output is untrusted input and must be validated.
3. Preserve server-side authorization, role privacy, and fail-closed save validation. UI hiding is not access control.
4. Do not put credentials, private saves, room tokens, real player identities, private reasoning, or unredacted logs in repository records.

## New decision record template

Copy this block for each new explicit decision:

```markdown
### DEC-NNN — Short decision title

- **State:** APPROVED / DEFERRED / REJECTED / SUPERSEDED / PROPOSED
- **Recorded:** YYYY-MM-DD
- **Owner wording or faithful summary:**
- **Decision:**
- **Scope:**
- **Constraints / exclusions:**
- **Evidence:** Issue / PR / commit / meeting note
- **Supersedes:** DEC-NNN or None
- **Next action / revisit trigger:**
```

Only an explicit Owner statement can move a PROPOSED or DEFERRED item to APPROVED.
