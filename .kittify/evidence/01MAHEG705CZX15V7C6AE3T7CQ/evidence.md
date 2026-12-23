# Op 01MAHEG7: consolidation tests run the real machinery (#5749, #5344 rows)

- Commits: `8fee35e5` (helpers deleted, call sites unwrapped), `397f059e` (18 tests retired, #4474 assertion rewritten, ledger, changelog), merge of main `7eed24d8`.
- No file under `src/` changed.
- Session lead, own clone and install: nine files 95 passed with helpers and with helpers neutralised; done-recording break 16 failed with helpers, 41 without.
- Session lead, own clone at `8fee35e5` with its own install: `verify_twins.sh`, 31 pytest runs, every cell as recorded, both no-break controls green (102 tests or groups, 1099 cases).
- Merged branch: changed test files and ledger readers 405 passed.
- Delegated, not repeated by the session lead: `make test-fast` 3063 passed, 8 skipped; ruff clean; changelog checks clean; the 175-file sentinel for G15.
- Kept instead of retired: 4 of the 19 (one by the ruling's condition, three on a wiring break found during the work). The Operator agreed to keep the three: "Keep the three", in answer to "Keep those three?", in a question dialog in the Lab dispatcher session (session_01E5wJU8baCXrqRPo7NdkXTY) on 23 December 2026 at about 16:42 UTC, relayed by the Lab dispatcher. There is no comment URL.
