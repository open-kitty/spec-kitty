---
description: Validate dependencies, finalize WP metadata, and commit all task artifacts.
---
# /spec-kitty.tasks-finalize - Finalize Tasks

## Purpose

Validate the task artifacts, then finalize them once: take the work packages and
their dependencies from the authoritative WP list, write the dependencies into the
WP frontmatter, validate each WP's `requirement_refs` frontmatter (copied from the
WP list; the two must agree), generate `tasks.md`, compute the execution lanes and
commit all task artifacts to the Mission's planning branch. The authoritative WP
list is `wps.yaml` when it exists (this step's input in the split flow) and
`tasks.md` only for a mission without `wps.yaml`. With Spec Kitty, the planning branch is the
Mission topic branch when the Mission was created without `--topology`, otherwise
the Mission's target branch.

Roles, and any pinned profile, are assigned before this step (`tasks-packages`
Step 4a). Finalization commits the validated artifacts as final: nothing hand-edits the finalized task metadata (dependencies, owned files, requirement refs, lanes and branch fields) after the finalize commit; a later change to it is made and finalization run again. The implement/review hand-off of a WP's `role` and `agent_profile` is the one later frontmatter edit.
Re-finalizing has a limit once work has started: with Spec Kitty, for example, it
is refused with `LANE_MEMBERSHIP_FROZEN` when a started WP would change lane, and
when execution began but `lanes.json` is absent.

---

## WORKING DIRECTORY: Stay in the repository root checkout

**IMPORTANT**: This step starts in the repository root checkout. Do not create a worktree yourself.

## User Input

```text
$ARGUMENTS
```

## Steps

### 1. Run Validate-Only Preflight

**CRITICAL**: Validate before anything is written or committed. With Spec Kitty,
for example, run this preflight from the repo root:

```bash
spec-kitty agent mission finalize-tasks --validate-only --mission <mission-slug> --json
```

The preflight must:

- Read dependencies from `wps.yaml` (from `tasks.md` when there is none) and requirement refs from WP frontmatter
- Preview WP frontmatter updates without writing files
- Validate dependencies (check for cycles and invalid references). Keep the list's and each WP frontmatter's `dependencies` identical; with Spec Kitty, an explicit `wps.yaml` `dependencies` key wins and differing non-empty frontmatter is refused, while without `wps.yaml` non-empty frontmatter is primary and a mismatch with `tasks.md` goes unnoticed
- Validate ownership (see 1b)
- Validate requirement mapping:
  - Every WP has at least one accepted requirement reference (a declared FR, NFR, C or SC; a `<mission-slug>#<ID>` citation does not count)
  - Every ref gets one verdict: `malformed` and `unknown_spec_id` fail, and so does `undeclared_kind` on Core releases that act on declared kinds; `foreign_qualified` (another mission's ID) never fails; valid refs always count
  - Coverage follows the requirement kinds this Mission Type declares (`requirement_kinds` in its definition): every declared requirement of a **gated** kind is mapped to at least one WP; a **reported** kind is counted but never fails validation; an **untracked** kind may be cited and is not counted. For software-dev, functional requirements (`FR-###`, including one with a lowercase letter suffix such as `FR-###a`) are gated, success criteria (`SC-###`) are reported, and non-functional requirements and constraints are untracked. A Mission whose recorded definition declares no kinds has none gated; Core says so in `requirement_kinds_notice`
- Keep every authored `requirement_refs` item: finalize never erases or rewrites refs

If the JSON output contains `"error": "Requirement mapping validation failed"`,
do **not** run finalization. Report the blocking fields
(`missing_requirement_refs_wps`, `unknown_requirement_refs`,
`unmapped_functional_requirements`, and `rejected_requirement_refs` with each
ref's reason), compare them with `parsed_spec_ids` (the IDs finalize read from
spec.md, grouped by kind or by coverage), then fix the mappings in the authoritative WP list and
the WP `requirement_refs` (with Spec Kitty, for example:
`spec-kitty agent tasks map-requirements --mission <mission-slug> --json`).

### 1b. Ownership Overlap - domain-focused / refactor missions

The ownership rule: WPs that can run in parallel (no dependency path between them)
must not share `owned_files`; WPs linked by a dependency path may share files,
which places them in one execution lane. If validate-only fails with
`"error": "Ownership validation failed"` and `ownership_errors` listing
overlapping `owned_files`, WPs that can run in parallel claim the same files.

**Shared files are EXPECTED for domain-focused and refactor-oriented
missions** (cross-cutting strangler work, repo-wide migrations, boundary
enforcement) where many work packages legitimately edit the same files. This is
not a defect in the slicing. Handle it as follows:

1. **Link WPs that share files by a dependency path.** Make them dependent/linear
   (`dependencies`) so they execute sequentially in one execution lane (or, for
   `single_branch`, in the write checkout). That satisfies the ownership check
   and protects the checkout from concurrent edits. Limited parallelism is
   acceptable and expected for these missions - do not force artificial
   parallelism.
2. **Declare a broadly overlapping WP codebase-wide.** For overlap between WPs
   that have no dependency path, a WP expected to overlap broadly carries
   `scope: codebase-wide` in its frontmatter; the ownership validator exempts it
   from overlap and authoritative-surface checks. Keep the genuinely-targeted
   WPs (single test file, single module) narrow.
3. Otherwise re-slice so WPs that can run in parallel own disjoint files.

Do **not** fabricate disjoint `owned_files` that misrepresent which WP edits
which files solely to pass validation - link the WPs and/or declare codebase-wide
instead.

### 2. Run Finalization Command

Only after validation passes, finalize: write the WP frontmatter, generate
`tasks.md` from `wps.yaml`, compute lanes, and commit all task artifacts to the
Mission's planning branch. With Spec Kitty, for example, from the repo root:

```bash
spec-kitty agent mission finalize-tasks --mission <mission-slug> --json
```

With Spec Kitty, finalization also settles the topology when none was chosen at
create, by Mission size: at most 2 WPs, or one computed execution lane, gives
`single_branch` (WPs run in the write checkout); larger Missions get
`lanes_with_coord`: the Mission topic branch becomes the coordination branch and
one lane branch is cut from it per execution lane (plain `lanes` and `coord` only
when chosen explicitly). Lane worktrees are created only after that, by
`spec-kitty agent action implement`.

After finalization the repository root checkout may no longer show the planning
artifacts (with Spec Kitty, it moves off the topic branch when the Mission settles
to `lanes_with_coord`). Read them from the mission directory the executor resolves,
never from an assumed `kitty-specs/<mission>/` under the repository root checkout.
With Spec Kitty, for example: the `mission_dir` from
`spec-kitty agent context resolve --action <action> --mission <handle> --json`, or the
absolute paths from `spec-kitty agent mission check-prerequisites --json --paths-only --mission <handle>`.

### 3. Check Output

With Spec Kitty, the JSON output includes:

- `"commit_created": true/false` - whether a commit was made
- `"commit_hash"` - the commit hash if created
- `"wp_count"` - number of WP files processed
- `"dependencies_parsed"` - dependency relationships found
- `"requirement_refs_parsed"` - requirement reference mapping found
- `"ownership_warnings"` - soft warnings (glob-pattern zero-match, audit coverage)
- `"parsed_spec_ids"` - the requirement IDs parsed from spec.md, grouped by kind or by coverage; read the grouping from the output rather than assuming one
- `"rejected_requirement_refs"` - per WP, each unusable ref with one reason: `malformed`, `unknown_spec_id`, `foreign_qualified` or, on Core releases that act on declared kinds, `undeclared_kind`
- `"success_criteria_coverage"` - informational coverage of the reported kinds (for software-dev, success criteria): `referenced` (ID -> WPs) and `unreferenced`; never fails the run
- `"topology_decision"` - the topology settlement: `settled_this_run`, `topology_source` (`explicit`, `owned_checkout`, `default` or null), `settled_topology`, the `rule` that fired (`wp_count_le_2`, `code_lanes_le_1` or `lanes_with_coord`), `wp_count` and `code_lane_count`; with `--validate-only` it is a `preview` and nothing is written
- Validation details when checks fail (`missing_requirement_refs_wps`, `unknown_requirement_refs`, `unmapped_functional_requirements`, `rejected_requirement_refs`)

**CRITICAL - Ownership warnings require action before proceeding:**

Ownership errors and warnings also appear in the validate-only preflight: settle
them there, before the finalize commit. One found later is fixed by changing the
artifact and finalizing again, never by a hand-committed edit. If
`ownership_warnings` is non-empty, or the command emits `ERROR: Ownership` lines to
stderr, act on each issue before starting implementation:

- **Hard error** (`ownership_literal_path_errors` present, exit 1): A
  `owned_files` entry is a literal file path that does not exist in the
  repository. Fix by:
  1. Correcting the path (typo / wrong relative path), or
  2. Adding the path to `create_intent` in the WP frontmatter if the file will
     be created by this WP (planned-new-file).

  **Do NOT proceed to implement while any hard error is present.**

- **Soft warning** (`ownership_warnings` non-empty, exit 0): A `owned_files`
  glob pattern matched zero files. This may indicate in-flight work. Verify the
  pattern is correct and adjust it if needed.

Example `create_intent` frontmatter for a planned-new-file entry:

```yaml
owned_files:
  - "src/app/new_module.py"
create_intent:
  - "src/app/new_module.py"  # will be created by this WP
```

### 4. Verify

**IMPORTANT - DO NOT COMMIT AGAIN AFTER FINALIZATION**:

- Finalization commits the files itself (with Spec Kitty, `commit_created` and `commit_hash` in the JSON)
- If a commit was created, the files are ALREADY committed - do not run `git commit` again
- Other dirty files shown by `git status` (templates, config) are UNRELATED
- Verify using the reported commit hash, not by running `git add/commit` again

### 5. Report

Provide a concise outcome summary:

- Path to `tasks.md`
- Work package count and per-package subtask tallies
- Parallelization highlights
- MVP scope recommendation (reported here only: finalization generates `tasks.md`, so this step writes no MVP Scope note; analyze may flag a missing note)
- Finalization status (dependencies parsed, X WP files updated, committed to the planning branch)

**Required next step: a current analysis report before implementation.** The
analyze step reviews spec/plan/tasks consistency and records an
`analysis-report.md` (with Spec Kitty, `/spec-kitty.analyze`, then
`/spec-kitty.implement`); no work package is claimed for implementation until that report
exists (with Spec Kitty, implement refuses with `analysis_report_required`) -
analyze is not optional, it is the readiness gate implement enforces. The report is current only while the
spec, plan, tasks and governance are unchanged: editing any of them after analyze
makes the report stale, and implement refuses again until analyze runs again. Editing any other planning artifact the report judged (research, data-model, contracts, quickstart, decisions, occurrence_map.yaml, meta.json or a WP prompt) also invalidates its findings: re-run it.

## Output

After completing this step:

- `tasks.md` is generated from `wps.yaml` (when present)
- All WP files have `dependencies` field in frontmatter
- All WP files have `requirement_refs` field in frontmatter
- Dependencies are validated (no cycles, no invalid references)
- Requirement references are validated against spec.md
- Task artifacts are committed to the planning branch

**Next step**: the analyze step - the required pre-implementation gate - then
implementation (with Spec Kitty, `/spec-kitty.analyze`, then `/spec-kitty.implement`).
