Op 01MAH69141Z513ZGRX6SN6GXWS: Core compares served Mission Status documents only (Golden Calf, Operation Shattered Glass II).

Ruling applied (Operator, 23 December 2026): the read service's failure table is the authority on malformed input; Core's Python is not the reference it mirrors there. Built on main 85bb4039, after #8467, whose three-path comparison this replaces.

Rule: tests/contract/_mission_status_conformance.py::is_refusal_document (an object whose only key is `refusal`, or `scenarios` that are all refusals), applied to the tree in one place, left_to_the_service. No path list, class table or exemption list. Checked against an independent count: of 103 pinned golden files, 34 mention a refusal anywhere and the rule classes exactly those 34 as refusal documents; 69 are served and all 69 are generated and compared.

Sequence as it happened: production behaviour probed for each boundary shape; boundary tests written; generator and test changed; CI script trimmed; implementation delegated under a written brief; I reviewed the diff, added logging of the oracle's exception, rebased onto main after #8467 (dropping my duplicate empty-meta test, removing #8467's path list and its test), and re-ran the checks below myself on the rebased tree.

Runs on the rebased tree: conformance, payloads, corpus-compare, store, tail-reader, typed-scalars, meta, aggregate and every test importing the generator or the compare script: 487 passed, 1 skipped. make test-fast: 3062 passed, 8 skipped. ruff check and format on the 7 changed Python files: clean. Changelog style and spelling: clean.
Planted breaks on the rebased tree (restored): rule returns True for everything -> 2 controls fail; rule returns False for everything -> 3 tests fail including the byte-for-byte test; stream poller made to skip blank lines -> both blank-line tests fail. From the delegated run, before the rebase: oracle page size changed -> 34 `differs`; oracle raises for a served fixture -> `stale`; profile_source validation and UTF-8 refusal neutralised in production -> their tests fail.

Withdrawn: detection that Core's Python and the service disagree on refuse-versus-serve for the same bytes, and same-bytes agreement on the line number, for all 34 refusal documents.
Not established: whether every other refused fixture shape (the unparseable final line, the projection refusals) has a Core boundary test; they were not in the commissioned four.

## Note added at landing (23 December 2026)

This note was written during the #8489 landing pass, after the Op closed. The text above is as the Op left it.

On "Not established: whether ... the unparseable final line ... [has] a Core boundary test":

- `test_read_events_still_raises_on_invalid_json` (`tests/status/test_read_events_tolerates_decision_events.py`) already held part of it: `read_events` raises `StoreError` on an unparseable, unterminated line that is the only line of the ledger.
- Commit 888979140 (its id before the landing rebase; "test(status): a cut-short, unparseable final ledger line is refused by the batch readers") added `test_corruption_unterminated_unparseable_final_line_is_refused_naming_its_line` to `tests/status/test_store.py`. It adds `read_event_stream` and a bad line after earlier rows. That commit was made at 10:51:41 UTC, after the Op closed at 10:46:57, so it is outside the Op. Its message says only the retired golden held this, which overstates it given the older test.
- The projection refusals remain as stated above.
