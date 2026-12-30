# spec-kitty-execution

The execution domain's service(s) for Spec Kitty. The first increment is one capability: **read-only undertaking
custody**, served by `undertaking-custody-api`.

It answers, over a published HTTP contract and independently of any checkout or working directory:

- which undertakings (today: Missions, by `mission_id`) a repository holds, on any local or remote-tracking branch;
- which authored artefacts an undertaking holds, and their content, now or at an identified revision;
- the revisions of an artefact;
- for every answer, where it came from: the ref, the commit, and whether it is committed material or a working draft.

It writes nothing to the repository, executes nothing, and serves no status and no governance: those are Events' and
Charter's.

**Status: candidate.** The contract is version 0.1.0 and may change before 1.0.0. Nothing here is released.

- What is built and why: [`docs/design-disposition.md`](docs/design-disposition.md)
- The HTTP contract: [`contracts/undertaking-custody/openapi.yaml`](contracts/undertaking-custody/openapi.yaml)
- The process contract: [`contracts/undertaking-custody/LAUNCH.md`](contracts/undertaking-custody/LAUNCH.md)
- Contract changes: [`contracts/undertaking-custody/CHANGELOG.md`](contracts/undertaking-custody/CHANGELOG.md)

## Build

A JDK 25 or later. No `git` binary is needed, at build time or at run time.

```bash
./gradlew build
```

The build compiles for Java 25, runs the tests and writes
`custody-api/build/libs/undertaking-custody-api-0.1.0-SNAPSHOT.jar`.

| Module | Holds |
|---|---|
| `custody-core` | The custody rules (identity index, which state is current, eligibility, revisions, working drafts) and the JGit adapter. No Spring. |
| `custody-api` | The Spring Boot deployable: launcher, request guards, HTTP routes, problem mapping. |

## Run

```bash
REPO=/absolute/path/to/a/repository          # its main working tree, or a bare repository
STATE="$REPO/.git/spec-kitty-custody-service"  # the service's own directory; any owner-only directory will do

java -Xmx256m -jar custody-api/build/libs/undertaking-custody-api-0.1.0-SNAPSHOT.jar \
  serve --root "$REPO" --state-dir "$STATE" &
```

The service binds `127.0.0.1` on a port the operating system picks and publishes it, with a random bearer token, in
`$STATE/endpoint.json` (mode 0600). It stops after 30 minutes without a request, on `POST /shutdown`, or on `SIGTERM`.

## A walkthrough

```bash
PORT=$(jq -r .port "$STATE/endpoint.json")
TOKEN=$(jq -r .token "$STATE/endpoint.json")
api() { curl -sS -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:$PORT/api/v1$1" "${@:2}"; }

api /handshake                                   # what is running, and for which repository
api '/undertakings?pageSize=5' | jq '.items[] | {undertakingId, handle, resolution, source}'

ID=<an undertakingId from the list>
api "/undertakings/$ID" | jq '{handle, source, holders: (.holders | length)}'
api "/undertakings/$ID/artefacts" | jq '.artefacts[] | {artefactId, mediaType, size}'
api "/undertakings/$ID/artefacts/content?artefact=spec.md" -D -      # the bytes; provenance in the Custody-* headers

api "/undertakings/$ID/artefacts/revisions?artefact=spec.md" | jq '.items[] | {revision, committedAt, change}'
REV=<a revision from that list>
api "/undertakings/$ID/artefacts/content?artefact=spec.md&revision=$REV"   # the artefact as committed then

api "/undertakings/$ID/workspaces"               # working places that hold it, and their uncommitted drafts
WS=<a workspaceId>
api "/undertakings/$ID/artefacts?workspace=$WS"  # the files as they stand there, drafts marked

api /shutdown -X POST                            # 202; the service removes endpoint.json and exits 0
```

The current material of an undertaking is taken from the branch its own record names as its target, then its Mission
branch, then the repository's default branch, then from history. When none of these settles it, the list shows
`resolution: ambiguous` and the artefact routes answer `409 undertaking_source_ambiguous` with the candidate refs; repeat
the request with `ref=<one of them>`.

## Limits of this increment

Text artefacts only, up to 2 MiB. History follows the selected ref and does not follow renames. A working draft is
compared with the checked-out commit byte for byte (no line-ending conversion, no sparse-checkout awareness). SHA-256
repositories and partial clones are not supported. A hard link in a working tree is served as the regular file it is.
Titles, handles, author names, commit summaries and artefact bytes are repository content: treat them as untrusted. See the design disposition for what is open.

## Licence

EUPL-1.2-or-later. See [`LICENSE`](LICENSE).
