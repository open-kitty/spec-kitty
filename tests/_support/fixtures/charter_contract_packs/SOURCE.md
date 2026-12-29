# Charter contract-pack schemas (vendored for tests)

Copied unchanged from `open-kitty/spec-kitty-charter`, tag `contract-packs-v0.1.0-rc.8`
(commit `60e364e89074d163f6557b4a9823f5f40b964adc`), from the release's `packs-contract.tar.gz`.
Core's guard runner (`src/specify_cli/status/guards/asset_runner.py`) does not read them at run time:
tests check the input it builds and the outputs it accepts against them, the lifecycle reader's
`authority` against `lifecycle.schema.json`'s role token, and the `builtin:review-independent`
configs Core accepts against `builtin-review-independent.config.schema.json`. The three interface
files `guard-1.input`, `guard-1.output` and `action-1.input` are byte-identical to
`contract-packs-v0.1.0-rc.7`; rc.8 adds `builtin:review-independent` to `guard.schema.json`'s closed
list and the review-independence config schema, and only rewords `lifecycle.schema.json`'s `event`
description (an edge with no event is taken on `next`). Change them only by copying a newer Charter
tag and updating this file.

| File | Source path at the tag | sha256 |
|---|---|---|
| `guard-1.input.schema.json` | `contracts/packs/interfaces/guard-1.input.schema.json` | `e38bca53c096fd70ca0b0b7889e96472ea45ae2f9efdc0be3800081312babbd7` |
| `guard-1.output.schema.json` | `contracts/packs/interfaces/guard-1.output.schema.json` | `5138fb06d4429834c3e4d5944d77c15f18f9b5e5506ebd18fe2c6ab18c6053dd` |
| `action-1.input.schema.json` | `contracts/packs/interfaces/action-1.input.schema.json` | `e5e78c891838e755130ca400fb010dd6b24af9451f34353c27664602eddc68a9` |
| `builtin-review-independent.config.schema.json` | `contracts/packs/interfaces/builtin-review-independent.config.schema.json` | `6b26031a58027e5ae8cadc29ec07f1d30acf263f3b484ff288486a6b596248c3` |
| `guard.schema.json` | `contracts/packs/schemas/guard.schema.json` | `6c1859459f7d1f1eeadce59b2a6545b48039cbe89e88e164cc13653d9977ee5d` |
| `lifecycle.schema.json` | `contracts/packs/schemas/lifecycle.schema.json` | `0783ef11b57232a8cd60558d8ade5fee6e8c6a5fb2df81ebfd3a3f5cfa5925c3` |
