---
title: How to Use Retrospective Learning
description: Understand the retrospective commands, the policy Spec Kitty 4.0 applies, author records on demand, backfill historical missions, and read their proposals.
doc_status: active
kind: How-To
updated: '2026-12-21T00:00:00Z'
audience:
- profile: external/tech-lead-evaluator
  guidance_text: Written for the External Tech Lead Evaluator reader.
---
# How to Use Retrospective Learning

This guide is the canonical operator how-to for the retrospective learning loop introduced in
Spec Kitty 3.2.0. Other docs link here. For conceptual background on the four-category model and
bounded contexts, see
[Understanding the Retrospective Learning Loop](../../../architecture/retrospective-learning-loop.md).

---

## 30-second mental model

| What | Where it lives | Authored by |
|---|---|---|
| **Policy** (whether / when / how-to-fail) | Spec Kitty's default; no project setting is read in 4.0.0 | Governance or the operator |
| **Record** (`retrospective.yaml`) | `.kittify/missions/<mission_id>/` | Runtime (default), or `spec-kitty retrospect create` / `backfill` |
| **Summary** (aggregation across records) | stdout / JSON | `spec-kitty retrospect summary` — **read-only** |
| **Proposals** | Suggested governance changes inside a record | Read by people; not applied by Spec Kitty 4.0.0 |

The key distinction: **`create` authors; `summary` aggregates.**

---

## The default path (you do nothing)

Every completed mission produces a
`retrospective.yaml` automatically when `spec-kitty consolidate` runs:

```bash
# Normal mission completion
spec-kitty consolidate --mission my-feature

# After merge, the runtime authored:
#   .kittify/missions/<mission_id>/retrospective.yaml
# and emitted a RetrospectiveCaptured event in the mission's status.events.jsonl.

# Inspect the record
cat .kittify/missions/$(jq -r .mission_id kitty-specs/my-feature-01J6XW9K/meta.json)/retrospective.yaml

# Aggregate across all completed missions
spec-kitty retrospect summary
```

If generation fails (for example, the mission lacks an event log), the runtime emits a
`RetrospectiveCaptureFailed` event and prints a one-line warning. Mission completion is **not**
blocked. Author later with `spec-kitty retrospect create --mission <handle>`.

---

## Policy in 4.0.0

Spec Kitty 4.0.0 applies its default policy (generate a record after completion, warn and never
block when generation fails) and reads no project setting for it: the `retrospective:` block in
`.kittify/config.yaml` and the charter frontmatter are no longer read, so `enabled: false`,
`timing: before_completion` and `failure_policy: block` have no effect. Whether a retrospective
runs, and whether it gates completion, is for the project's governance or the operator to decide.

---

## Authoring a retrospective on demand

Use `retrospect create` to author a record for a single completed mission without re-running merge:

```bash
# Default: errors if a record already exists
spec-kitty retrospect create --mission my-feature-01J6XW9K

# Replace an existing record
spec-kitty retrospect create --mission my-feature-01J6XW9K --overwrite

# Merge into an existing record (deduplicates by (category, summary))
spec-kitty retrospect create --mission my-feature-01J6XW9K --update

# JSON output for tooling
spec-kitty retrospect create --mission my-feature-01J6XW9K --json
```

`<handle>` accepts `mission_id` (full ULID), `mid8` (8-char prefix), or `mission_slug`. The
resolver disambiguates by `mission_id`; ambiguous handles produce a `MISSION_AMBIGUOUS_SELECTOR`
structured error listing candidates.

---

## Backfilling historical records

After upgrading from a pre-3.2.0 project, populate retrospectives for old completed missions:

```bash
# Preview (no writes)
spec-kitty retrospect backfill --since 2026-01-01 --dry-run

# Apply
spec-kitty retrospect backfill --since 2026-01-01

# Single mission
spec-kitty retrospect backfill --mission my-old-feature

# Include skipped / failed candidates in the event log (useful for dashboards)
spec-kitty retrospect backfill --since 2026-01-01 --emit-skipped --emit-failures
```

Existing records are never silently overwritten by backfill. Use
`retrospect create --overwrite` per mission for that.

---

## Reading proposals

A `retrospective.yaml` may contain `proposals[]` suggesting changes to glossary, doctrine and
similar governance material. Spec Kitty 4.0.0 records them and does not apply them:
`spec-kitty agent retrospect synthesize` was removed with the governance machinery. Take the
proposals you want to keep to whoever maintains the governance: Open Packs for reusable material,
the project's own pack for project-specific material, established by Charter.

---

## Deprecated environment variables

`SPEC_KITTY_RETROSPECTIVE` and `SPEC_KITTY_MODE` are observed only: they change nothing and emit a
one-time deprecation warning per process. Unset them. Suppress the warning in CI with
`SPEC_KITTY_NO_DEPRECATION_WARNINGS=1`.

---

## What the commands DON'T do

- **`spec-kitty retrospect summary`** — read-only aggregation. Does NOT author or mutate any
  record.
- **The runtime** — does NOT mutate doctrine or glossary. Generation produces a record with
  proposals; nothing in Spec Kitty applies them.

---

## Common errors and remediations

| Symptom | Likely cause | Fix |
|---|---|---|
| `RETROSPECTIVE_RECORD_EXISTS` | Existing record on disk; called `create` without flag | Pass `--overwrite` or `--update` |
| `MISSION_NOT_COMPLETED` | Some WPs still in non-terminal lanes | Complete the mission first, or accept open WPs as known |
| `MISSION_AMBIGUOUS_SELECTOR` | Handle resolves to multiple missions | Use `mission_id` (ULID) or `mid8` instead of slug |
| Deprecation warning keeps firing | Env var set in shell or CI | Unset the env var |
| `cannot import name 'normalize_event_id' from 'spec_kitty_events'` during pytest collection (locally only) | Local PEP 420 namespace-package corruption from a partial pip uninstall — NOT a wheel bug | `uv sync --reinstall-package spec-kitty-events` (see [CONTRIBUTING.md](../../../development/contributing.md)) |

---

## Verifying your install

```bash
# Confirm the CLI exposes the new commands
spec-kitty retrospect --help              # should list create, backfill, summary
spec-kitty retrospect create --help       # should show --overwrite, --update, --json

# Confirm policy resolution
spec-kitty agent retrospect policy --json   # shows resolved policy + source map
```

If `spec-kitty retrospect` reports "No such command", run `spec-kitty upgrade` and re-check.

For the full operator quickstart including test-runner commands, see
[quickstart.md](https://github.com/spec-kitty/spec-kitty/blob/main/kitty-specs/retrospective-default-policy-01KS049J/quickstart.md).

---

## See Also

- [Understanding the Retrospective Learning Loop](../../../architecture/retrospective-learning-loop.md) — conceptual explanation
- [Retrospective Schema Reference](../../../api/retrospective-schema.md) — YAML and event schemas
- [CLI Commands Reference](../../../api/cli-commands.md#spec-kitty-retrospect) — flag reference
