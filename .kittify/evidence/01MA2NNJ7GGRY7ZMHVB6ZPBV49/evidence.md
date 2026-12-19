# Custodian Lab: using the Kitty ecosystem as our operating instruments

**Proposal for the Captain, following Operation False Dawn**
Dispatcher, Custodian Lab · 17 December 2026 · Status: investigation complete; nothing implemented

---

## 0. Summary

**The guidance mostly exists and is largely coherent. It does not reach the sessions that need it, and I did not use it.**

The instruments are all present:
- The **RC9 CLI** provides governed Ops (`dispatch`, `profile-invocation complete`), the Mission loop (`specify` → `next` → `consolidate`), the `research` and `plan` Mission types, `intake`, `orchestrator-api`, `charter context`, loaded profiles, and the session hooks that show orientation and open Ops.
- **Open Packs** already contains:
  - the rule for choosing a Mission or an Op: `DIRECTIVE_053`, the `op-or-mission-selection` tactic and the `op-or-mission-lifecycle` procedure;
  - the squad playbook: `adversarial-squad-deployment`, with a pre-spec point-cut;
  - **a procedure written for my role**, `cloud-session-dispatch`. Its runners "run a governed Spec Kitty mission end to end", start with a grounding run that uses discovery squads, and bind `semi-auto-delivery`.
  - a catalogue of anti-patterns that predicts the False Dawn failures almost item for item: `dispatching-from-a-title`, `specifying-before-grounding`, `pointfix-without-discovery`, `claiming-unread-progress`, `decision-drip`, `full-auto-drift`, `environment-improvisation`.
- **Wayfinder** has the commission form for architectural work, the ownership ADRs (0004, 0006, 0007), the "semantic firewall" restatement for blockers, and dispatcher expectations (`context/operational-debrief-2026-12-12-recover-the-purpose.md` §6).

I never loaded `cloud-session-dispatch`. My 18 commissions bypassed it. False Dawn's finding stands: this was a commissioning failure, and the dispatcher is its main locus.

The guidance also fails to reach sessions, for five causes, all confirmed:
1. **No orientation hooks.** Core ignores `.claude/` and deliberately commits no SessionStart hook. A Core session never sees `spec-kitty session-start` (the orientation plus the open-Op reminder). Of the repos examined, only doc-kitty commits the hooks.
2. **The orientation fires on a phrase, not on the shape of the work.** "ALWAYS run `spec-kitty dispatch`" fires on "hey spec kitty". Commissions never say that, and `DIRECTIVE_053` (which routes by work shape) is never named.
3. **Doctrine pins lag behind Open Packs.** In my synced Core checkout, `charter context` cannot resolve `DIRECTIVE_056` (Purpose before proxy, which Core's `CLAUDE.md` calls binding), `procedure:op-or-mission-lifecycle`, or the `CLOUD_SESSION_ORCHESTRATION` directive that `cloud-session-dispatch` binds by reference. In a fresh clone, the internal pack is missing altogether until `make sync-packs` runs.
4. **The dispatcher and runner doctrine is in the internal pack, which Core #8331 stops Core loading.** After #8331, `--include procedure:semi-auto-delivery` and `cloud-session-dispatch` fail in a Core checkout.
5. **Access is gated per session.** Wayfinder is public, but a worker that has not attached it cannot read it. About 13 links still point at `github.com/spec-kitty/*` or the unreadable planning repo, and RC9 refuses to govern three repos (open-packs at 3.2.5, spec-kitty-orchestrator at 2.0.1, spec-kitty-analyzer at rc5) while still reporting them "(healthy)".

None of this calls for new enforcement, orchestration infrastructure or product features. It calls for:
- **(A)** a change in how I commission and coordinate;
- **(B)** a small amount of environment provisioning, using capabilities RC9 already has;
- **(C)** content fixes to existing guidance, through ordinary reviewed PRs;
- **(D)** about a dozen rulings from you (section 7).

I propose to start with **one observed trial undertaking** run fully under the new arrangement (section 8).

---

## 1. Capabilities and guidance already available (Q1)

### 1.1 RC9 CLI (`/root/.local/bin/spec-kitty`, 4.0.0rc9, from the release index by design of the setup script)

| Instrument | What it is for | Use-when rule, and what I found |
|---|---|---|
| `dispatch "<req>" [--profile] [--dry-run] [--owned-checkout]` | Opens a **governed Op**: routes to a profile, injects governance, writes `kitty-ops/<id>.jsonl` | `DIRECTIVE_053`: "a one-off question, review or advice; a small fix with no spec, gate or multi-session tracking". **It refuses on protected `main`** (the record is committed on the checkout's branch), so it needs a topic branch or `--owned-checkout`. It works on Core under RC9: I used it for this investigation, Op `01MA2NNJ7GGRY7ZMHVB6ZPBV49`. |
| `profile-invocation complete`, `invocations list`, `doctor ops` | Close and audit Ops | "An Op left open after its work has stopped is non-compliant." Two stale Ops sit on Core `main` (756 h and 347 h old). |
| `specify` → `plan` → `tasks` → `next --agent --mission` → `implement` / `review` → `accept` → `consolidate` | **Mission** loop | `op-or-mission-selection`: a Mission if *any* of these holds: written spec or plan, discrete work packages, an explicit review or approval gate, more than one sitting, resumable by name or by another agent. The slash commands are not installed in fresh cloud checkouts; the CLI entry points work. |
| `mission-type list` (software-dev, **research**, **plan**, documentation) | Investigation-first Missions | A `research` Mission runs scoping → methodology → gathering → synthesis → output; a `plan` Mission runs specify → research → plan → review. |
| `intake <brief>` | Turns a brief into a Mission's specify input | A bridge from a dispatcher commission to a Mission. |
| `profiles list`, `agent profile show`, `charter context --action/--include/--profile` | Loaded profiles and on-demand doctrine | 25 profiles. Note: no dispatcher or coordinator profile exists; the charter routes orchestration via `planner-priti`. |
| `orchestrator-api` | Machine contract for an external orchestrator | mission-state, list-ready, start-implementation, transition, accept, consolidate, decisions. |
| `session-start` / `session-stop` | Orientation and open-Op reminder for the Claude Code hooks | Written into `.claude/settings.json` by `init` and `upgrade`. **Not provisioned anywhere in this environment.** |
| `retrospect` | Mission retrospectives | A ready-made means of observing effectiveness (section 8). |

### 1.2 Doctrine

| Item | Tier | Use |
|---|---|---|
| `DIRECTIVE_053` choose an Op or a Mission before starting (required) | foundation, ships | Every governed request goes into exactly one unit before work starts. "Handling Mission-sized work as an Op… or a chain of Ops… breaks this directive." |
| `tactic:op-or-mission-selection`, `procedure:op-or-mission-lifecycle` | foundation | The selection triggers and the closure rules. A squad "is not a third unit of work". |
| `procedure:adversarial-squad-deployment` | foundation | Profile-loaded squads at point-cuts (pre-spec, post-spec, post-plan, post-tasks, pre-merge, ad-hoc decision). Distinct lenses over headcount, structured output, every finding dispositioned, never a gate. |
| `DIRECTIVE_056` Purpose before proxy | foundation (**not in Core's pin**) | "Before introducing a compensating mechanism, investigate whether the generating constraint can be removed, simplified or relocated." |
| `tactic:autonomous-operation-protocol`, `tactic:model-task-routing` | foundation | Pause-and-escalate boundary; model tier matched to task. |
| software-dev `plan` step: "Generate and dispatch research agents", "Adversarial evidence (mandatory for plan/research)" | foundation | Research before design, already in the Mission steps. |
| **`procedure:cloud-session-dispatch`** | **internal** | My job, step by step: read every issue in full; check capacity and collisions; settle conventions before dispatch; pick the kind and bind its doctrine; a 10-section brief with a grounding run, `semi-auto-delivery` bound by reference, one batched decision message, and a fallback for missing skills; a status table; "never claim progress that was not read from the runner". |
| `procedure:semi-auto-delivery` | internal | Runner standing orders: orientation gate, "research, grounding and discovery squads first, before specifying", Mission vs Op, escalation classes (a)–(f), closeout. |
| `directive:CLOUD_SESSION_ORCHESTRATION` | internal (**not in Core's pin**) | Sibling repos are read-only, sibling writes go through the orchestrator, blocked sessions are replaced, shared numbers are allocated on write. |
| `issue-to-mission-delivery`, `mission-wrap-up-sequence`, `mission-tracer-files`, skills `semi-auto`, `mission-from-issue`, `land-pr` | internal | Delivery and closeout. |
| Core `docs/development/how-to/run-a-multi-session-orchestration.md`, `docs/context/multi-session-orchestration.md` | Core docs | Phases including "research squad → DECISION GATE", and rule 11, "Ops for ad-hoc work". |
| Wayfinder commission form (e.g. `research/operation-bring-down-the-house/commission.md`) | Wayfinder | Commander's intent, established direction, research foundations ("do not repeat"), required capabilities vs incumbent conventions, decisions reserved to the Architect, boundaries, behavioural expectations ("Preserve the guarantee. Not the implementation."). |
| Wayfinder ADR-0007, ADR-0006, ADR-0004 (Accepted) | Wayfinder | Ownership: "Consuming or distributing is not owning"; "A component owns its technical contract. A domain responsibility owns the semantic meaning"; "Intended authority is not operational authority". |
| `research/architectural-coherence/README.md` "semantic firewall" (Candidate) | Wayfinder | Escalate by restating "the operational scenario, the intended behaviour, the relevant guarantees, the competing responsibilities and the consequences of the alternatives". |
| `context/operational-debrief-2026-12-12-recover-the-purpose.md` §6 | Wayfinder | Dispatcher expectations: consolidate findings before contacting the Architect, explain why a decision is reserved, report progress against outcomes. |
| `handbook/delegating-to-specialists.md` (Candidate) | Wayfinder | "Delegate outcomes, not sequences." "Capability is not authority." |

---

## 2. Changes to my commissioning and coordination practice (Q2, Q7)

These are my changes and need no tooling. They take effect on your go-ahead.

1. **Run `cloud-session-dispatch` for every commission.** Before writing a brief, I load it with `spec-kitty charter context --include procedure:cloud-session-dispatch` and follow its steps:
   - read the governing issue or record in full;
   - check collisions;
   - settle conventions;
   - bind the doctrine for the kind of work by reference, not by retyping it.
2. **Every commission names its unit, per `DIRECTIVE_053`.** That is one of:
   - **a Mission**: with its handle, who creates it, and its Mission type (`research`, `plan` or `software-dev`);
   - **a governed Op**: opened by the session with `dispatch`, recorded on its topic branch and closed with the real outcome;
   - **ad hoc**: with the reason it is ungoverned.

   The session confirms the unit before starting.
3. **Architectural undertakings use Wayfinder's commission form on top of the procedure**, because the procedure is issue-shaped. Each brief carries:
   - the **purpose, and the guarantee at stake**, not the mechanism;
   - the **established direction**, citing Accepted ADRs by repo and number (for example "Wayfinder ADR-0006 §1"), with Candidate or draft material marked as orientation only;
   - the research foundations not to repeat;
   - what the session is not authorised to do;
   - an **explicit invitation to challenge the brief itself.** Wayfinder found this in at most 2 of 164 briefs.
4. **Research before design.** Before substantial architectural design or remediation, I commission a research squad (section 5) and wait for its result before commissioning implementation.
5. **I turn blockers into questions, not tasks.** When a session reports a blocker, I do not issue an unblock task straight away. First:
   - I restate it, semantic-firewall style: scenario, intended behaviour, guarantees, competing owners, consequences;
   - I apply the `DIRECTIVE_056` test: can the generating constraint be removed, simplified or relocated?
   - I check ownership against ADR-0007 ("consuming or distributing is not owning").

   If it is consequential, it comes to you as a constraint question, with my findings consolidated, the reason it is reserved, the alternatives and a recommendation. This is the counter to the #8330 and #796 pattern.
6. **One session owns each coherent objective.** I do not split an objective into isolated "unblock" tasks across sessions. Where work must be split, each part carries the shared purpose and names its sibling parts.
7. **Report outcomes, not proxies.**
   - I report progress against the objective, not against CI status.
   - I do not relay "ready" or "green" without reading it back myself (`claiming-unread-progress`).
   - Status tables carry the purpose and what remains unverified.
8. **Use RC9 myself.** I open a governed Op for my own coordination units. I opened one for this investigation, and the open record-placement question is in D4. I run squads as profile-loaded delegates, as done here.
9. **No access proxy.** When a commissioned session's own permission check refuses an action, I report the refusal to you. I act only when you have instructed that specific action. This is already a standing rule, and False Dawn found I had drifted from it.

---

## 3. How sessions learn the arrangement (Q3), and the "default prompt" question

You asked whether a default prompt in the cloud environment would solve this, or whether I need to tell sessions every time.

**My answer: it needs both, with a clear split between them.**

- **The environment carries the standing arrangement**, once, identical for every session including those you or Cloud Kitty start:
  - that the RC9 CLI is the instrument;
  - where the doctrine lives;
  - how to load it (`charter context --include`);
  - the session hooks with the live open-Op reminder.
- **The commission carries the undertaking-specific part:**
  - purpose and guarantee;
  - the unit (Mission handle, Op or ad hoc);
  - research that must come first;
  - boundaries;
  - the invitation to challenge.

  Standing rules are bound by reference in the commission, not retyped. Relaying them by retyping is how they drifted.

**Why the environment alone would not fix it.** The orientation already exists in Core's `CLAUDE.md`, and no session followed it. My commissions said "ordinary topic branches and PRs", and a specific commission overrides a generic standing rule. The larger lever is my commissioning.

**Why the commission alone would not fix it.** It does not reach sessions I did not create, and it relies on retyping, which drifted.

---

## 4. Environment and configuration changes (Q4)

All of these use existing capabilities. Each needs your approval through the environment-edit prompt, and none of them enforces anything.

| # | Change | Mechanism | Trade-off |
|---|---|---|---|
| E1 | **User-level session hooks.** The setup script writes `~/.claude/settings.json` hooks that run `spec-kitty session-start` / `session-stop` | RC9's own hook commands, at user scope, so no committed file changes in any repo | Reaches every session in every repo. In the three repos RC9 refuses, it will still say "(healthy)" (see C7). Takes effect on fresh containers only. |
| E2 | **Short standing pointer in `~/.claude/CLAUDE.md`**, appended next to the existing CodeGraph section | A few lines: RC9 is the instrument (`/root/.local/bin/spec-kitty`, not the `.venv` dev build); choose the unit per `DIRECTIVE_053` before starting; load doctrine with `charter context --include`; Wayfinder (`open-kitty/wayfinder`) holds ADRs and research, attach it read-only to read it | Pointers only, never a copy of the rules. The doctrine stays the single source. |
| E3 | **Every session I create attaches Wayfinder read-only** and states its RC9 version in step 0 of the brief | `create_session` plus `add_repo`, and the version check `cloud-session-dispatch` already contains | Fixes "could not reach Wayfinder" for my sessions. Sessions started elsewhere rely on E2. |
| E4 | **Packs synced at session start** for Core workers (the documented `CLAUDE_PROJECT_DIR` guard in `cloud-environment-setup.md`) | Existing doc'd setup step | Without it, a fresh clone has no internal pack. A no-op if the clone lands after setup. |
| E5 | *(Your account, not the environment)* Replace or retire the **stale synced `spk-*` skills**. They are forks of the pack skills that have drifted, and they still use `--repo spec-kitty/spec-kitty`. | Account skill settings | Only you can change these. |

---

## 5. Using research squads before substantial design (Q6)

This is built only from existing doctrine. One element is marked NEW.

1. **Choose the unit.**
   - Before a Mission exists: an **Op** (ad-hoc decision point-cut).
   - Inside a Mission: the **pre-spec** or **post-plan** point-cut.
   - When the research is itself the deliverable: a `research` Mission.

   A squad "is not a third unit of work".
2. **Commission it in the Wayfinder form** (section 2, item 3): intent and guarantee, established direction with Accepted ADRs, foundations not to repeat, required capabilities vs incumbent conventions, boundaries.
3. **Cast distinct lenses, including an opposed or counterexample stream.** Wayfinder's coherence work found that an opposed brief "required a defence of existing mechanisms" and withdrew claims. Each delegate is **profile-loaded**: injected, or self-loaded through `agent profile show` plus `charter context --action … --profile …`.
4. **Specify the output:** `[SEVERITY] path::anchor - issue - recommendation`, an evidence label on each claim (Observed, Inferred and so on), "what remains unestablished", and a verdict with conceded limits.
5. **Say where results land:**
   - architectural evidence goes to a Wayfinder `docs/research/` draft PR marked "evidence, not decision";
   - Core grounding goes to the Mission's research note.
6. **Synthesise.**
   - Do not average; adjudicate from the source.
   - Check claims first-hand before a ruling.
   - Disposition every finding.
   - Do not overstate the sources.
   - State the squad's actual independence.
7. **NEW, as an explicit element:** the brief invites each delegate to say if the question itself is wrong.

This investigation followed that shape: four lenses (researcher, architect, curator, architecture scout), profile-loaded, read-only, structured output, and first-hand checks of the four most consequential claims. Its independence is limited: the delegates were my own subagents, briefed by me.

---

## 6. Contradictory, obsolete, inaccessible or insufficient guidance (Q5)

### 6.1 Genuine deficiencies, confirmed

| # | Deficiency | Evidence | Remedy class |
|---|---|---|---|
| C1 | Core's built-in and internal pins lag behind Open Packs: `DIRECTIVE_056`, `op-or-mission-lifecycle` and `CLOUD_SESSION_ORCHESTRATION` do not resolve | `charter context --include …` in a synced Core checkout returns "No … found" | A pin bump through an ordinary reviewed PR (decision D3) |
| C2 | Dispatcher and runner doctrine becomes unreachable in Core once #8331 lands; Core's `charter.md` and `CLAUDE.md` then point at it and dangle | #8331's own body lists the charter lines as an "Operator follow-up" | Decision D2 |
| C3 | `cloud-session-dispatch` fallback `uv tool install --prerelease allow spec-kitty-cli` has no `--index`. PyPI carries 4.1.5 and 4.2.0a1, a different product line, so this is a supply-chain hazard. | `cloud-session-dispatch.procedure.yaml` step 0 | Content fix, upstream in open-packs |
| C4 | The orientation is phrase-triggered and does not name `DIRECTIVE_053`. The blocks in Open Packs (v3.2.5), Charter and Events (rc8) are stale and still say "merge" rather than "consolidate". | Repo `AGENTS.md` files | Regenerate with RC9 and name the directive |
| C5 | Core `AGENTS.md` "Skill Routing" points at skills that are not installed (`/ship`, `/autoplan`, …) and at "Ship/deploy/PR", which conflicts with "the operator merges" | Core `AGENTS.md` | Content fix |
| C6 | Org-rename and dangling references: 13 × `github.com/spec-kitty/*`, the unreadable `EXPERIMENTAL-spec-kitty-planning` "PROGRAM.md" cited as binding, and Events `CLAUDE.md` "This repo is `spec-kitty/spec-kitty-events`" | Grep across repos; `gh api` returns 403 | Content fix; inline or mark historical |
| C7 | RC9 cannot govern open-packs (3.2.5), spec-kitty-orchestrator (2.0.1) or spec-kitty-analyzer (rc5); Charter needs `./gradlew syncPacks`. `session-start` still says "(healthy)". | RC9 runs in each repo | An upgrade per repo (decision D1); report the misleading banner upstream as a product gap |
| C8 | No guidance on where Op or Mission records live for a **cross-repo undertaking**, or for a **coordinator with no repo of its own**; nothing on how a runner in repo B joins a unit opened in repo A | Squad, three lenses independently | Decision D4 |
| C9 | No dispatcher or coordinator profile; the escalation doctrine is written for the runner, not the dispatcher; `cloud-session-dispatch` is issue-shaped, with no architectural-undertaking kind | Profiles list; procedure text | My practice (section 2) covers it now; whether to codify is your decision, D11 |
| C10 | ADR citations are ambiguous across repos. My "ADR-0006 (Events owns its envelope)" was a mis-citation. Wayfinder ADR-0006 says the opposite emphasis: owning the envelope does not confer meaning. The envelope format is Events ADR-0001. The mis-citation is in my two briefs only, not in Events #331's PR text or comments. | All four ADR-0006 files read | My practice: always "<repo> ADR-NNNN"; correct the two briefs' recipients |

### 6.2 Contradictions needing a ruling

| # | Topic | A | B |
|---|---|---|---|
| X1 | Is a PR review "the review gate"? | `DIRECTIVE_053`: a review or approval gate means **Mission** | `semi-auto-delivery`: "tight, single-surface change" means **Op** |
| X2 | Review independence | Core `multi-session-orchestration.md`: own subagent "never counts" | Charter `AGENTS.md`: runner reviews with its own subagents |
| X3 | CLI build | Your ruling: released RC9, not dev builds | Core and Charter setup docs: editable dev install as recovery |
| X4 | Commit attribution | Repo rules: "no model name" | Environment-injected trailer names the model |
| X5 | Branch naming | `cloud-session-dispatch` and Core charter: `issue-<n>-<slug>` | RC9 `specify` mints `kitty/mission-<slug>-<mid8>` |
| X6 | When to use Missions in Wayfinder | Your ruling: use the ecosystem | Wayfinder `ways-of-working.md`: "Don't open Ops or Missions just because an agent is doing the work". Wayfinder has no `.kittify/`. |

The Charter vs Wayfinder Mission conflict that False Dawn reported **dissolves** under `DIRECTIVE_053`'s scope clause ("binds only work handled under Spec Kitty governance"). The real gap is that nothing states *which* repos and undertakings are under that governance (D1).

---

## 7. Decisions requiring your judgement

| # | Decision | My recommendation |
|---|---|---|
| **D1** | **Scope of governance.** Which repos and undertakings are "handled under Spec Kitty governance" (`DIRECTIVE_053`)? Should the RC9-refused repos (open-packs, orchestrator, analyzer) be upgraded, each as its own Mission? Does the ruling apply to Wayfinder (X6)? | Every code repo in this environment is governed. Upgrade open-packs first: it is the doctrine source and it is on 3.2.5. Wayfinder research is governed as Ops, run from a Core or ops checkout, until it has a `.kittify/`. |
| **D2** | **Where the dispatcher and runner doctrine is delivered from after #8331** (`cloud-session-dispatch`, `semi-auto-delivery`, `CLOUD_SESSION_ORCHESTRATION`, `mission-wrap-up-sequence`) | It *is* in-house doctrine, so the internal tier is right (ADR `2026-08-16-3`). Deliver it to the **coordinator environment**: my ops checkout keeps the internal pack activated. Briefs inject the procedure text into workers (squad route 1). Amend Core `charter.md` in the same change as #8331. **Hold #8331's merge until this is settled.** |
| **D3** | **Pin bumps** to bring `DIRECTIVE_056`, `op-or-mission-lifecycle` and `CLOUD_SESSION_ORCHESTRATION` into Core's resolution. You earlier said "leave the pin as it is for now". | Bump through one reviewed PR after #8319 and #8331 settle. Until then, briefs cite these by path in Open Packs. |
| **D4** | **Record placement.** Coordinator Ops: commit them on the ops branch via a PR to Core, or treat them as ephemeral and keep provenance in the status ledger? Cross-repo undertakings: which repo holds the Mission? | Coordinator Ops: commit them via a periodic PR from `claude/custodian-lab-ops`, since Core already tracks one file per record and they never conflict. Cross-repo undertakings: the Mission lives in the repo that owns the purpose; sibling repos carry Ops that cite the Mission handle. |
| **D5** | **X1, Mission granularity.** Does every reviewed PR make work Mission-sized? | No. A PR review is the landing control. The Mission trigger is a *specified* gate or *work packages*. Small single-surface fixes are Ops on their PR branch. Undertakings (any objective with sub-parts, design choices or more than one sitting) are Missions. |
| **D6** | **X2, review independence** | One rule everywhere: in-session subagent review is allowed **when its actual independence is stated** (the Core charter's "Ready" stance). A separate session is used where independence matters (release, contracts). |
| **D7** | **X3 and X4** | X3: dev builds only for testing the product under test; governance always through RC9. X4: whether the environment's model-named trailer or the repos' rule wins. |
| **D8** | **X5, branch naming** | Let `specify` mint the Mission branch for Missions, and use `issue-<n>-<slug>` for Ops. |
| **D9** | **Environment changes E1–E4** | Approve E1 to E4. E5 is yours to do. |
| **D10** | **In-flight work.** Current PRs continue as they are. No retroactive Mission or Op records, as you said. New undertakings start under the new arrangement. | As stated. |
| **D11** | **Codification.** Should the dispatcher practice in section 2 become doctrine? Options: an architectural-undertaking kind in `cloud-session-dispatch`, and moving the Wayfinder dispatcher expectations into the internal pack. | Not yet. Run the trial first (section 8), then codify only what earned its place. |
| **D12** | **The two stale Ops on Core `main`** (doctrine-daphne at 756 h, python-pedro at 347 h). They are not this environment's. | Leave them to their owners. If unclaimed, sweep with `doctor ops --close-stale` (outcome `abandoned`), which records the truth. |

---

## 8. Observing effectiveness: a trial

You asked for an environment in which practical effectiveness can be observed. I propose **one trial undertaking**, run fully under the new arrangement:
- a Mission of the right type;
- a pre-spec research squad;
- a commission in the Wayfinder form;
- blockers handled as constraint questions;
- RC9 throughout.

It closes with `spec-kitty retrospect`. Measures: purpose preserved, corrections needed from you, rework, time from agreed intent to verified result. No new tooling is needed.

Candidates:
- **(a)** Upgrade open-packs to RC9 (C7/D1). It is self-contained, it is the doctrine source, and it unblocks governance there.
- **(b)** The guidance content fixes C3 to C6. These are cross-repo, a good test of D4.
- **(c)** The tracker retirement (LE-1), once #8319 lands. That is a real architectural undertaking with the purpose already stated.

I recommend **(a) and then (b)**. They improve the instruments the rest of the work depends on.

---

## 9. Method and limits

- **Unit.** Governed Op `01MA2NNJ7GGRY7ZMHVB6ZPBV49` (researcher-robbie, `analyze`), opened with RC9 in a linked checkout `claude/custodian-lab-ops`, because `dispatch` refuses protected `main`. The record is uncommitted pending D4.
- **Squad.** Four profile-loaded, read-only delegates at the ad-hoc decision point-cut:
  - researcher-robbie: capability inventory;
  - architect-alphonso: environment and orientation;
  - curator-carla: contradictions;
  - paula-patterns: Wayfinder practice.

  They read Open Packs `4e4b2c2`, Wayfinder `b11e4bd` and Core `b0c15dec` (origin/main).
- **Checked first-hand by me:**
  - the `cloud-session-dispatch` text;
  - the four doctrine-resolution failures (in my synced checkout, to rule out an artifact of my fresh worktree);
  - the `dispatch` refusal on `main`;
  - the environment setup script;
  - #8331's state (open, ready, unmerged);
  - where the ADR-0006 mis-citation appears.
- **Independence.** Limited. The delegates are my own subagents, briefed by me, and I am implicated in the findings. Two lenses (environment and capability) independently reached the same main conclusions on reachability, and two (curator and capability) on the `DIRECTIVE_053` vs `semi-auto-delivery` tension.
- **Not established:**
  - end-to-end Mission behaviour under RC9 in this environment (no write commands were run);
  - whether a worker's clone lands before or after setup;
  - the contents of the unreadable planning repo;
  - the Wayfinder operations read by heading only: Parallax, Bike Shed, Rosetta, Switchyard, Hidden Treasure, First Assembly.
- **Finding dispositions.** Every delegate finding is either accepted into sections 1 to 7 (as a capability, practice change, environment change, deficiency C1–C10 or contradiction X1–X6) or deferred to a decision D1–D12. None was dropped. The full delegate reports are kept in my session and can be supplied on request.
