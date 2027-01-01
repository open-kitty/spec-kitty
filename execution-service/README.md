# spec-kitty-execution

The execution domain's service(s) for Spec Kitty. It holds one capability: **undertaking custody**, served by
`undertaking-custody-api`. It is read-only unless its launcher opts in to writes.

It answers, over a published HTTP contract and independently of any checkout or working directory:

- which undertakings (today: Missions, by `mission_id`) a repository holds, on any local or remote-tracking branch;
- which authored artefacts an undertaking holds, and their content, now or at an identified revision;
- the revisions of an artefact;
- what the definition an undertaking recorded expects it to hold: each declared artefact, the step that declares it,
  the recorded template it names and the artefacts that are there, with the definition's recorded provenance;
- for every answer, where it came from: the ref, the commit, and whether it is committed material or a working draft.

By default it reads committed Git objects only and opens no file of any working tree. Uncommitted drafts are served
only by an instance started with `--working-drafts`. An instance started with `--writes` opens files of a working tree
also without that switch: those of the changed artefacts, where the branch of a write is checked out.

Started as it is by default it writes nothing: no file, no ref, no lock and no object in the repository, and nothing in
any working tree. Started with `--writes`, it also records a revision of an undertaking's artefacts as one commit on a
local branch the consumer names, by compare-and-swap on the revision the consumer read (see "Recording a revision").

It executes nothing, and serves no status and no governance: those are Events' and Charter's.

**Status: candidate.** The contract is version 0.6.0 and may change before 1.0.0. Releases are on the `custody-v*` tags; the first is `custody-v0.6.0`.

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

Add `--writes` to also record revisions. Without it the service answers `403 writes_disabled` to the one operation that
writes and links to it nowhere; the API root says which it is (`capabilities.writes`). With it, the repository's default
branch is protected and `--protected-ref refs/heads/<name>` protects more branches. The default branch is the one the
remote's `HEAD` names; **where nothing says which it is (no remote, or a remote without `refs/remotes/<remote>/HEAD`)
every write is refused `403 ref_protected`**, until `git remote set-head origin --auto` makes it known or the service is
started with `--write-default-branch`, which protects nothing by default and leaves it to `--protected-ref` to name
what is.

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

## Recording a revision

Only on an instance started with `--writes`. The consumer reads a listing, and posts to its `record-revision` link,
which is there only when the listing was read from a local branch the instance may write.

```bash
LISTING=$(follow "$ARTEFACTS")                                   # the current source, or a branch: ?ref=refs/heads/...
RECORD=$(jq -r '._links["record-revision"].href' <<<"$LISTING")  # null: no revision can be recorded there
jq -n --argjson at "$(jq .source <<<"$LISTING")" '{
  ref: $at.ref, expectedRevision: $at.revision,
  message: "plan: record the first plan",
  author: {name: "A Performer", email: "performer@example.invalid"},
  changes: [{artefact: "plan.md", content: "# Plan\n"}]
}' | follow "$RECORD" -X POST -H "Content-Type: application/json" --data-binary @- \
   | jq '{revision, artefacts: [.artefacts[] | {artefactId, change}], workingPlaces}'
```

- **`201`**: the branch is at `revision`, one commit on top of `expectedRevision`. Each working place that has the branch
  checked out is listed with what became of each file: `updated` (it was clean and holds the new content; a file whose
  line endings a checkout converted to CR LF is clean and gets CR LF), `unchanged` (it already held it),
  `left_as_draft` (a draft that was knowingly left, see below), `not_checked_out`, `not_updated`.
- **`409 draft_conflict`**: a working place that has the branch checked out holds a draft of an artefact the revision
  changes (a working file or a staged entry that is neither the previous content nor the new). Nothing was written;
  `drafts` names the working places and artefacts. Publish the draft (`fromWorkspace`), or send the request again with
  `"onDraft": "leave"`. After `leave`, a `git commit -a` in that working place puts the draft over what was recorded.
- **`409 store_busy`**: the branch is where it was expected and could not be locked or written. Send it again.
  **`409 working_place_busy`**: a working place could not follow. Some working place of the repository has its index
  locked; or one on the branch has a merge, cherry-pick, revert, bisect or rebase under way, an index the service cannot
  read, or a folder it cannot write in.
- **`409 revision_conflict`**: the branch moved since it was read; `currentRevision` says where it is. Nothing was
  written. Read again and decide anew; the service never rebases or retries. A request sent again after a lost answer
  ends here too: there is no idempotency key.
- **`403`** `writes_disabled`, `ref_protected`, `ref_not_writable` (a remote-tracking branch), `artefact_refused`,
  `artefact_not_writable` (`meta.json`, `lanes.json`, Windows 8.3 alias names and everything under `mission-type/`: establishing an undertaking and its
  definition is its creator's act, not an artefact edit).
- A change with `fromWorkspace: true` instead of `content`, in a request that names a `workspace`, records the working
  draft of that working place as it is (on an instance that also has `--working-drafts`); afterwards the file is no draft.

Who may write: whoever holds the token. There is no authorisation per actor, and the `author` is asserted by the caller
and recorded as given, with a `Recorded-By: undertaking-custody-api <version>` trailer. See
[`LAUNCH.md`](contracts/undertaking-custody/LAUNCH.md), "Writes".

The current material of an undertaking is chosen among what the repository's default branch and the target and Mission
branches its own record names hold: the state that the others are an earlier form of (unchanged since they forked, or
landed by squash and changed since). When that does not single one out, the service does not guess: the list shows
`resolution: ambiguous` and the artefact and expectations routes answer `409 undertaking_source_ambiguous`; each holder of the
undertaking, and each candidate of the refusal, links to the artefacts as that branch holds them.

## Routes

Listed so that a link can be recognised; a client follows links and builds none. All are `GET` under `/api/v1`, but
the stop and the one that records a revision.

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
| `POST /undertakings/{undertakingId}/revisions` | Records one revision of its artefacts on a local branch (`--writes` only). |
| `/handshake`, `/health`, `/build`, `/openapi.yaml`, `POST /shutdown` | The service itself. |

## Limits of this increment

Text artefacts only, up to 2 MiB. Expectations are passed through from the definition the undertaking recorded: the
service does not say whether an expectation is met, on which branch an artefact belongs, or what a live definition
would say. History follows the selected ref and does not follow renames. SHA-256 repositories
and partial clones are not supported. A revision is retrievable while a branch or remote-tracking branch reaches it;
the service keeps nothing of its own. With `--working-drafts`: a draft is compared with the checked-out commit byte
for byte (no line-ending conversion, no sparse-checkout awareness), a hard link in a working tree is served as the
regular file it is, and a read may meet a file mid-write.
With `--writes`: an artefact is written whole (no deletion, no rename, no patch), as UTF-8 text up to 2 MiB, at most 64 in
a request of at most 8 MiB; the compare-and-swap is on the branch's tip, so any commit on the branch in between is a
conflict, also one that touched other files; no Git hook is run, nothing is signed and nothing is pushed; no line ending
is converted on the way into the repository, and in a working place only the CR LF of `core.autocrlf` is recognised;
branch protection is what the launcher said at start, by exact name, and where the default branch cannot be told nothing
is written unless the launcher opened it; a new name is refused when it is another spelling (case, Unicode composition)
of an existing one or longer than 255 bytes; at most two requests are received at once; the author is asserted, not
verified. Matching artefacts against a definition's patterns stops at a budget of 50 000 000 steps for one answer and
then says so (`heldTruncated`, a null `kind`).
Titles, handles, author names, commit summaries and artefact bytes are repository content: treat them as untrusted. See the design disposition for what is open.

## Licence

EUPL-1.2-or-later. This project carries no licence file of its own: it lives inside the spec-kitty repository, whose
root `LICENSE` (the EUPL-1.2 text) covers it.
