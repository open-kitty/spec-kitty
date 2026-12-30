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

Changes made after the first review (30 December 2026):

- `Selection` gained `default-branch`, and the order in which the rules are asked changed: the recorded target branch,
  the recorded Mission branch, the default branch, then supersession. A consumer that switches on `selection` must
  accept the new value.
- `Custody-Ref` is percent-encoded (RFC 3986, UTF-8). `source.ref` in a body is not.
- The revisions route answers `400 revision_invalid` for an `after` that is not a revision of the artefact,
  `404 artefact_not_found` for an artefact with no revision at the source, and `400 selector_conflict` for `revision`
  or `workspace`.
- A query parameter given more than once is refused with `400 parameter_invalid`.
- `Revision.author` and `Revision.authoredAt` are absent for a commit that records no author.
- The general codes `not_found`, `method_not_allowed`, `bad_request` and `internal_error` are documented.
- LAUNCH.md: the process environment and JVM system properties change nothing the service does; the stop completes
  within 5 seconds; a recommended heap is named.
