---
title: 'Context: Dossier'
description: 'Glossary context for the dossier: what the word names today, and the retired artifact inventory and parity check whose files older repositories still hold.'
doc_status: active
kind: Explanation
updated: '2026-12-28T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Read this to know what "dossier" means today and which dossier files from older versions Core still ignores.
- profile: internal/ai-collaboration-agent
  guidance_text: Read this before acting on a dossier snapshot file you find in a repository; Core neither writes nor reads it.
related:
- context/technology-foundations
---
## Context: Dossier

Terms for a Mission's directory of records, and for the retired artifact inventory and parity check.

Core 4.0 removed the dossier package (`specify_cli.dossier`), `spec-kitty reconcile` and `spec-kitty migrate rebaseline-dossier-hashes`. No current code wrote a dossier snapshot, so the parity check had nothing to compare for a Mission begun on a current version. The artifact index, the expected-artifact manifest projection and the drift check went with it.

### Mission Dossier

| | |
|---|---|
| **Definition** | A Mission's directory of records under `kitty-specs/<mission>/`: its specification, plan, work packages, status files and evidence. |
| **Note** | Until Core 4.0 the term also named the artifact inventory system that indexed this directory, hashed each file and compared the result with a recorded snapshot. That system is removed. |
| **Context** | Dossier |
| **Status** | candidate |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Dossier Snapshot](#dossier-snapshot), [Branch-relative provenance](./orchestration.md#branch-relative-provenance) |

---

### Dossier Snapshot

| | |
|---|---|
| **Definition** | A file older versions wrote at `<Mission directory>/.kittify/dossiers/<mission_slug>/snapshot-latest.json`: the artifacts present at one moment, a completeness status and a parity hash. |
| **Note** | Core no longer writes or reads this file. Repositories begun on an older version still hold these files, some of them tracked. The ignore rules for `.kittify/dossiers/` stay, and the dirty-state checks still skip the file (`is_dossier_snapshot` in `src/specify_cli/status/preflight.py`), so a leftover snapshot does not block a status transition. An untracked one stays ignored by git. A tracked one is an ordinary tracked file: remove it with `git rm` and a commit. Modified or deleted without a commit, it makes `accept` refuse with `PATH_UNROUTABLE`. |
| **Context** | Dossier |
| **Status** | deprecated |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Mission Dossier](#mission-dossier), [Parity Hash](#parity-hash) |

---

### Content Hash

| | |
|---|---|
| **Definition** | A checksum of a file's contents (using SHA256) that locks in what the file contains. Any change to the file changes the hash, which makes it useful for detecting modifications. |
| **Context** | Dossier |
| **Status** | candidate |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Parity Hash](#parity-hash), [SHA256](./technology-foundations.md#sha256) |

---

### Parity Hash

| | |
|---|---|
| **Definition** | The checksum a dossier snapshot recorded over the `(relative path, content hash)` pairs of every artifact present, sorted by path. |
| **Note** | Nothing computes or compares a parity hash now; the value survives only inside dossier snapshot files that older versions wrote. |
| **Context** | Dossier |
| **Status** | deprecated |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Content Hash](#content-hash), [Dossier Snapshot](#dossier-snapshot) |
