---
affected_files: []
cycle_number: 1
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-25T21:09:12Z'
reviewer_agent: claude
wp_id: WP14
---

# WP14 review (reviewer-renata), cycle 1: changes requested

Reviewed commit df60e14f2c7b (range 4670ff32e015..df60e14f2c7b; nothing after it touches the WP14 files; resolution merge 283aa3459e has an empty remerge diff).

What passes:
- **Charter, verbatim.** The approved text appears exactly once in `.kittify/charter/charter.md` (checked after collapsing whitespace). Leaving the line wrapping aside, the only other changes are the removal of the old read-service sentence and the old client-side list, which the WP required. The "Still open" sentence is still true and is unchanged.
- **ADR history kept.** The amendment is dated 2026-12-25, keeps D-5, D-6 and the earlier amendments as written, and cites the three Decision Moments.
- **No code changed.** `test_no_legacy_terminology.py` + `tests/docs` pass: 2249 passed, 2 skipped.

## Issue 1 (blocking): AGENTS.md states the target state as today's behaviour, and the Events bullet contradicts itself

The edits stay inside the two read-service statements, as required, but both now read as present-tense fact:
- Producer bullet: "Core reads and writes status only through it and the write service, and the CLI launches both".
- Events services bullet: "Core reads and writes status only through the read and write services and their released clients; the CLI launches both, bounded by a configured root, and never addresses ledger files".

Neither is true of this checkout. WP05 onward builds it. Today the CLI:
- reads `status.events.jsonl` itself (`status/read_surface.py`, `status.reducer`);
- writes it directly (`status.store.append_event`);
- does not launch the read service;
- has no write-service pin at all.

The same Events bullet still says "Still pending: the write-service pin … and binding the EventBridge to the launcher (#6195)". So within one bullet, the CLI "launches both" while one of the two services has no pin. AGENTS.md is also CLAUDE.md, the operating description every agent loads, and its Status Model section still describes the direct JSONL writes. An agent reading the new text today would misjudge how the CLI behaves now (for example, expect a read service to be running, or treat the current file-based status path as a violation).

The charter is normative, so the Operator-approved present tense works there. AGENTS.md describes the repository as it is.

**Fix:** keep the ruling, but say it is the intended state and when it becomes true. For example: "Per ADR 2026-10-29-1 Amendment 2026-12-25 (superseding D-6), Core is to read and write status only through the read and write services and their released clients, which the CLI launches, bounded by a configured root; Mission authored-states-and-asset-guards-01MAPJKZ builds this. Until it lands, the read service is pinned for CI conformance only and the CLI reads and writes the status log directly." Apply the same treatment to the Producer bullet. Keep the edits confined to these two statements.

## Issue 2 (small): ADR amendment states one bullet as a decision that no cited ruling makes

"Ledgers are addressed by `mission_id`." sits under **Decision** in an amendment "written on the Operator's rulings". None of the three cited Decision Moments rules it. Spec C-008 attributes it to "the Events 13.0.0 follow-up contract".

**Fix:** attribute it the same way, e.g. "Ledgers are addressed by `mission_id`, as the Events 13.0.0 follow-up contract defines (spec C-008)", or move it to context. The continuity/portability bullet is faithful to C-008 as it now reads (including c15c48aa2a); tying it to C-008 rather than to the Decision Moments would be more accurate, but it is optional.

## Issue 3 (optional, clarity): name the other clauses the amendment overrides

The general clause ("where they disagree, this amendment governs") already covers these, so this is not a blocker. Naming them explicitly would still help readers:
- D-5's write-service policy "one per git common dir" conflicts with "bounded by a configured root, … no git".
- D-5's "Reads keep working with no binary present" conflicts with services-only reads.
- D-7's list (`LocalFileEventBridge`, `write_service_protocol.py`, …) differs from the client-side list now in the charter.

Decide whether to name them; don't add any decision.

## Not in scope here (for awareness, no action in WP14)

`pins/README.md:37` and `docs/development/how-to/service-pins.md:72,77` still say the read service is CI-only and never launched. They describe current behaviour and should change with the code (WP05 onward).
