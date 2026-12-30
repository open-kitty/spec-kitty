# Changelog: undertaking-custody contract

Every change to [`openapi.yaml`](./openapi.yaml) and [`LAUNCH.md`](./LAUNCH.md) is recorded here. The contract is a
**candidate** until 1.0.0: a 0.x version may change without a deprecation period.

## 0.1.0 (candidate, 30 December 2026)

First candidate, for evaluation by Ocelle Studio and Core.

- Service routes: `GET /handshake`, `GET /health`, `POST /shutdown`, `GET /openapi.yaml`.
- Undertakings: `GET /undertakings` (paged, newest identity first), `GET /undertakings/{undertakingId}` (with every
  holder ref).
- Artefacts: `GET /undertakings/{undertakingId}/artefacts`, `.../artefacts/content`, `.../artefacts/revisions`,
  `GET /undertakings/{undertakingId}/workspaces`.
- Selectors `ref`, `revision` and `workspace`; provenance in `source` and the `Custody-*` headers; `ETag` and
  `If-None-Match` on content.
- Problems (RFC 9457) with stable `code`s.
- Launch contract: `serve --root --state-dir [--idle-timeout]`, the endpoint file, readiness, stop, exit codes.

Changes made to the candidate while the first implementation was built:

- `400` gained `parameter_invalid`, for a `pageSize` or `limit` that is not a whole number in its range. The contract
  named no code for it.
- The content route's `200` gained the media type `application/x-ndjson` (a `.jsonl` artefact).
