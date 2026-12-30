# Charter contract-pack schemas (vendored for tests)

Copied unchanged from `open-kitty/spec-kitty-charter`, tag `v0.2.0`
(commit `7b5a61190d91872785d6abe4f37694ded3333675`), whose release carries them in `packs-contract.tar.gz`.
Core's guard runner (`src/specify_cli/status/guards/asset_runner.py`) does not read them at run time:
tests check the input it builds and the outputs it accepts against them, the lifecycle reader's
`authority` against `lifecycle.schema.json`'s role token, and the `builtin:review-independent`
configs Core accepts against `builtin-review-independent.config.schema.json`. Against
`contract-packs-v0.1.0-rc.8`, the copy before it, only `lifecycle.schema.json` differs: a state may
declare `incorporation: excluded` (Charter ADR-0099). Change them only by copying a newer Charter
tag and updating this file.

| File | Source path at the tag | sha256 |
|---|---|---|
| `guard-1.input.schema.json` | `contracts/packs/interfaces/guard-1.input.schema.json` | `e38bca53c096fd70ca0b0b7889e96472ea45ae2f9efdc0be3800081312babbd7` |
| `guard-1.output.schema.json` | `contracts/packs/interfaces/guard-1.output.schema.json` | `5138fb06d4429834c3e4d5944d77c15f18f9b5e5506ebd18fe2c6ab18c6053dd` |
| `action-1.input.schema.json` | `contracts/packs/interfaces/action-1.input.schema.json` | `e5e78c891838e755130ca400fb010dd6b24af9451f34353c27664602eddc68a9` |
| `builtin-review-independent.config.schema.json` | `contracts/packs/interfaces/builtin-review-independent.config.schema.json` | `6b26031a58027e5ae8cadc29ec07f1d30acf263f3b484ff288486a6b596248c3` |
| `guard.schema.json` | `contracts/packs/schemas/guard.schema.json` | `6c1859459f7d1f1eeadce59b2a6545b48039cbe89e88e164cc13653d9977ee5d` |
| `lifecycle.schema.json` | `contracts/packs/schemas/lifecycle.schema.json` | `3aef0f594e7c30007571b43e4692dba3801e7b04c8d5cc628f55c516923f22be` |
