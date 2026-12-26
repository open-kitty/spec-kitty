---
title: Specification-Driven Development (SDD) in Spec Kitty
description: How Core executes an authored Specification-Driven Development undertaking from a supplied Mission Type definition; the method itself is authored in Open Packs.
doc_status: active
kind: Explanation
updated: '2026-12-25T00:00:00Z'
audience:
- profile: external/tech-lead-evaluator
  guidance_text: Read this to see what Core does when it runs a specification-driven Mission, and where the method itself is defined.
- profile: internal/lead-developer
  guidance_text: Read this for what Core enforces in a Mission and for the requirement ID grammar before you write or cite a spec.
related:
- context/mission-types
- architecture/spec-driven-development
- architecture/spec-kitty-mission-workflow
---
# Specification-Driven Development (SDD) in Spec Kitty

Specification-Driven Development, inspired by GitHub's [Spec Kit](https://github.com/github/spec-kit), is the
method Spec Kitty is built around: an agreed specification comes before implementation, and the result is
checked against it. This page says what Core does when it runs such an undertaking. It does not define the
method.

## Who owns what

- **The method is authored, not built in.** The steps of a specification-driven Mission (discovery, specify,
  plan, tasks, implement, review), their prompts, templates and interview questions, and the principles behind
  them are written as Mission Type definitions and doctrine in
  [Open Packs](https://github.com/open-kitty/open-packs) (for example `packs/foundation/missions/<id>/`).
  Change the method there.
- **Governance is established by Charter.** A governed project's Charter activation decides which Mission Types
  and which guidance are in force; see [Context: Governance](governance.md).
- **Core executes.** Core 4.0.0 bundles no Mission Type. It records the definition a project supplies, or the
  one Charter provides, into the Mission when it is created (`kitty-specs/<mission>/mission-type/`) and runs
  the Mission only from that recorded copy.

## What Core does with an undertaking

- **Runs the recorded steps.** `spec-kitty next` issues the next step of the recorded definition, with the
  step's prompt and, in a governed project, the governance in force for it.
- **Keeps the artifacts.** A Mission's specification, plan, work packages and status live under
  `kitty-specs/<mission>/`. Status moves only through the status event log (`status.events.jsonl`), which
  `spec-kitty agent tasks status` reads.
- **Checks what it can check.** Requirement IDs in the spec are parsed with one grammar (below);
  `finalize-tasks` validates that work packages cite declared requirements and that their dependencies
  resolve; the review and consolidation gates judge the committed work against the approvals recorded for it.
- **Lands the result.** `spec-kitty consolidate` integrates the approved work into the target branch.

How a step should be carried out (how deep to interview, what a good plan contains, when to write tests first)
is the definition's guidance, not a rule Core adds.

## Code and specification

A specification in Spec Kitty is a **change request**: it describes the change from the current state to the
desired one, not the whole system. The code describes the current state a change starts from, so read it to
learn what exists before you implement the requested change.

That is a statement about current state only. The code is not architectural authority: it records how Core is
built today, not how it is intended to be. Intended architecture is held in Wayfinder
([`open-kitty/wayfinder`](https://github.com/open-kitty/wayfinder)) and in Core's accepted ADRs; where the code
departs from them, the departure is the thing to raise, not a precedent to follow.

## Glossary: requirement identifiers

### Requirement ID

| | |
|---|---|
| **Definition** | A stable identifier for one spec requirement: a kind (`FR`, `NFR`, `C`, or `SC`; a research Mission also accepts `DR`, `AR` and `QR`), a digit string whose width is significant, an optional single lowercase letter suffix, and an optional `<mission-slug>#` qualifier; canonical form is kind uppercase, digits verbatim, suffix lowercase. |
| **Context** | Spec-Driven Development |
| **Status** | canonical |
| **Applicable to** | `3.x` |
| **Do NOT use when** | The identifier is an implementation-concern ID (`IC-##`, a separate plan-level grammar; see the linked ADR below), or a work package ID. |
| **Related terms** | [Success criterion](#success-criterion), [Qualified citation](#qualified-citation), [work package](./orchestration.md#work-package), [Mission](./orchestration.md#mission), the single-grammar-authority ADR (`../adr/3.x/2026-09-29-1-requirement-id-grammar-single-authority.md`) |

---

### Success criterion

| | |
|---|---|
| **Definition** | A measurable outcome a spec declares with the `SC` kind. It is a Requirement ID that is tracked (reported in finalize-tasks' informational success-criteria coverage) but not gating: an undeclared `SC` ref cited on a work package still fails as `unknown_spec_id`. |
| **Context** | Spec-Driven Development |
| **Status** | canonical |
| **Applicable to** | `3.x` |
| **Do NOT use when** | The concept is an acceptance scenario of a user story, or a functional requirement whose mapping is coverage-gated. |
| **Related terms** | [Requirement ID](#requirement-id), [Qualified citation](#qualified-citation) |

---

### Qualified citation

| | |
|---|---|
| **Definition** | A Requirement ID prefixed with another mission's slug and `#` (`<mission-slug>#FR-###`). It belongs to the named mission, is never declared, required, flagged, or warned about, and is reported as `foreign_qualified` (never failing) when cited in a work package's refs; the qualifier itself is never resolved. |
| **Context** | Spec-Driven Development |
| **Status** | canonical |
| **Applicable to** | `3.x` |
| **Do NOT use when** | Citing a GitHub issue reference (`#` plus digits) or a file path. |
| **Related terms** | [Requirement ID](#requirement-id), [Success criterion](#success-criterion), the single-grammar-authority ADR (`../adr/3.x/2026-09-29-1-requirement-id-grammar-single-authority.md`) |
