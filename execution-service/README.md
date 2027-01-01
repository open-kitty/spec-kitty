# spec-kitty-execution

The execution domain's service(s) for Spec Kitty. The first increment is one capability: **read-only undertaking
custody**, served by `undertaking-custody-api`.

It answers, over a published HTTP contract and independently of any checkout or working directory:

- which undertakings (today: Missions, by `mission_id`) a repository holds, on any local or remote-tracking branch;
- which authored artefacts an undertaking holds, and their content, now or at an identified revision;
- the revisions of an artefact;
- what the definition an undertaking recorded expects it to hold: each declared artefact, the step that declares it,
  the recorded template it names and the artefacts that are there, with the definition's recorded provenance;
- for every answer, where it came from: the ref, the commit, and whether it is committed material or a working draft.

By default it reads committed Git objects only and opens no file of any working tree. Uncommitted drafts are served
only by an instance started with `--working-drafts`.

It writes nothing to the repository, executes nothing, and serves no status and no governance: those are Events' and
Charter's.

**Status: candidate.** The contract is version 0.5.0 and may change before 1.0.0. Nothing here is released.

- What is built and why: [`docs/design-disposition.md`](docs/design-disposition.md)
- The HTTP contract: [`contracts/undertaking-custody/openapi.yaml`](contracts/undertaking-custody/openapi.yaml) (the
  header and the path map; one file per path, schema, parameter, response, header and example beside it)
- The process contract: [`contracts/undertaking-custody/LAUNCH.md`](contracts/undertaking-custody/LAUNCH.md)
- Contract changes: [`contracts/undertaking-custody/CHANGELOG.md`](contracts/undertaking-custody/CHANGELOG.md)

## Build

A JDK 25. `git` is used when present, to stamp the commit into the jar; without it the build says `unknown`. No `git`
binary is needed at run time.

```bash
./gradlew build
./gradlew build -Pcustody.javaVersion=27    # with another JDK (25 or later); the bytecode stays Java 25
./gradlew build -Pcustody.version=0.1.0     # a release build: undertaking-custody-api-0.1.0.jar
```

The build writes one dereferenced contract document from the contract module, compiles for Java 25, runs the tests and
writes `custody-api/build/libs/undertaking-custody-api-0.1.0-SNAPSHOT.jar`. `java -jar <jar> --version` says which
build it is. The version is `0.1.0-SNAPSHOT` unless `-Pcustody.version` names another; the jar's name, `--version`,
`GET /api/v1/build` and the handshake's `serviceVersion` all say that version. The contract has its own version
(`info.version`), which the endpoint file reports.

Dependencies are verified against `gradle/verification-metadata.xml` (sha256). After changing a dependency, regenerate
it with `./gradlew --write-verification-metadata sha256 build`; it is never edited by hand. With `SOURCE_DATE_EPOCH`
set, the jar is reproducible byte for byte.

| Directory | Holds |
|---|---|
| `contracts/undertaking-custody` | The contract module, in the layout of the Events contracts. |
| `custody-core` | `org.openkitty.custody`: `domain` (answers, the current-state rule, eligibility), `application` (use cases and ports), `adapter/out/git` (JGit), `adapter/out/mission` (where a Mission keeps its files), `adapter/out/workingtree`. No Spring. |
| `custody-api` | The Spring Boot deployable: `adapter/in/http`, `launch`, `config`. |
| `buildSrc` | The task that bundles the contract. |

Everything is relative to this directory; it can be moved into another repository as it is.

## Run

```bash
REPO=/absolute/path/to/a/repository          # its main working tree, or a bare repository
STATE="$REPO/.git/spec-kitty-custody-service"  # the service's own directory; any owner-only directory will do

java -Xmx256m -jar custody-api/build/libs/undertaking-custody-api-0.1.0-SNAPSHOT.jar \
  serve --root "$REPO" --state-dir "$STATE" &
```

The service binds `127.0.0.1` on a port the operating system picks and publishes it, with a random bearer token, in
`$STATE/endpoint.json` (mode 0600). It stops after 30 minutes without a request, on `POST /shutdown`, or on `SIGTERM`.

Add `--working-drafts` to also list working places and serve uncommitted drafts. Without it the service answers
`403 working_drafts_disabled` to any request for them and links to none; the API root says which it is
(`capabilities.workingDrafts`).

## A walkthrough

A client knows one address, the API root, and follows the links of each answer. It never builds a URL.

```bash
PORT=$(jq -r .port "$STATE/endpoint.json")
TOKEN=$(jq -r .token "$STATE/endpoint.json")
follow() { curl -sS -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:$PORT$1" "${@:2}"; }   # $1 is a link's href

follow /api/v1 | jq '{build, capabilities, links: (._links | keys)}'   # the root: which build, what it serves, where to go
LIST=$(follow /api/v1 | jq -r '._links.undertakings.href')
follow "$LIST" | jq '.items[] | {handle, resolution, self: ._links.self.href}'

# Someone holds a name, not an identity: the root's template says how to ask (expand it, RFC 6570).
BY_HANDLE=$(follow /api/v1 | jq -r '._links["undertakings-by-handle"].href')    # /api/v1/undertakings{?handle}
follow "${BY_HANDLE%\{*}?handle=ledger-repair" | jq '{handle, found: [.items[] | {undertakingId, handle}]}'
# handle.matchedBy says how the text was read; several items mean it is ambiguous, none that nobody answers to it.

ONE=<the self link of an undertaking>
follow "$ONE" | jq '{handle, source, holders: (.holders | length), links: ._links}'
ARTEFACTS=$(follow "$ONE" | jq -r '._links.artefacts.href')
follow "$ARTEFACTS" | jq '.artefacts[] | {artefactId, kind, content: ._links.content.href, revisions: ._links.revisions.href}'

EXPECTED=$(follow "$ONE" | jq -r '._links.expectations.href')
follow "$EXPECTED" | jq '.definition | {id, provenance}'       # the definition the undertaking recorded; null when none
follow "$EXPECTED" | jq '.expectations[] | {step, direction, key, pathPattern, held, template: ._links.template.href}'

follow <a content link> -D -                 # the bytes; provenance in the Custody-* headers, links in the Link header
follow <a revisions link> | jq '.items[] | {revision, committedAt, change, content: ._links.content.href}'
follow <the content link of an older revision>                  # the artefact as committed then

# Only on an instance started with --working-drafts (otherwise there is no such link):
WORKSPACES=$(follow "$ONE" | jq -r '._links.workspaces.href')
follow "$WORKSPACES" | jq '.workspaces[] | {workspaceId, drafts, artefacts: ._links.artefacts.href}'   # uncommitted drafts

follow /api/v1/shutdown -X POST              # 202; the service removes endpoint.json and exits 0
```

The current material of an undertaking is chosen among what the repository's default branch and the target and Mission
branches its own record names hold: the state that the others are an earlier form of (unchanged since they forked, or
landed by squash and changed since). When that does not single one out, the service does not guess: the list shows
`resolution: ambiguous` and the artefact and expectations routes answer `409 undertaking_source_ambiguous`; each holder of the
undertaking, and each candidate of the refusal, links to the artefacts as that branch holds them.

## Routes

Listed so that a link can be recognised; a client follows links and builds none. All are `GET` under `/api/v1`, but
the stop.

| Route | Answers |
|---|---|
| `/` | The API root: the build, what the instance serves, and the links to start from. |
| `/undertakings` (`?handle=`) | The undertakings, paged; with a handle, those that answer to it. |
| `/undertakings/{undertakingId}` | One undertaking and every branch that holds it. |
| `/undertakings/{undertakingId}/artefacts` | Its artefacts at the current source, a `ref`, a `revision` or a `workspace`. |
| `/undertakings/{undertakingId}/artefacts/content` | One artefact's bytes. |
| `/undertakings/{undertakingId}/artefacts/revisions` | The commits that changed one artefact. |
| `/undertakings/{undertakingId}/expectations` | What its recorded definition expects it to hold, at the current source, a `ref` or a `revision`. |
| `/undertakings/{undertakingId}/workspaces` | Its working places and drafts (`--working-drafts` only). |
| `/handshake`, `/health`, `/build`, `/openapi.yaml`, `POST /shutdown` | The service itself. |

## Limits of this increment

Text artefacts only, up to 2 MiB. Expectations are passed through from the definition the undertaking recorded: the
service does not say whether an expectation is met, on which branch an artefact belongs, or what a live definition
would say. History follows the selected ref and does not follow renames. SHA-256 repositories
and partial clones are not supported. A revision is retrievable while a branch or remote-tracking branch reaches it;
the service keeps nothing of its own. With `--working-drafts`: a draft is compared with the checked-out commit byte
for byte (no line-ending conversion, no sparse-checkout awareness), a hard link in a working tree is served as the
regular file it is, and a read may meet a file mid-write.
Titles, handles, author names, commit summaries and artefact bytes are repository content: treat them as untrusted. See the design disposition for what is open.

## Licence

EUPL-1.2-or-later. This project carries no licence file of its own: it lives inside the spec-kitty repository, whose
root `LICENSE` (the EUPL-1.2 text) covers it.
