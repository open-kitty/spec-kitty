---
description: Publish a peer-review-ready report that stays faithful to findings and sources
---
# Publication Output — Prepare and Approve the Report

**Mission type**: `research` | **Step**: `output` (sequence index 4, depends on `synthesis`) | **Requested role**: `reviewer` (a reviewer profile such as `reviewer-renata` (`analysis-research`), or its code specialization `reviewer-renata-software` (`planning-analysis`) where the work is source code, fills it)

**Path reference rule:** When you mention directories or files, provide either the absolute path or a path relative to the project root (for example, `kitty-specs/<mission>/report.md`). Never refer to a file by name alone.

**Act on this mission only.** In a repository with more than one mission, make sure each command that acts on a mission acts on this one. With Spec Kitty, for example, pass `--mission <handle>` to each `spec-kitty` command; the `<handle>` can be the mission's `mission_id` (ULID), `mid8` (first 8 chars of the ULID), or `mission_slug`, and an ambiguous handle returns a structured `MISSION_AMBIGUOUS_SELECTOR` error rather than a silent guess.

## User Input

```text
$ARGUMENTS
```

Use `$ARGUMENTS` to focus formatting or audience concerns; it does not license introducing content that is not already in `findings.md`.

## Bootstrap

Load the action-scoped guidance that governs this step before starting: guidance rendered into the step, your Charter, or native guidance your harness loads. With Spec Kitty, for example:

```bash
spec-kitty charter context --action output --json
```

## What This Step Produces

`kitty-specs/<mission>/report.md`, and the operator's approval of its publication, recorded where the project keeps review outcomes. Publication approval is a **review outcome**, not a rendering step: ask for it only once the readiness checks below pass. The mission type declares no guard for it; the `accept` step confirms it was given.

## Publication Readiness

- A reader who arrives at `report.md` without `research/source-register.csv` or `research/evidence-log.csv` must still be able to evaluate the rigor of the work — the report stands on its own.
- The published artifact and the underlying evidence base must be **consistent**: every claim in the report traces to an evidence row, and every high-confidence evidence row that informs a finding is reflected in the report.
- Treat publication approval as a review outcome you earn, not a checkbox you tick — it exists so a rushed or unfaithful report does not reach `accept`. No guard declared by the mission type holds it: you and the operator do.

## Citation Completeness (research-citation-discipline)

- Every citation referenced in `report.md` must appear in `research/source-register.csv`, in the chosen format (BibTeX or APA).
- DOIs and URLs in the report match those in the register; access dates are preserved.
- Inline citations, footnotes, and bibliography are internally consistent — reviewers cross-check these, and inconsistencies erode trust in the whole report.
- Where the underlying evidence carried an explicit confidence tier, that tier (or its practical consequence — "treated as a secondary claim") survives into the report's prose; do not launder a low-confidence source into confident-sounding text.

## Methodology Clarity for Peer Review

- `report.md` describes the methodology in enough detail that a peer reviewer can assess whether the conclusions are warranted by the design (or clearly links to `plan.md` for the full detail).
- Inclusion and exclusion criteria, search strategy, and quality assessment approach appear in the report or a clearly-linked appendix.
- Limitations and threats to validity from `findings.md` are carried forward into the report — suppressing them here is a fidelity violation, not an editorial polish.

## Specification Fidelity (DIRECTIVE_010)

- The output must be **faithful** to `findings.md` and the underlying evidence. Do not introduce findings that are not supported by `research/evidence-log.csv`.
- Do not soften limitations or drop alternative interpretations to make the narrative read more cleanly.
- If a late edit changes a finding, the supporting evidence row must change with it — drift between `report.md` and `findings.md` is a fidelity break the reviewer must catch.

## What This Phase Does NOT Cover

The output step publishes the research. It does **not**:

- Re-scope the question (locked at `scoping`).
- Re-design methodology (locked at `methodology`).
- Add new sources or evidence — that is `gathering`'s job; if late discovery is genuinely needed, route back through the proper phase rather than smuggling a new citation into the report.
- Re-synthesize findings from raw evidence — `output` consumes `synthesis`'s output, it does not redo the interpretation.

If preparing the output reveals that synthesis is incomplete or unfaithful to the evidence, hand back to `synthesis` — do not patch over it during formatting.

## What To Do

1. Read `kitty-specs/<mission>/findings.md` and `research/source-register.csv` in full.
2. Draft `kitty-specs/<mission>/report.md`: verify the publication candidate matches `findings.md` and every cited source.
3. Confirm every claim traces to a `research/source-register.csv` row and every source is cited (citation completeness).
4. Assess clarity, methodology disclosure, and risk of misinterpretation for peer review.
5. Once the readiness checks above pass, ask the operator to approve publication, and record the approval where the project keeps review outcomes (on Spec Kitty 4.0.0rc9 and earlier, also as the `publication_approved` gate event). Never record an approval the operator did not give.
6. Commit `report.md` with co-author attribution per `DIRECTIVE_029` - Agent Commit Signing Policy and `DIRECTIVE_033` - Targeted Staging Policy.

## Quality Gates

- All citations in the report appear in the source register and resolve.
- Methodology is described at peer-review fidelity.
- Limitations and threats to validity are present, not hidden.
- Findings in the report are consistent with `findings.md`; no claim is unsupported.
- The artifact is in a form a peer reviewer would accept: proper structure, citations, abstract, conclusions.
- The operator's publication approval is recorded as an explicit review outcome, not inferred from the file existing.
