# Operation Afterimage: incumbent governance and Charter-provisioning residue in Core

Research Op `01MAH1K2B5VRBSBWS149BVTWBC` (profile `researcher-robbie`). Baseline: open-kitty/spec-kitty `main` at
`f40386603b26ee389f828eeb54391cec5fbcff89` (the last commit of #8478, merged 23 Dec 08:14 UTC). The product under test
reports `4.0.0rc10`. No code was changed and no PRs, issues or comments were opened.

## Summary

**The suspected large liability is gone.** No Core path authors, composes, fetches, installs or registers governance
material, and none ships a catalogue of Mission Types, profiles or doctrine:

- the built wheel ships CLI code, Core's own skills and `_pins/`, nothing else of this kind;
- a fresh `init` seeds no Mission Type;
- `agent mission create` with nothing supplied refuses `MISSION_DEFINITION_NOT_FOUND` and writes nothing (#8458 holds);
- the rc9 → rc10 upgrade removes rc9's 52 profile copies and the retired charter skills, and prints the FR-008 notice;
- the provider seam keeps absent / responds / unavailable distinct, and only `charter-service.json` decides "governed";
- the invocation router, profile catalogue, `charter_packs` and overrides tier (except `workflows/`) no longer exist.

**What remains is small, concrete and mostly dormant.** It falls into five groups.

1. **Core still selects a Mission Type on the operator's behalf.** `mission or "software-dev"` at create, plus a set of
   type-id literals beyond #8447's list. One of them (`decisions/emit.py:66`) records wrong data on every Decision
   Moment event.
2. **Governed projects can still reach local definition surfaces.** `orchestrator-api design-context` resolves the
   definition locally before creation. The `mission-type list/show/add/record` commands never consult the provider; in
   a governed project whose provider was unreachable, `record` wrote a local definition into an in-flight Mission
   (exit 0). D-1a says a governed project "must not silently fall back to local definitions".
3. **Init, doctor and verify-setup still depend on rc9's catalogue layout** (`~/.kittify/missions`,
   `.kittify/missions/`). With an rc9 home present, `init` silently skips `.kittify/AGENTS.md`.
4. **Core ships text that names incumbent governance as live, or exports this repository's own governance into user
   projects:**
   - the `.kittify/AGENTS.md` template ("commit `.kittify/charter/charter.md` – Project charter");
   - an "Authority references: `docs/context/`, `docs/adr/`" line in every work-package prompt;
   - Spec Kitty's own release gates in the `spec-kitty-mission-review` skill;
   - this repository's `.kittify/memory/` copied into user projects by local-mode `init`.
5. **Dead mechanisms with no reader.** A command-template overlay, a duplicate templates tree, the
   `SPEC_KITTY_PACKS_ROOT` fingerprint and org-pack variables, unraisable retrospective-policy paths, the
   `decision open --flow charter` value, the `runs_first` hook, three unused dependencies, and Contextive glossaries in
   the wheel.

**Ambiguous cases for the Architect or Operator** (§3): the step-named command vocabulary and Core-authored interview
questions, which Open Packs depends on; review independence based on unverified stated profiles; the recorded copy's
digest, which is never checked; asymmetric admissibility of Charter-served fields; and #8470.

**Proposed retirement** (§5): five small, ordered slices, each with a behavioural check. None needs a compatibility
layer, and none touches Shattered Glass's #8399 territory, which is handed over separately (§6).

## Method and evidence standard

A profile-loaded squad, each lens with its own profile (rc9 instrument):

- A — definitions, researcher-robbie;
- B — bundled assets and native delivery, architect-alphonso;
- C — governance authority and seam, debugger-debbie;
- D — init, upgrade and wheel, researcher-robbie;
- E — dormant code, tests and text, reviewer-renata;
- F — **opposed**, arguing for retention, architect-alphonso.

Every finding carries file:line at the baseline plus a traced path or a reproduced run. Lens D built the wheel at the
baseline, installed it in a clean venv with an isolated HOME, and ran a fresh `init` and an rc9 → rc10 upgrade. Lenses
A, B, C and E ran `.venv/bin/spec-kitty` (rc10) in throwaway projects with isolated HOME.

The coordinator re-verified the key items first-hand at the baseline; they are marked ✔ below:

- A-03 and A-17;
- A-09, as a code read only;
- B-06, B-10, B-11 and B-14;
- C-08, C-09 (in code) and C-11;
- D-08 and E-01;
- E-13 and the AGENTS.md template;
- the #8447 correction (§7).

Full tables and run logs are in `/tmp/claude-0/s/477884268762/scratchpad/squad/{A,B,C,D,E,F}-*.md`.

Lab input was reused rather than redone: Saving Grace's record; Ancestral Debt, Clockwork follow-up and Crossroads;
#8447, #8462, #8463, #8464, #8446, #8481 and #8470. The Lab's facts of the week were confirmed: Core reads no `pack.yaml`,
and `packs/README.md` is accurate.

## 1. Superseded responsibilities and their locations

ID = lens finding (A–E). ✔ = verified first-hand by the coordinator.

### 1a. Core-side Mission Type selection (resp. 3, which is Charter's under D-1)

| ID | What | Where |
|---|---|---|
| A-03 ✔ | Create without `--mission-type` silently selects `software-dev` (R2: a software-dev Mission was created with no type named; R1: the refusal names a type the operator never chose) | `core/mission_creation.py:703`, `core/mission_creation_meta.py:165` |
| B-14 ✔ | Type-id table `MISSION_CHOICES` and `DEFAULT_MISSION_KEY="software-dev"` | `core/config.py:38-43`, read at `cli/commands/research.py:297` |
| A-17 ✔ | Every Decision Moment event stamped `mission_type="software-dev"` whatever the Mission's type: **wrong recorded data** | `decisions/emit.py:66` (payload at :234-241) |
| A-17/B-15 ✔ | `_DEFAULT_MISSION_TYPE="software-dev"` labels (not hashed) | `dossier/rebaseline.py:71`, `cli/commands/reconcile.py:77`, `core/mission_creation_decisions.py:68` |

The transitional type-id keyings (documentation seed, research deliverables, and the like; A-18, B-16) are documented
in code and in `upgrade-to-4-0.md`. They are #8447 / Undertaking II, not new.

### 1b. Local definition surfaces reachable in a governed project (D-1a: governed obtains through Charter, no silent local fallback)

| ID | What | Where / evidence |
|---|---|---|
| A-09 ✔(code) | `orchestrator-api design-context --mission-type X` reads the definition from `.kittify/mission-types/` before creation and never asks the provider. An external orchestrator can therefore design against a definition other than the one create records. | `design/context.py:116-134` |
| C-09 ✔(code) | `mission-type record` / `--amend-requirement-kinds` in a governed project (`on_unavailable: refuse`, provider unreachable) recorded a definition from a local path into an in-flight Mission, exit 0 (run R10). Create, in the same situation, refuses. | `cli/commands/mission_type_record.py` (no provider reference); C R10 |
| A-08 + B-01 | In a governed project `mission-type list/show/add` offer only the local store. The `specify` shell stops the agent ("supply a Mission Type with `mission-type add`") although Charter has types in force; the local copy that gets added is then ignored by create. | `cli/commands/mission_type.py:185-210`, `assets/commands/specify.md:28-31`; F (reproduced) |

### 1c. Dependence on rc9's catalogue layout (`~/.kittify/missions`, `.kittify/missions/`)

| ID | What | Where / evidence |
|---|---|---|
| B-11/D-01/E-02 ✔ | `_has_global_runtime()`: with an rc9 home, rc10 `init` skips writing `.kittify/AGENTS.md`. Reproduced by D (J6 vs J1) and E. Its docstring still cites the "4-tier resolver". | `cli/commands/init.py:435-456, 460-468, 1469, 1789` |
| A-15/D-14 | `activate_mission`: a deprecated no-op passed into init and never used | `src/specify_cli/__init__.py:66-86, 241`; `init.py:1968` |
| A-13 | `FileManifest` / `verify-setup` file integrity reads `.kittify/missions/<type>/`; vacuous on 4.0 projects (`total_expected: 0`) | `manifest.py:22-58`, `verify_enhanced.py:89`, `diagnostics/project.py:110` |
| A-14/D-15 | `agent config` legacy branch copying `.kittify/missions/software-dev/command-templates/`; unreachable for every known agent key | `cli/commands/agent/config.py:323-346, 438` |
| B-12 | `agent status doctor` flags the `.kittify/AGENTS.md` that a fresh init just wrote as a stale shared asset (false positive; the help text is #8464) | `runtime/doctor.py:29-52` |

### 1d. Shipped text and content that provisions governance into user projects

| ID | What | Where |
|---|---|---|
| B-08/C-10/D-03/E-03 ✔ | `.kittify/AGENTS.md` template: commit `.kittify/missions/` "Mission definitions" and `.kittify/charter/charter.md` "Project charter"; also carries the `spec-kitty-saas` Docker policy | `assets/templates/AGENTS.md:145-147, 192-193` |
| C-11 ✔ | "Authority references: project glossary `docs/context/`; architecture ADRs `docs/adr/`" in every implement/review prompt: this repository's layout, offered as authority to every project | `src/runtime/next/prompt_builder.py:152` |
| B-06 ✔ | `spec-kitty-mission-review` ships this repository's own release gates (`cd <spec-kitty-repo>`, the EXPERIMENTAL e2e repository) to every project | `assets/skills/spec-kitty-mission-review/SKILL.md:524-690` |
| B-10 ✔ | Local-mode `init` copies this repository's `.kittify/memory/` (7 files, byte-identical) into the user's project | `template/manager.py:130-137` |
| B-03, B-04, B-05/C-18, B-07, C-07, C-20, E-20 | Stale skill and help text: "Built-In Types", research guidance keyed on type ids, `packs/built-in` paths, a `.kittify/missions` retrospective path, "profile resolved through a registry", "repo_root still owns governance" | listed in B and C |

### 1e. Dead mechanisms (no reader, no producer)

| ID | What | Where |
|---|---|---|
| B-13 | `prepare_command_templates` / `generate_agent_assets` Mission-Type command overlay | `template/asset_generator.py:37-116`, re-exported in `template/__init__.py` |
| B-09 | Divergent duplicate `src/specify_cli/templates/` (AGENTS.md, claudeignore, vscode settings); only two slow packaging tests read it | `src/specify_cli/templates/` |
| B-20 | `mission-tracer-files` templates, never delivered | `assets/templates/mission-tracer-files/` |
| C-19/E-11/D-08 ✔ | `SPEC_KITTY_PACKS_ROOT` still in the asset-source fingerprint; `doctor env-file` still lists `SPEC_KITTY_ORG_TOKEN`/`_AUTH_HEADER`. The shipped `m_3_2_8_provision_kitty_env` cannot be edited (DIRECTIVE_044) and stays. Already Wayfinder Evolutionary Bridge F2. | `runtime/asset_preparation.py:133`; `doctor env-file` |
| E-04/E-05/C-12 | Retrospective permission and precedence flags read nowhere; `PolicyResolutionError` caught but unraisable; its deprecation link points to a missing doc | `retrospective/policy.py:41, 74-78, 165-200`; catch at `runtime_bridge_retrospective.py:203` |
| C-17/E-06 | `agent decision open --flow charter` still accepted as input | `decisions/models.py:40`, `cli/commands/decision.py:453` |
| E-10 | `runs_first` / `structural_detect` / `reselect_when_recorded` hooks with no implementer among 28 migrations | `upgrade/migrations/base.py:105-116, 212-242`; `registry.py` |
| E-13 ✔ | `toml`, `tomli-w`, `cryptography`: no import anywhere in `src/` | `pyproject.toml:82-83, 87` |
| E-12/D-10 | Wheel ships `specify_cli/.contextive/*.yml`, including `governance.yml` of removed terms; no runtime reader | wheel listing (D) |
| E-08 | State-surface rows owned by deleted modules (`charter_lint_report`, `charter/_io`) | `state/contract.py:259-275` |
| A-07, A-24, D-12, D-13, E-18, E-19, B-23, C-14 | Comments and docstrings citing deleted code as live; AGENTS.md (= CLAUDE.md) still names Charter rc.7 / client 0.2.0rc7 (baseline pins rc.8) | listed in A, D and E. Forward Bearings C4 owns the rewrite |

## 2. Legitimate retained capabilities

| Capability | Where | Justification |
|---|---|---|
| Closed-world definition reader (A-01) | `runtime/next/mission_definition.py:95-130, 347-355, 445-481` | **Admissibility, not an authoring authority.** It refuses only what the executor cannot act on (FR-013; R4 `work_package_lifecycle`), checks file containment, and judges no authoring quality, cross-pack references or applicability. Removing it would let unexecuted fields be silently ignored. Borderline: A-02 (requirement-kind vocabulary restates Charter ADR-0092) is a coupling note for the contract owner. |
| Operator-supplied store `.kittify/mission-types/`, `init --mission-type`, `mission-type add`, duplicate refusal (A-04, A-05) | `mission_definition.py:491-499, 808-861` | D-1a explicit supply: filled only from named sources, nothing shipped or fetched, no layering, duplicate refused (R3). Not a Core catalogue. Governed-mode exposure is 1b. |
| Recorded definition + provenance (I-1); Charter-served definition re-laid out at create (A-06) | `charter_provider.py:323-376, 459-510`; `mission_creation.py:283-301` | I-1. Scratch dir only, no cache, no reuse; non-answer → `GovernanceRefusal` ("A local definition is not used in its place"). Sub-point A-06 is ambiguous (§3). |
| Provider seam (C-01…C-05, C-22) | `core/governance_provider.py:172-287`; `charter.py:80-105`; `agent/profile.py:84-105`; `session_start.py` | D-3; NFR-002 one consultation; thin reads; session-start reads only config and Op records. |
| Record-only dispatch, stated profile unverified (C-06) | `invocation/` | R-7, FR-015. |
| Interim pre-review gate (C-14) | `review/gate_bindings.py` | FR-016 under R-1 (interim). Docstrings stale. |
| `policy:` config (C-16) | `policy/config.py:125-190` | Execution admissibility (resp. 4). **Unverified** whether Charter has a counterpart. |
| `project.path_conventions` precedence (A-12, C-15) | `config/path_conventions.py` | Recorded transitional exception (Operator, 21 Dec). Naming `_layered_…` is stale. |
| `mission run` (A-22), `kernel.mission_type_key` (A-25) | | Run the recorded copy only; no discovery tiers; no default. |
| Migrations: `4.0.0_remove_pack_rendered_commands` (D-06), incumbent notice (FR-008), in-flight stop (FR-009), ledger seed (D-12), `backfill-mission-type` (A-23) | `upgrade/` | Demonstrably necessary migration behaviour. Gaps in D-04 and D-05 (§3). |
| `missions` and `memory` members of `_OPERATOR_AUTHORED_SUBTREES`; memory backup | `init.py:477, 524-577`; `template/manager.py:136` | **Overturned by F (STRONG):** they back up hand-written content that init deleted before rc5 (#4759). Keep them even when the probe goes. |
| Retrospective schema literals (doctrine/DRG/glossary kinds) | `retrospective/schema.py` | **F (STRONG):** models are `extra="forbid"` and validated strictly (`reader.py:423`); narrowing them breaks reading rc8/rc9 records. Keep as read-only literals. |
| `origin="pack"` skill-manifest reader (E-09) | `skills/manifest.py:21, 43-45` | Migration read of older manifests (F, STRONG). |
| Core skills and shells (B-01, B-17, B-19, B-21) | `assets/` | FR-011/FR-018, resp. 5. Contrary finding: the catalogue no longer projects pack skills. |
| Pins (D-11) | `pins/charter-service.source.yaml`, `read-service` | "Core holds only pins". The README's "never fetches" is inaccurate: `service fetch --service charter-service` downloads the jar. |
| Test pin of Open Packs definitions (E-22) | `tests/_support/mission_definition.py` | Test fact; no `src/` reader. |

## 3. Ambiguous cases requiring architectural judgement

| # | Case | Facts | Owner |
|---|---|---|---|
| Q1 | **Core default Mission Type id at create** (A-03) | ADR-0007 D-1 gives selection to Charter (resp. 3); #8458 allows explicit supply only. The default is the only selection Core makes. Retirement R1 assumes "no default"; confirm. | Operator/Architect |
| Q2 | **Step-named command vocabulary, `spk-mission-*` skills, Core-authored specify/plan interview questions** (B-02, B-18, A-19) | F (STRONG): Open Packs step prompts call `/spec-kitty.analyze` (17×), `.specify` (10×) and others, so removal must be coordinated across both repositories. Open Packs also still references `/spec-kitty.charter`, which Core no longer ships (upstream gap). Interview **text** is authored material (resp. 1); the interview **gate** is Core's. Lenses A and E disagreed; resolved as ambiguous. | Undertaking II, with #8447 and Open Packs |
| Q3 | **Review independence based on self-stated profiles** (C-08 ✔) | `actor_identities_independent` (`status/models.py:466-482`) returns True for the same tool and model with different `--profile`. Since R-7, stated profiles are recorded as unverified. Traced to the function and its callers, not run end to end through `accept`/`consolidate`. | Operator |
| Q4 | **Recorded copy's sha256 never verified on read** (A-10) | R6: an edited recorded definition loads and runs. Bears on ADR-0007 §5's first principle (identity, revision and provenance of the consumed definition stay distinguishable). | Architect |
| Q5 | **Asymmetric admissibility** (A-06) | A Charter-served field outside `_write_definition`'s fixed list is silently dropped before FR-013 can refuse it; the same field in a supplied definition is refused. Code read only. | Architect + Charter contract owner |
| Q6 | **Explicit-supply commands in a governed project** (A-08, C-09) | Refuse, annotate, or obtain from the provider? `record` (#8446, transitional) is the sharpest case. R2 proposes "provider or refuse"; confirm. | Operator, with #8446 |
| Q7 | **User-home rc9 leftovers** (D-02): `~/.kittify/missions/*`, `~/.{claude,agents}/skills/spk-charter-*` | F (STRONG): co-installed rc9 still uses them, so never delete; at most a notice. Observed live: rc9 reinstalled the retired `spk-charter-*` skills into `/root/.claude/skills` during this Op (E-21); agents in this environment are offered both. | Operator |
| Q8 | **`agent_profiles_manifest.json` and 52 `.gitignore` lines kept indefinitely** (D-07) | Transitional. A sunset is needed, not removal now. | Operator |
| Q9 | **Retrospective policy is Core's own default in governed projects** (C-12) | Charter is never consulted. Execution or governance? | Architect |
| Q10 | **Should init still write `.kittify/AGENTS.md` at all?** | Nothing points agents at it (F), so even its valid rules (encoding, paths, git) never reach them. | Operator |
| Q11 | **#8470**: consolidate refuses a pre-review commit of a supplied Mission Type | Listed, not decided. | Undertaking II |
| Q12 | `path_conventions` per-type section keyed by a Charter-only type id is refused in governed mode (A-12b) | Code read only. | With the transitional exception |
| Q13 | Correctness gaps in necessary migration behaviour: D-04 (the in-flight stop misses an rc9 default Mission with an issued step when the upgrade runs from `main`; afterwards `next` refuses `MISSION_DEFINITION_NOT_FOUND`; reproduced by D; **not filed**, and distinct from #8463); D-05 (`upgrade --dry-run --json` omits the incumbent notice) | Not residue; real defects in retained behaviour. | Operator (file?) |
| Q14 | Glossary event logs (C-21/E-07); `.contextive` in the wheel (E-12); `AGENT_PROFILE` tool-surface enum (D-16) | Low value; pruning old logs is legitimate migration. | Implementer's discretion |

## 4. Reachability and consequences of removal

- **Reachable by every user:**
  - 1a A-03 (every create without `--mission-type`);
  - A-17 (every interview);
  - 1c B-11 (every package-mode `init` on a machine with an rc9 home);
  - 1d (every fresh `init` and every work-package prompt).

  Removal changes visible behaviour. A-03 changes a CLI contract: create without a type refuses. That needs a
  changelog fragment and updates to the shells and skills that omit `--mission-type`.
- **Reachable only in governed projects** (1b). There are no users of the governed path outside #8410's qualification
  today. Removal narrows a silent-fallback hole and is low-risk now, higher-risk after 4.0.0.
- **Unreachable or dead** (1e, A-14, A-15 probe, D-14). Removal changes no reachable behaviour, but B-13, B-14 and D-14
  touch `__init__.py`, which needs a version bump and a changelog fragment.
- **Conditions found by the opposed lens:**
  - A-13 and B-12 are currently the only surfaces that mention `.kittify/missions/`. Remove them only together with
    adding `.kittify/missions/` to the incumbent-paths notice.
  - Keep the `missions` and `memory` backups.
  - Keep the retrospective schema literals and the `origin="pack"` reader.
  - Keep the `# runs-first:` annotation in the order manifest when removing E-10's ClassVar.
  - B-06 waits until this repository has a Charter route (#8410), or moves to a repo-local skill first.
- **Shipped migrations** (`m_3_1_2`, `m_3_2_8`) stay untouched (DIRECTIVE_044). Only their non-migration readers go.

## 5. Ordered retirement proposal

Five slices. Each is independent of Shattered Glass and needs no compatibility layer or new gate. The order runs from
highest consequence to lowest effort. Checks are behavioural, at the public entry point.

**R1. Stop Core selecting a Mission Type** (after Q1). Remove the `or "software-dev"` defaults (A-03),
`MISSION_CHOICES`/`DEFAULT_MISSION_KEY` (B-14) and the `_DEFAULT_MISSION_TYPE` labels (use the recorded type or
`None`). Make `decisions/emit` read the Mission's recorded type (A-17). Update the shells and skills that omit
`--mission-type`.
*Checks:*
- `agent mission create x --json` without `--mission-type` refuses with a selection-specific code, ungoverned and with
  a stub provider, and writes nothing;
- a research Mission's interview events carry `mission_type: research`;
- `reconcile` output is unchanged.

**R2. Close local definition surfaces in governed projects** (after Q6). `design-context` obtains the definition through
`governance_provider.provided_definition` or refuses (A-09). `mission-type record`/`--amend-requirement-kinds` obtain
from the provider or refuse with a `CHARTER_*` code (C-09). `list`/`show`/`add` state that the project is governed and
do not offer the local store as the source; the `specify` shell stops telling governed users to `add` (A-08, B-01).
*Checks:*
- governed stub with a divergent local copy: the `design-context` digest equals the digest create records;
- rerun C's R10: refused, nothing recorded;
- `mission-type list` in a governed fixture names the provider.

**R3. Drop dependence on rc9's catalogue layout.** Remove `_has_global_runtime` and its branches, `activate_mission`,
`FileManifest`'s `.kittify/missions` reading (or derive it from the recorded definition), the dead `agent config`
branch, and the doctor false positive (B-11, D-14, A-13, A-14, B-12). In the same change, add `.kittify/missions/` to
the incumbent-paths notice. Keep the `missions`/`memory` backups.
*Checks:*
- `init` with a planted rc9 `~/.kittify/missions/` produces the same tree as a clean init (D J6 = J1);
- `verify-setup --json` reports no `.kittify/missions` path;
- `upgrade` on a fixture holding `.kittify/missions/` lists it in the notice and leaves it byte-identical;
- `agent status doctor` on a fresh init reports no stale assets.

**R4. Stop exporting incumbent and repo-internal governance text** (Q10 decides whether R4a removes passages or the
file).
- **(a)** AGENTS.md template passages (charter, missions and the SaaS Docker policy);
- **(b)** the `prompt_builder.py:152` "Authority references" line;
- **(c)** the local-mode memory copy (keep the backup);
- **(d)** stale skill and help text (B-03, B-04, B-05 path, B-07, C-07, C-18, C-20);
- **(e)** `spec-kitty-mission-review`'s repo-internal gates, sequenced after #8410 or moved to a repo-local skill.

*Checks:*
- the fresh-init tree has no instruction naming `.kittify/charter/` or `.kittify/missions/` as live;
- a work-package prompt from `next` contains no `docs/adr/` authority line;
- local-mode `init` leaves `.kittify/memory/` empty or the operator's content intact;
- the shipped mission-review skill contains no `<spec-kitty-repo>`.

**R5. Remove dead mechanisms.** B-13 overlay; B-20 tracer templates; the `PACKS_ROOT` fingerprint and the ORG vars in
`doctor env-file` (not the shipped migration); retrospective flags and `PolicyResolutionError` paths (keep schema
literals); `--flow charter` as an `open` input (keep the read enum); E-10's ClassVar/reselection (keep the annotation);
`toml`, `tomli-w` and `cryptography`; `.contextive` excluded from the wheel; E-08 rows re-owned as `legacy`; and B-09's
duplicate tree with its tests (the tests are Shattered Glass's).
*Checks:*
- the CLI command tree is unchanged except `--flow charter` refusing on `open`;
- old rc8/rc9 retrospective and decision records still read;
- the wheel has no `.contextive/`;
- `uv lock` resolves without the three dependencies;
- the dead-module gate stays green.

**Not proposed for retirement:** `spec-kitty workflow` (Saving Grace round-8 ruling keeps it for the Mission Type
revision; fact for that decision: nothing executes `*.workflow.yaml`, and `test_no_dead_modules.py:353-356`'s claim
that `planner.py` uses the registry is false); everything in Q2–Q14 until ruled; and text drift in CLAUDE.md/AGENTS.md
(Forward Bearings C4).

## 6. Already known and for Shattered Glass (#8399)

- **Re-verified at the baseline (E-17), all still present:**
  - three absence gates that outlived their code;
  - `test_charter_no_specify_cli_import.py`, vacuous over an empty `src/charter`;
  - `tests/fixtures/charter_pack_cutover/` (55 files, no reader);
  - the glossary seed and the hook override copy.

  Open PR #8467 does not overlap.
- **New test residue offered to Shattered Glass, not proposed here:**
  - E-14: dead org-pack helpers (`tests/_support/org_pack_config.py`, plus helpers in `test_bridge_io.py` and
    `test_rebaseline.py`);
  - E-15: `test_no_absolute_pack_paths.py` requires the repository's incumbent `.kittify/charter/charter.yaml`, and
    two more tests keep incumbent file rules alive. Keep the files until this repository is governed through Charter;
    retire the tests;
  - E-16: six further gates whose subject is gone, the same class as #8399 item 2;
  - B-09's two packaging tests.
- **Filed, not re-proposed:** #8446 (A-21), #8447, #8462 (C-02), #8463, #8464 (B-12 help text, C-20 dispatch wording),
  #8481, #8470.

## 7. Contrary findings and corrections

- **No longer exists:**
  - no bundled Mission Type, fallback or catalogue in the wheel;
  - no `pack.yaml`, `packs/` or `.kittify/charter-packs` definition reader;
  - no overrides tier except `workflows/`;
  - no invocation router, profile catalogue or `charter_packs`;
  - no `mission run` discovery tiers;
  - no governance vocabulary in `mission_v1/events.py`, `contracts/`, schemas, error codes or registered migrations.
- **#8447 needs a correction.** Its `prompt_builder` `_DEFAULT_MISSION_TYPE` and the second one in
  `workflow_executor.py` were removed by `1c79060f` (#8389/#8446), an ancestor of the baseline. Three other
  `software-dev` defaults remain (§1a), plus the A-18 keyings.
- **Orientation drift.** `dispatch` on `main` is not refused by rc9 or by rc10 in a fresh project. The standing
  orientation's "refused on `main`" does not hold there (coordinator run, Ops `01MAH2DACY25R4T46BA4147Q9G` and
  `01MAH2DCYMDZTK3PKQ3JMDM4D4` in a scratch project).
- **Pin README.** `service fetch --service charter-service` does download the jar; the README says Core never fetches it.

## 8. Proposed Wayfinder records (not written)

1. **Selection at create:** whether Core may hold any default Mission Type id, and how an ungoverned operator names the
   type (D-1 resp. 3 × #8458). Q1.
2. **Recorded-definition integrity and admissibility symmetry** under ADR-0007 §5's first principle and I-1. Q4 and Q5.
3. **Explicit-supply surfaces in governed projects** (`mission-type` commands, `design-context`, salvage). Q6, with
   #8446 and #8463.
4. **Review independence when profiles are self-stated** (a consequence of R-7). Q3.

## Limitations

- **Governed path:** no Charter service or stub was run. A-06, A-08, A-09 and A-12b and the governed arm of A-03 come
  from code tracing; C-09 was run against an unreachable provider only.
- **Upgrade coverage:** no 3.2.7-floor upgrade, no in-flight path with claimed or in-progress work packages, and no
  salvage choice was exercised. D-04 was reproduced once, by lens D.
- **Package-mode init:** lenses B and E simulated it (monkeypatch / unzipped wheel); lens D's installed-wheel runs
  corroborate B-11.
- **Partial scans:** no full import graph; E's dead-helper scan stopped partway. The three 1,000+-line skills were
  grepped, not read in full.
- **Not verified:** C-08 end to end through `accept`/`consolidate`; whether Charter has a counterpart for `policy:`
  config (C-16).
- **Environment side effects:** lens D's `service fetch` created `/root/.cache/spec-kitty/` with the real HOME (lens D
  reports deleting it). The rc9 instrument reinstalled retired `spk-charter-*` skills into `/root/.claude/skills`
  (E-21). The cause is likely this environment's rc9 session hook or `dispatch`, but that is unattributed.
- **Not a security review.** The squad shares one model and environment; the opposed lens ran as an adversarial reading
  of the same evidence, not as an independent review.
