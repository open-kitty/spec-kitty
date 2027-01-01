# Service pins

This directory holds one pin lockfile for each service that core runs:
`pins/<service>.source.yaml`, where `<service>` is `write-service`,
`read-service`, `charter-service` or `custody-service`.

A pin records which released build of the service core runs: the
release tag of the service's own release repository, the commit it
resolves to, the protocol versions, the core version range it needs and, for
each target, the release asset's file name and SHA-256 digest. The wheel ships
no service binary; the pinned assets are fetched and checked against these
digests.

## Release homes

| Service | Release repository | Asset prefix |
| --- | --- | --- |
| `write-service` | `open-kitty/spec-kitty-events` | `command-cli` |
| `read-service` | `open-kitty/spec-kitty-events` | `mission-status-api` |
| `charter-service` | `open-kitty/spec-kitty-charter` | `spec-kitty-charter-service` |
| `custody-service` | `open-kitty/spec-kitty` (this repository, `custody-v*` tags) | `undertaking-custody-api` |

The repositories moved from the `spec-kitty` organization to `open-kitty` on 2026-12-15. A pin
keeps the repository it was attested under, because an existing pin's repository wins over the
default; the current pins name the `open-kitty` repositories. A pin written before the move
named the old organization; bump it with
`--repository https://github.com/open-kitty/<repository>`.

The events services release with spec-kitty-events, under its `v*` tags since `v13.0.0-rc.1`
(ADR 2026-10-29-1); the charter service releases from its own repository under its
`v*` tags since `v0.2.0` (spec-kitty-charter ADR-0103; its release candidates were tagged `service-v*`). A service's tag, assets
and `SHA256SUMS` all live in that repository.

## What is pinned

- `read-service.source.yaml`: the Mission Status read service from spec-kitty-events
  `v13.0.0`, with its contract bundles, contract tools and conformance fixtures.
- `write-service.source.yaml`: the write service from the same release. The CLI
  downloads and starts both on first use, for the commands that work on a Mission.
- `charter-service.source.yaml`: the Charter service from spec-kitty-charter
  `v0.3.0`, a jar only (Java 25). It records and verifies the Charter release
  core's Charter journey runs against (Operator ruling, 2026-12-20). The CLI never
  launches, fetches or requires it (`charter-service` is not launchable, so
  `spec-kitty service fetch --all` skips it); a governed project runs its own Charter service
  (`docs/guides/how-to/governance/connect-to-a-charter-service.md`).
- `custody-service.source.yaml`: the custody service (`execution-service/`) from
  `custody-v0.6.0`, a jar only (Java 25 on every host). The CLI downloads and starts
  it when a command needs it; no other command looks for it, or needs Java because of it.

`make sync-services` fetches, verifies and unpacks the pinned assets for this host;
`make dev-setup` fetches the extras only. A placeholder pin (tag `service-v0.0.0` or an
all-zero commit) is refused when it is loaded.

## Rules

- Bump a pin only with `spec-kitty service vendor --service <name> --tag <tag>`.
- Never hand-edit a digest, a tag or a commit in a pin.
- The loader refuses an unknown key, a malformed field or a file whose name
  does not match its `service` field, with the code `SERVICE_PIN_INVALID`.

## Provenance

A GitHub `https://` bump verifies each downloaded asset's build attestation
before it writes the lockfile:

```bash
gh attestation verify <asset> --repo <owner/repo> \
  --signer-workflow <owner/repo>/.github/workflows/service-release.yml \
  --source-ref refs/tags/<tag>
```

The custody service's signer workflow is `execution-service-release.yml`.

A release whose attestation is missing, signed by another workflow, or from
another ref is refused, and the lockfile is left byte-identical. `--no-attestation`
skips the check: use it only for an offline mirror or a rehearsal, never for a
real bump. A `file://` repository has no attestation and is skipped, and an
installed CLI's `service fetch` verifies the pinned digest alone - the pin is
the trust root, not the release page.

## References

- Schema: [service pin lockfile contract](../kitty-specs/pinned-service-binaries-01M64N66/contracts/service-pin.schema.md)
- Decision: [ADR 2026-10-29-1](../docs/adr/4.x/2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events.md) (D-3)
- Charter release line: spec-kitty-charter ADR-0046
- Model: `src/kernel/service_pin.py`
