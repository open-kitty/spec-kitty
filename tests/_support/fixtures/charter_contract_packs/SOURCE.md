# Charter contract-pack schemas (vendored for tests)

Copied unchanged from `open-kitty/spec-kitty-charter`, tag `contract-packs-v0.1.0-rc.7`
(commit `96419b488428c960ecf6d66f830d0c11a9babdf3`). Core's guard runner
(`src/specify_cli/status/guards/asset_runner.py`) does not read them at run time: tests check the
input it builds and the outputs it accepts against them, and the lifecycle reader's `authority` against
`lifecycle.schema.json`'s role token. The four interface and guard files are byte-identical to
`contract-packs-v0.1.0-rc.6`. Change them only by copying a newer
Charter tag and updating this file.

| File | Source path at the tag | sha256 |
|---|---|---|
| `guard-1.input.schema.json` | `contracts/packs/interfaces/guard-1.input.schema.json` | `e38bca53c096fd70ca0b0b7889e96472ea45ae2f9efdc0be3800081312babbd7` |
| `guard-1.output.schema.json` | `contracts/packs/interfaces/guard-1.output.schema.json` | `5138fb06d4429834c3e4d5944d77c15f18f9b5e5506ebd18fe2c6ab18c6053dd` |
| `action-1.input.schema.json` | `contracts/packs/interfaces/action-1.input.schema.json` | `e5e78c891838e755130ca400fb010dd6b24af9451f34353c27664602eddc68a9` |
| `guard.schema.json` | `contracts/packs/schemas/guard.schema.json` | `32a77a3b37be22340072d052d7ab5e1c957afa596d676a80cbd99664990b5b41` |
| `lifecycle.schema.json` | `contracts/packs/schemas/lifecycle.schema.json` | `c4c3d1892ee94efb7f3ad842bc1868c6e6df41813020fbe58de4ca204ba00f94` |
