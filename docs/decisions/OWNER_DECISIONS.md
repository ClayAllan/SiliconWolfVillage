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

- **State:** SUPERSEDED by DEC-003 (originally DEFERRED)
- **Recorded:** 2026-12-02
- **Decision:** No repository license has been selected. Do not add a LICENSE file or describe the repository as open source until the Owner explicitly selects and authorizes a license.
- **Scope:** Repository licensing and redistribution/reuse permissions.
- **Constraints:** Do not infer MIT, Apache-2.0, GPL, or any other license from public visibility, contribution, or assistant recommendations.
- **Evidence:** [CONTRIBUTING.md](../../CONTRIBUTING.md), [README.md](../../README.md), [initial audit](../audits/2026-12-02-initial-audit.md), PR #51.
- **Next action:** Ask the Owner for an explicit license choice only when licensing becomes relevant. Until then, keep the decision deferred.

### DEC-002 — Waive live player acceptance for Issue #53

- **State:** APPROVED
- **Recorded:** 2026-12-23
- **Decision:** The Owner waived manual player acceptance for [Issue #53](https://github.com/ClayAllan/SiliconWolfVillage/issues/53) and requested publication and merge after automated verification.
- **Scope:** This waiver applies only to the live human testing tracked by #53. Retain unchecked items as unperformed and close the live test request as no longer planned. Keep the checklist for optional future testing.
- **Constraints:** No change to game rules, privacy, save compatibility, paid API authorization, review or CI requirements. Automated tests do not establish live gameplay results.

### DEC-003 — Release project code under MIT

- **State:** APPROVED
- **Recorded:** 2026-12-23
- **Owner selection:** “MIT，允许商用和闭源再发布，须保留版权及许可声明”
- **Decision:** Publish the standard [MIT License](../../LICENSE) with Copyright (c) 2026 Clay Allan. Include the copyright and permission notices in all copies or substantial portions of the software.
- **Scope:** Project code and associated documentation. No additional contributor agreement or change to third-party terms.
- **Supersedes:** DEC-001. Its original deferral remains above for context.
- **Evidence:** Owner selection in the project session, recorded in [#76](https://github.com/ClayAllan/SiliconWolfVillage/issues/76). The [first commit](https://github.com/ClayAllan/SiliconWolfVillage/commit/558b68e97f7f4904180246616c6add3193223329) dates to 2026 and Clay Allan was the only author on main through #75.

### DEC-004 — Prioritize the first game experience

- **State:** APPROVED
- **Recorded:** 2026-12-23
- **Owner selection:** “优化首次开局体验，让新玩家更容易完成配置、入座和首次行动”
- **Scope:** Contextual Chinese guidance for setup, optional human seating, game start, waiting and the first action. Retain the AI-only and zero-API preview paths.
- **Constraints:** No new model requests for guidance or change to rules, permissions, privacy, save compatibility or billing. DEC-002 remains in effect.
- **Evidence:** Owner priority selection in the project session, tracked in [#78](https://github.com/ClayAllan/SiliconWolfVillage/issues/78).

### DEC-005 — Bind each human action to the current single seat (H0)

- **State:** APPROVED
- **Recorded:** 2026-12-23
- **Owner selection:** “多人真人同局，先做原设计的 H0，让每次行动明确绑定座位，暂不开放多人权限”
- **Scope:** [H0 in §11](../manuals/多人真人入局架构设计.md) only. Bind a pending action and its validation context to the one human seat in the current game. Preserve the current interface, interrupts, recovery and human-only submission.
- **Constraints:** H1 and later stages remain outside this decision. No new seats, grants, network access, model charges, rules, privacy or save changes.
- **Evidence:** Owner selection in the project session, tracked in [#84](https://github.com/ClayAllan/SiliconWolfVillage/issues/84).

### DEC-006 — Local multiplayer H1–H4

- **State:** APPROVED
- **Recorded:** 2026-12-23
- **Owner selection:** “完成 H1–H4，允许在本机同一服务中实现多人邀请、独立入座、行动、私密频道隔离和断线处理，并用多个浏览器验证可玩”。
- **Scope:** Extend DEC-005 to [H1–H4](../manuals/多人真人入局架构设计.md) within a single local service. Use independent invitations, a single engine and serial submissions, per-seat views, reconnect, audit and read-only replay. Verify with separate browsers and simulated agents.
- **Constraints:** Loopback only, opt-in. No public or hosted multiplayer, real model charges, accounts, network or deployment changes, gameplay changes, spectator upgrades or save migrations. No automatic human substitutes. DEC-002 remains unchanged.
- **Evidence:** Owner selection in the project session, tracked from [#86](https://github.com/ClayAllan/SiliconWolfVillage/issues/86).
- **Supersedes:** Only the H0 implementation limit in DEC-005. Preserve its single-human mode.

### DEC-007 — Invite-only remote games on the existing website

- **State:** APPROVED
- **Recorded:** 2026-12-23
- **Owner selection:** “用现有 Streamlit 网站加远程房间，朋友跨网络用浏览器加入，我的电脑可以关机。接受云端进程重启时房间失效”。“只允许持有开房密钥的人建房，朋友用房间链接和各自的席位邀请码加入”。“仅在房间存续期间保留，关房或超时后清理，公开回放只给受邀者”。
- **Decision:** The Owner manages and rotates the top-level SWV_REMOTE_HOST_KEY string in Streamlit Secrets. Disable creation when missing or weak. Require at least 32 characters, recommend 256 random bits. Close immediately on host request, expire after 30 minutes without a host or player, or at six hours from creation. Observers and failed requests cannot renew a room.
- **Scope:** Extend DEC-006 only for a separate hosted mode. Reuse the existing single-engine seat permissions and offline stand-ins. The link grants no rights. The host manages a specific room with its own key. Each player needs a separate invitation. Observers need a separate read-only public replay invitation. Server cleanup cannot recall data already delivered to clients.
- **Constraints:** Keep the existing local launcher loopback-only. No remote persistence, external model calls, gateway, new paid services, rule or save changes. No production configuration by the agent. The Owner configures Secrets. Live play is optional and is not a merge or release requirement.
- **Evidence:** Explicit selections in the project session, tracked in [#98](https://github.com/ClayAllan/SiliconWolfVillage/issues/98).

### DEC-008 — Moonlit Table interface

- **State:** APPROVED
- **Recorded:** 2026-12-26
- **Owner wording:** “就按这个方案直接帮我改吧，你提到的那几个提升游戏质感的细节也一起做了，注意保留原有的所有功能”
- **Scope:** Implement the selected moonlit village lobby, desktop and mobile table, day/night scenes, illustrated identities and card reveal, voting visualization and end-of-game timeline.
- **Constraints:** Retain existing play and spectator modes, replay, save and export features. No new game rules, permissions, account settings, production credentials or model calls.

### DEC-009 — Physical club and offline paper judge

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Add the separate physical club to the existing site, using a private GitHub data repository and an offline-capable judge. The Owner authorized publication through the project release process.
- **Scope:** Group-only registration, queue and volunteer judge, 12-seat paper games, terminal report and season statistics. The designated judge adjudicates physical games. Group members can read completed club records. The private repository retains revision history.
- **Constraints:** Keep the existing online engine, temporary remote games, online saves and permissions isolated. Do not publish private data or credentials. The Owner configures hosted Secrets. No paid infrastructure or model access.
- **Evidence:** [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104), explicit Owner selections in the implementation session.

### DEC-010 — Paper ballot disputes and revocable event organizers

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Keep the original ballot on a repeated show of hands in one round. Alert the judge and allow an explicit change or a void ballot. Let the Owner designate registered members to publish, adjust and cancel club events, with revocation at any time.
- **Constraints:** Event management only. No delegated credential administration, onward delegation, unlocking a started event or report privileges. Keep judge and Owner roles separate.
- **Evidence:** Explicit Owner selections in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up session.

### DEC-011 — Hosted signup and shorter club credentials

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Enable real club registration with assistance, involve the Owner where login or manual action is necessary, and shorten club credentials.
- **Scope:** Applies only to the physical club. Keep the remote host capability separate, preserve valid existing credentials, and keep the data repository private.
- **Evidence:** Direct Owner request in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) activation session.

### DEC-012 — Mobile entry length

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Refine DEC-011 to target approximately ten characters for club credentials.
- **Implementation scope:** 11 characters from eight random bytes for new credentials. Older values remain valid until individually changed. GitHub tokens and remote host keys are outside this change.
- **Evidence:** Explicit Owner follow-up in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) activation session.

### DEC-013 — Organizers may reopen locked club events

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Allow a designated event organizer to reopen a locked event for an on-site substitution without the Owner present. This supersedes only DEC-010's restriction on reopening.
- **Scope:** A locked, unarchived club event returns to registration with signups and judge retained. The designated judge confirms attendance again. No additional credential, delegation, archive or online-game permissions.
- **Evidence:** Direct Owner request in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) on-site substitution follow-up.

### DEC-014 — Member passwords and registration-only invitations

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Members choose an 8–16 character password. Returning members sign in with nickname and password alone. Keep the group invitation for registration.
- **Scope:** Supersedes DEC-012 for newly issued member credentials only. No change to Owner or group keys, organizer authority, remote rooms or game saves.
- **Evidence:** Direct Owner request in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) member login follow-up.

### DEC-015 — Member-created club events

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Any signed-in member may publish a club event. While registration is open, its creator may change its time and place, release the judge seat for a replacement or cancel that event.
- **Scope:** The Owner and designated organizers retain management of all events and exclusive reopening authority under DEC-013. No additional judge, archive, delegation or account privileges. Supersedes the restriction of publishing and open-event adjustments to organizers under DEC-010 only for members' own events.
- **Evidence:** Direct Owner request and explicit selection of the pre-lock scope in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) follow-up.

### DEC-016 — In-person electronic play for the standard twelve-seat board

- **State:** APPROVED
- **Recorded:** 2026-12-27
- **Owner decision:** Keep paper with a human judge. Add electronic dealing with a human judge and a twelve-player automatic mode. The assigned human judge may see the full deal. During automatic play nobody has a full-deal view. The event creator, club Owner and designated organizers may organize the automatic game. Allow replacements before the deal. Afterwards allow pause/resume or explicit void and redeal only.
- **Retention:** Keep active electronic deals and actions in cloud process memory only. An authenticated reconnect to the same process can resume. A lost process requires voiding and restarting. Only completed reports are added to the private repository, alongside existing signup and event metadata.
- **Exile tie:** In automatic in-person games only, tied leaders speak in turn. Other surviving players vote once more, with the sheriff still weighted at 1.5. A second tie exiles nobody.
- **Scope:** Extends DEC-009, DEC-013 and DEC-015 for the new in-person modes. Paper judging, online game rules, room access and saves remain unchanged.
- **Evidence:** Direct Owner request and three explicit decisions in the [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) electronic dealing follow-up.

### DEC-017 — In-person table layout and automatic action prompts

- **State:** APPROVED
- **Recorded:** 2026-12-27 UTC
- **Owner decision:** Adopt two columns of six players (1–6 down the left and 7–12 up the right), with instructions and controls in the middle, across in-person modes and examples. During automatic play, show the acting player's own options by default. Offer a privacy mode that requires an explicit tap. Nearby players could otherwise notice a screen change.
- **Timing:** Give an anonymous voice reminder when waiting for an overdue action. Continue waiting for the player's explicit choice. No automatic votes, passes, actions or changes to minimum waits.
- **Scope:** Presentation within DEC-016. No new access to other players' data, public-screen disclosures, retention or rules. Earlier private messages remain opt-in. The 60-second reminder for untimed choices is an implementation setting.
- **Evidence:** Direct Owner approval of all three proposed directions and the three-mode/example update for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104).

### DEC-018 — In-person night confirmations and one shared wolf decision

- **State:** APPROVED
- **Recorded:** 2026-12-27 UTC
- **Owner decision:** For in-person automatic play and its example, require the seer to acknowledge the inspected seat and camp after choosing a target, and the hunter to acknowledge the nightly ability to shoot. Preserve minimum waits and empty windows for eliminated roles. Keep the later death action separate.
- **Wolf team:** Adopt option B. Any wolf entitled to act that night may commit the agreed target or abstain for the whole pack. The first valid submission is final. Remove intent polling and individual knife votes. Show the decision and distinct teammate marks privately to eligible wolves. Preserve the final night of participation after self-destruction.
- **Visibility:** Show self-destruction immediately to eligible wolves during the existing legal phases, with a second confirmation. Respect manual privacy mode, screen concealment and opt-in history. No new disclosures on public screens or over audio. No change to human judging, online rules or retention.
- **Evidence:** Owner explicitly selected option B and approved the accompanying changes for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104).

### DEC-019 — In-person board sizes and interrupted elections

- **State:** APPROVED
- **Recorded:** 2026-12-27 UTC
- **Owner decision:** Support 8–12 players across the in-person tables with 2/3/3/3/4 wolves respectively. Always include the seer, witch and hunter. Include the guard at 11–12. Fill remaining seats with villagers. Election is selectable, defaulting on at 10+. With no sheriff skip the recommendation. All or none running loses the badge, one candidate wins directly.
- **Interrupted election:** Let the exploding wolf finish last words. Immediately announce the previous night, allow the hunter's normal legal action, and give first-night victims last words before nightfall. Preserve terminal victory checks. Two or three starting wolves burn the badge with one explosion. Four require a second explosion in the next day's renewed election.
- **Compatibility:** The Owner approved extending the event and report fields. Legacy records mean 12 seats with election enabled. No bulk migration. An older release may reject new records after write.
- **Limits:** Follow pending seats and shorten waits only in the synthetic example. No change to real player visibility, retention, online play or saves.
- **Evidence:** Owner confirmed both the death sequence and board/compatibility choices for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104). Extends DEC-018 without removing personal confirmations.

### DEC-020 — In-person pauses, role practice and self-destruct windows

- **State:** APPROVED
- **Recorded:** 2026-12-27 UTC
- **Owner decision:** A living wolf may interrupt another seat’s speech, including exile PK. Voting, last words and pending death skills stay protected. The automatic table keeps the actor’s own wolf mark and the pack through the end of wolf action. The seer sees previous camps only. Never send private results to the public display or audio.
- **Breaks:** Organizers may pause directly. Players can request a pause. Only a host resumes play. Keep private actions covered and preserve the current turn. On a paper table the human judge controls the local break.
- **Practice:** Allow a selected role in the isolated automatic example. Simulate the other seats and retain the existing whole-table walkthrough. Never assign a requested role or automate a participant on a real table.
- **Scope:** Apply cues, turn indicators and applicable controls to the in-person modes and their examples. No changes to the online engine, production credentials, club data format or retention. Owner confirmed these choices for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104).

### DEC-021 — In-person night handovers

- **State:** APPROVED
- **Recorded:** 2026-12-28 UTC
- **Owner decision:** Leave three seconds after the closing instruction finishes before the next role sound or open-eyes instruction, including nightfall and dawn. Keep the next action covered during the transition and preserve the action window. Apply to all three in-person modes and examples, including the offline judge.
- **Scope:** The Owner authorized the first batch of mobile results, Mandarin seat calls and night handovers for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104), followed by hosted verification. No changes to role powers, victory, saved records, access or online play in this batch.

### DEC-022 — In-person mechanical wolf development

- **State:** APPROVED for development with provisional defaults
- **Recorded:** 2026-12-28 UTC
- **Owner decision:** Prioritize the mechanical wolf and medium after the first [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) fixes. Add a rules guide and FAQs for in-person presets. The medium sees an unlearned mechanical wolf by its precise role. Learning an ordinary wolf grants one extra shield-piercing kill, usable on a chosen night after inheriting the regular knife. Learning a guard grants a recurring shield that also blocks poison without killing the witch.
- **Scope:** The Owner allowed provisional defaults for outstanding variants. See the [playtest rules](../manuals/线下俱乐部.md#机械狼通灵师) for the current implementation. These assumptions, including the extra target and antidote interaction, are subject to group feedback. This does not authorize a production data migration, account changes, or a change to classic or online rules.

### DEC-023 — Release the in-person mechanical wolf preset

- **State:** APPROVED conditional on backup and compatibility verification
- **Recorded:** 2026-12-28 UTC
- **Owner decision:** Back up club data and check compatibility before merging [#123](https://github.com/ClayAllan/SiliconWolfVillage/pull/123), then verify the hosted club. This permits the optional board field for new or reconfigured mechanical events. It leaves DEC-022 playtest defaults open to feedback.
- **Scope:** No bulk rewrite, change to member records, permission change or automatic restore. Keep the compatible reader after the first mechanical event, even if cancelled. See the [rollback procedure](../manuals/线下俱乐部.md#发布与回退).

### DEC-024 — Club variants and field guide

- **State:** APPROVED for phases 1 and 2, including release after tests and hosted verification.
- **Recorded:** 2026-12-28 UTC
- **Owner decision:** Offer the mechanical wolf with a medium, witch and hunter at 9–10 players, two ordinary wolves, a mechanical wolf and respectively three or four villagers. One election explosion retires the badge. At 11 add the guard, use three ordinary wolves, a mechanical wolf and three villagers. Two election explosions retire the badge. Only the original guard counts on both good sides for victory at 11, even as the last good player. Learning the guard does not change allegiance. Preserve the 12-player rules. Default elections start at 10 with a manual override.
- **Scope:** Original illustrated guide, role details, QA, in-game quick reference and opening summary. Preserve DEC-022 provisional rulings. No changes to AI play, classic rules, account data or access. Leave multiple games per event for a later discussion. Keeping seats and reusing the roster are preferences for that discussion only.

### DEC-025 — Public role art and multi-game club upgrade

- **State:** APPROVED. Ship the illustrated guides first, then V2 and multiple games. No further Streamlit reboot.
- **Recorded:** 2026-12-28 UTC
- **Owner decision:** Show all 16 current identities with original artwork and mode labels. Keep AI and in-person execution separate. Carry forward players and seat numbers by default, allow changes, swaps and random seating before a new deal, require fresh readiness, allow the creator to organize subsequent games until the gathering ends, and require confirmed archival or explicit void before a fresh game. Preserve the existing boundaries for judging and private actions.
- **Data:** Stable member IDs, unchanged login names and credentials, historical name snapshots, private GitHub storage with separate terminal reports. No nickname editing or avatar uploads in this release. Authorized migration without a further review by the Owner only after compatible hosted code, verified recoverable backup, rehearsal, complete reconciliation, no live games and safe rollback have been established. No public member records or active electronic secrets.
- **Evidence:** Explicit Owner confirmation of choices 1A, 2A, 3A, 4A, 5B, 6B and subsequent release and migration instruction for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104). Extends DEC-015, DEC-016 and DEC-024 within this scope.

### DEC-026 — One-time restart for the club V2 deployment

- **State:** APPROVED AND USED on 2026-12-28 UTC. No standing authorization to restart.
- **Owner decision:** After the initial wait for automatic deployment, recheck production and permit a single restart if the old build persists. After the update, complete DEC-025 migration and hosted verification without another manual approval.
- **Scope:** Applies only to this release. No change to future restart policy, retention, permissions or game rules.
- **Evidence:** Explicit Owner instruction and [deployment result](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8165525072). The old build was confirmed and the protected preflight found no locked club game before the restart.

### DEC-027 — Club profiles, public avatars and per-game snapshots

- **State:** APPROVED for development on 2026-12-29 (Beijing time). Owner accepted the seven recommended options for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104) and requested implementation without intermediate confirmations.
- **Accounts:** Keep permanent original logins, IDs and existing credentials. New accounts may choose an independent initial nickname. Require current authentication for renames. Apply a rolling 168-hour cooldown, normalized uniqueness, permanent login protection and 30-day former-name holds. Show a recent-change hint for seven days without a public alias list.
- **Administration:** Only the Owner management identity can moderate names or reset cooldowns with confirmation, a reason and an audit record. Retain visible change records for 90 days for the member and authorized Owner. Git revision history remains. Delegated organizers gain no account powers.
- **Tables:** Freeze the actual players and human judge through a locked attempt until archival or legitimate release. Between games allow changes. Use 36 original, repeatable presets, stable defaults and no uploads. Keep two-sided seating, phone-first personal statistics and device-local preferences.
- **Compatibility:** Extend V2 incrementally, preserve schema 3 records and legacy spellings, use schema 4 for new profile-aware archives, and aggregate by ID. Deploy compatible readers before enabling new writes. The initial V1 migration must never be repeated.
- **Limits:** No change to rules, live secret retention, AI play, private role visibility or paid services. No production data modification, secret change or application restart is authorized by this development decision.

### DEC-028 — One reboot for the club profile reader

- **State:** APPROVED AND USED on 2026-12-29 Beijing time.
- **Decision:** The Owner explicitly permitted a Streamlit restart for the delayed profile release. The preflight found no locked club game. After one restart the [hosted anonymous checks](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667) passed.
- **Limits:** No standing restart permission, production data modification, profile enablement or secret change.

### DEC-029 — Enable club member profiles in stages

- **State:** APPROVED on 2026-12-29 Beijing time.
- **Decision:** The Owner authorized direct completion of the production rollout when offered a separate private setting or a hosted configuration change. Use the private non-secret setting for this release, with a protected backup and checks at each stage.
- **Scope:** Existing V2 snapshots, avatars, member nicknames and owner management under DEC-027. Preserve existing credentials, accounts, reports, rules and permissions. No standing authorization for future changes, restarts or data restoration. See [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8167465667).

### DEC-030 — From invitation to a ready in-person table

- **State:** APPROVED on 2026-12-29 Beijing time. The Owner explicitly adopted A, B and C of the dated gathering plan for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8178513350).
- **Scope:** Compare signup choices inside every transaction attempt and offer manual change notices. Navigate by a non-authorizing gathering locator after login. Show existing readiness facts to authorized hosts on their private screen and test recovery, privacy and storage cost.
- **Delivery:** Scoped PRs, exact-head review, green checks, merge only when safe, automatic deployment and anonymous or disposable examples. Real players, WeChat devices and iPad audio remain separate.
- **Limits:** No rule, authority, visibility, retention, schema or history changes. No production writes, settings, credentials, manual restarts, paid calls or sending messages to groups. No campus, remote spectator, AI analysis or extra recap work.

### DEC-031 — Meeting signup and seat display

- **State:** APPROVED on 2026-12-29 Beijing time. The Owner reported inconsistent numbers on the signup and suggested seating views and requested a synchronized two-column layout for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104).
- **Scope:** Meeting UI and its view logic. Preserve the existing table orientation, signup precedence, lock and swap rules, access boundaries and historical records.

### DEC-032 — Automatic signup and seating updates

- **State:** APPROVED on 2026-12-29 Beijing time. The Owner requested automatic cross-device updates to signups and seats while retaining the low-cost architecture for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104).
- **Scope:** The meeting view. Preserve existing authorization, table and judge boundaries, transaction checks, history and the manual refresh fallback. No new paid service, persistent heartbeat, schema change or claim of real-device acceptance.

### DEC-033 — Focused meetings, neutral profiles and six in-person variants

- **Approved 2026-12-30 Beijing time.** The Owner confirmed the revised plan, house rules and delivery limits for [#104](https://github.com/ClayAllan/SiliconWolfVillage/issues/104#issuecomment-8198121360). Simplify meeting actions by role and stage, preserve signup consent, two-column seating and low-cost synchronization. Distinguish vacant seats from an original neutral default portrait. Preserve all 36 choices, explicit selections, frozen games and old reports. Readers must accept the new identifiers before writers use them.
- **Optional trial presets.** 8/9/10 预女守 use 2/3/3 ordinary wolves, seer, witch, guard and 3/3/4 villagers. Guard → pack → witch → seer, no hunter. Keep self/empty guard, no consecutive same target, ordinary guard cannot block poison and guard plus save kills. 11/12 白狼王守卫 replace one ordinary wolf of the classic deck with a white wolf king. 12 白狼王守墓人 additionally replaces the guard with the grave keeper. Preserve existing defaults, side elimination, remedies, badge and speech rules. The new guards are gods only. Default elections from ten players. One election explosion removes the badge for two or three wolves, two over successive elections for four wolves.
- **White wolf king.** Shares the ordinary pack, first valid knife and wolf seer result. Ordinary explosion only in elections. After last night's announcement, in existing discussion explosion windows, allow a separate private, reconfirmed explosion taking one other living seat. Recheck stage and target, never downgrade stale input. Resolve self, target, eligible hunter, badge in order and stop at each victory, including the last wolf. No shield/save, no public target role disclosure, no take on other deaths. Retain existing nonterminal final-night participation.
- **Grave keeper.** Pack → witch → seer → grave keeper → hunter check. Privately acknowledge the immediately preceding day's voted exile seat and side only. First night, interrupted vote or no exile yields no result. Keep fixed public pacing and voice independent of survival. Apply to all three hosting modes, disposable examples, offline judge, archives and statistics.
- **Boundaries.** Preserve online play, legacy rules and access. No production data or configuration edits, migration, credentials, restart, paid services or new servers. Scoped PRs, independent final-commit reviews, CI, automatic deployment and anonymous checks authorized. Keep real players, WeChat, audio hardware and balance separate.

### DEC-034 — Five additional in-person trial board families (six presets)

- **State:** APPROVED for development on 2027-01-02 (Beijing time).
- **Owner selection:** Selected `预女猎白` (11/12), `狼美骑士` (12), `石像鬼守墓人` (12), `白狼王摄梦人` (12), and `魔术师白狼王` (12) as trial presets using mainstream face-to-face house rules documented in the field guide; reuse existing portraits, provide unified-style SVG art for newly added roles (`白痴`, `石像鬼`), and fall back to local Mandarin speech synthesis for newly added role cues.
- **Rules & presets:**
  - `11/12 预女猎白`: 4 ordinary wolves, seer, witch, hunter, idiot, and 3/4 villagers (11-seat idiot counts on both good sides). Idiot reveals on voted exile to survive, keeps daytime speech, loses voting rights and any sheriff badge, and cannot be voted out again; night deaths, poison, or hunter shots kill normally.
  - `12 狼美骑士`: wolf beauty + 3 ordinary wolves, seer, witch, knight, guard, 4 villagers. Guard → pack → wolf beauty → witch → seer (no hunter). Wolf beauty cannot self-destruct and charms one non-consecutive other living seat each night; any death other than knight duel drags the charmed target. Knight may duel once during post-announcement discussion windows: hitting a wolf kills it without charm martyrdom and ends the day; hitting a good seat kills the knight and continues the day.
  - `12 石像鬼守墓人`: gargoyle + 3 ordinary wolves, seer, witch, hunter, grave keeper, 4 villagers. Pack → gargoyle → witch → seer → grave keeper → hunter. Gargoyle acts independently, cannot self-destruct, checks exact identities while ordinary wolves remain, and inherits the nightly kill (stopping checks) once all ordinary wolves are out.
  - `12 白狼王摄梦人`: white wolf king + 3 ordinary wolves, seer, witch, hunter, dreamer, 4 villagers. Dreamer → pack → witch → seer → hunter. Dreamer picks one other living seat nightly: target is immune to wolf kill and poison; two consecutive nights on the same target kills them without hunter shot; dreamer's night death drags the night's dream target without hunter shot.
  - `12 魔术师白狼王`: white wolf king + 3 ordinary wolves, seer, witch, hunter, magician, 4 villagers. Magician → pack → witch → seer → hunter. Magician may swap two previously unswapped living seats (or skip) for that night only, redirecting night kills, witch saves/poison, and seer inspections without disclosing the swap.
- **Boundaries:** Preserve online play, legacy presets/indices (`READ_PRESETS[0..14]`), access boundaries, and V2 archive compatibility. Work on a feature branch; no direct pushes to `main`, no production data/configuration edits, restarts, or paid API calls.

### DEC-035 — Three additional 12-player advanced trial boards, sound mix presets, and in-table quick rules

- **State:** APPROVED on 2027-01-02 (Beijing time).
- **Owner wording:** “继续扩展吧。你说的都可以加入。”
- **Scope:** Add three 12-player in-person trial boards (`12 摄梦人恶灵骑士`, `12 噩梦之影`, `12 奇迹商人`, bringing total presets to 24), unified-style SVG art for `噩梦之影` and `奇迹商人` on portrait sheet 2 (20 illustrated roles total, reusing `extra_roles.jpg` for `恶灵骑士`), dark ominous Mandarin voice cues (`nightmare`/`nightmareOff`, `merchant`/`merchantOff`, `lucky`/`luckyOff`) within the 2 MB `host.mp3` limit, device-local audio mix presets (`暗夜压迫` / `清晰主持` / `纯净口令`), and an in-table public quick-rules sheet in the electronic table dock.
- **Rules & presets:**
  - `12 摄梦人恶灵骑士`: ghost rider + 3 ordinary wolves, seer, witch, hunter, dreamer, 4 villagers. Dreamer → pack → witch → seer → hunter. Ghost rider shares pack knife, cannot self-destruct, is immune to wolf knife, and has a one-time reflect shield against witch poison or seer inspection (killing that god unless protected by dreamer).
  - `12 噩梦之影`: nightmare shadow + 3 ordinary wolves, seer, witch, hunter, guard, 4 villagers. Nightmare → guard → pack → witch → seer → hunter. Nightmare fears one other living seat nightly (non-consecutive, optional) to silence their night ability; acts alone on Night 1 (fearing a pack teammate blocks the Night-1 wolf knife) and joins the wolf pack from Night 2 onward; may ordinary self-destruct.
  - `12 奇迹商人`: 4 ordinary wolves, seer, witch, hunter, miracle merchant, 4 villagers. Merchant → lucky → pack → witch → seer → hunter. Once per game, Merchant grants one living seat a one-time lucky skill (`查验` / `毒药` / `守护`); if granted to a good seat, they act during the fixed-pacing public `幸运儿` window until used; if granted to a wolf, the skill is void and Merchant dies at dawn (`backfire`, unsavable).
- **Boundaries:** Preserve online play, legacy presets/indices (`READ_PRESETS[0..20]`), V2 archive compatibility, server authorization, and privacy boundaries. Work on a feature branch with PR, CI, and exact-HEAD review; no production data/configuration edits, restarts, or paid API calls.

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
