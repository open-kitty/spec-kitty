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

## 0.2.0 (candidate, 30 December 2026)

Alignment with the conventions of the Events and Charter contracts. Breaking for a 0.1.0 consumer.

- **Hypermedia.** Every resource carries `_links` (required), in the shape of Charter's `Link`/`Links`. New API root
  `GET /api/v1`, the one address a client starts from; it links to `undertakings`, `handshake`, `health`, `build` and
  `service-desc`. Relations: page `self`, `next`; undertaking `self`, `artefacts` (when resolved), `workspaces`; holder
  and ambiguous candidate `artefacts`; artefact listing `self`, `undertaking`, `workspaces`; artefact `content`,
  `revisions`; revision page `self`, `next`, `undertaking`, `up`; revision `content`, `artefacts`; workspace listing
  `self`, `undertaking`; workspace `artefacts`; draft `content`. A content answer carries an RFC 8288 `Link` header
  (`up`, and `revisions` for committed material). Handshake and health keep Events' shapes and carry no `_links`.
- **Build identity.** New `GET /api/v1/build` and `build` in the API root: `version`, `commit_sha`, `build_date`.
- **The contract document** is served bundled (every `$ref` inlined) with a strong `ETag`; `If-None-Match` is answered
  304.
- **The revisions route accepts `revision`** (the history as of that commit), so that an artefact's `revisions` link can
  be pinned to its listing's source. This reverses the refusal recorded above; `workspace` is still refused.
- **Closed and described.** Every object is closed and every property described. `Problem` is closed: `code` is a
  closed list, `reason` a closed list, `candidates` is part of `Problem`. The contract now requires keys the service always wrote, null when
  empty: `Source.committedAt`, `Source.ref`, `Artefact.contentHash`, `Artefact.unreadableReason`, `Revision.summary`,
  `Revision.contentHash`, `Revision.size`, `Draft.modifiedAt`, and `title`, `type`, `createdAt` and `source` of an
  undertaking.
- **Statuses.** Every operation documents `400`, `401`, `403`, `500` and, where it reads the repository, `503`.
- **Layout.** The module follows the Events layout: `openapi.yaml` holds the header and the path map; `paths/`,
  `schemas/`, `parameters/`, `responses/`, `headers/`, `examples/`, each with an `_index.yaml`. New
  `schemas/EndpointFile.yaml` for the endpoint file. At least one example per response schema, taken from the service's
  output (two problems that cannot be captured are written by hand and say so).
- LAUNCH.md: `--version`.

## 0.3.0 (candidate, 30 December 2026)

Working drafts become opt-in at launch. Breaking for a 0.2.0 consumer that reads drafts or follows `workspaces`.

- **Committed material only, by default.** A default start reads committed Git objects and opens, lists or stats no
  file of any working tree. `GET /undertakings/{undertakingId}/workspaces` and any request with `workspace` answer
  `403` with the new code `working_drafts_disabled`, and no answer carries a `workspaces` relation or a link with
  `workspace=`. The `workspaces` relation of an undertaking and of an artefact listing is therefore optional.
- **Opt-in.** `serve ... --working-drafts` gives the behaviour of 0.2.0 unchanged. The switch holds for one start; it is
  not recorded in `binding.json`.
- **The API root says which.** New required `capabilities` (`Capabilities`, closed) with the boolean `workingDrafts`.
- **The endpoint file** gained the required boolean `working_drafts`, last, so a launcher can see what it started.
- The revisions route answers `403 working_drafts_disabled` for `workspace` on an instance without working drafts, and
  `400 selector_conflict` on one with them, as before.
- **Which source is current changed again**, after a run on real data: the rule of 0.2.0 asked the recorded target
  branch first, and so answered from a pull-request branch that had been landed by squash and still existed, instead of
  from what the default branch holds now. The values of `Selection` are unchanged; their meaning is in its description.
  The choice is now among the states held by the default branch and by the target and Mission branches the record
  names. A state is dropped when another supersedes it: unchanged since the fork, or (new) present as an exact earlier
  state in the other's history. One state left is current, `default-branch` when the default branch holds it and
  `recorded-branch` otherwise; more than one is `409 undertaking_source_ambiguous` with those as candidates, where
  0.2.0 picked by branch order. Among several refs with the current material, `source.ref` names the default branch
  first, so `/revisions` shows its history.

Changes made after the second review (30 December 2026), still 0.3.0:

- **The current-state rule decides only what all its evidence agrees on.** A state is superseded when some proof says
  so and none says the opposite, over every pair of the commits at which the declared line holds the two states; the
  answer no longer depends on which commit id sorts first. "Unchanged since the fork" holds only when the material at
  every merge base equals the state. More undertakings are answered `409 undertaking_source_ambiguous` than before:
  a merge that was undone, a criss-cross merge.
- **The declared line is narrower.** Remote-tracking branches count only from the default remote (the one remote whose
  `HEAD` names a default branch, or the only remote). When the default branch holds the undertaking, the target and
  Mission branch are read from its copy of the record, so a branch cannot declare itself. Branches of other remotes
  are still holders and can be named with `ref`.
- `Selection`: `supersedes` is described as the provisional selection it is.
- A request the server cannot read (undecodable request target, encoded slash, oversized header) is answered `400`
  as the problem `bad_request` or with an empty body, in place of the server's HTML page.
- With `--working-drafts`, a working file over 2 MiB is not read: it is listed as unreadable (`artefact_too_large`)
  with no content hash, and is a draft when it is new or its size differs from the committed file's.
- LAUNCH.md: `--idle-timeout` has a range (1 to 31536000) and is checked before anything is created; the embedded
  server works in `<state-dir>/server-work/`, removed at the stop; `--working-drafts` is refused (exit 1) on a platform
  without directory handles; JVM options given by whoever starts the process are outside the contract.

Changes made after the landing review (30 December 2026), still 0.3.0:

- **Material that cannot be read is never passed over.** When the default branch, or a branch the undertaking's record
  names, cannot be read, the undertaking is `ambiguous` and its artefact routes answer
  `409 undertaking_source_ambiguous`; `ref` still names a branch that can be read. The same holds for a history that
  cannot be read, where it would have decided. An identity no readable branch holds is `503 content_inaccessible`, not
  `404`, while the default branch cannot be read; `workspaces` answers the same.
- **A default branch that is named and has no commit counts as one that cannot be read**: `refs/remotes/origin/HEAD`, or
  the `HEAD` of a bare repository, names a branch that is gone. A local branch of the old name does not stand in for it:
  that is what a default branch renamed at the remote leaves behind. `git remote set-head origin --auto`, or
  `git symbolic-ref HEAD <branch>` in a bare repository, corrects it. A bare repository with no branch at all is
  empty. A damaged ref, and a symbolic one that names nothing, are branches that cannot be read too.
- **A record that is there and cannot be understood** (no JSON, or over 2 MiB) is not "no undertaking". Its branch counts
  as one that cannot be read for the undertaking another branch holds in that directory, and no other. A record that
  names no identity still is no undertaking.
- **The listing says what it could not read.** New required `UndertakingPage.incompleteRefs`: the refs that could not be
  read in full, empty when nothing is missing.
- A branch that is a symbolic ref is a branch, with the tip of the one it names. It was left out, also as default branch.
- **An identity two directories of one commit claim** is refused in the same way, also when `ref` or `revision` names
  that commit. Before, the first directory by name was served. When neither the default branch nor a recorded one holds
  the undertaking, every holder counts, so one such branch, or one with a record that cannot be understood, is enough. Its `Holder` has no `artefacts` link.
- `candidates` can hold one branch or none: only branches that would answer are listed.
- `revision` answers `503 content_inaccessible`, not `404`, when no branch is seen to reach the commit and part of the
  history cannot be read, and when a branch names a commit whose object is missing. Any other commit that is not in the
  repository is `404`. `ref` answers `503` for a branch that cannot be read, whoever else holds the undertaking. One damaged branch no longer hides the revisions the others reach.
- A `Revision` has no `artefacts` and no `content` link when that commit does not hold the undertaking, as before the
  directory recorded its identity. Those links answered `404`.
- An undertaking with more than 50,000 entries, or more than 8 million characters of paths, is not listed
  (`503 content_inaccessible`). A Mission Type definition that cannot be read gives `kind: null`, not `500`.

## 0.4.0 (candidate, 31 December 2026)

The service answers by handle. It is the first responsibility named for transfer from Core's Python
(`docs/next-extractions.md`, step 2); no caller in Core uses it yet.

- `GET /undertakings` gained the query parameter `handle`: the answer holds only the undertakings that answer to that
  text. The levels are those of Core's resolver, asked in its order: a full identity, the start of an identity (8 to 25
  characters), a name, a name without its number or its own identity part, the number. The first level that names an
  undertaking decides. A text shaped like an identity or the start of one is never read as a name.
- A name is the handle an undertaking's record gives it or the name of the directory that holds it. Core's resolver
  reads the directory's name only; the two differ for a directory numbered or renamed without its record.
- Where the levels leave Core's: Core reads only 8 characters of `0-9A-Z` as the start of an identity, so a name of 9 to
  25 such characters is found by Core and not here; and Core refuses several matches, where this answers with all.
- New required `UndertakingPage.handle`: null when no handle was asked, otherwise `{given, matchedBy}` (`HandleAnswer`,
  `MatchLevel`). **A consumer that validates answers strictly must accept the new member.**
- Several items mean the handle is ambiguous, none that nobody answers to it. The service never chooses. Both are `200`:
  the question was understood. A full identity no readable branch holds is an empty answer here, where
  `GET /undertakings/{undertakingId}` answers `404`.
- An undertaking answers to the names of every state a readable branch holds, not only to that of its current source,
  so a renamed undertaking is found by both names until the old state is gone.
- The API root gained the templated relation `undertakings-by-handle` (`/api/v1/undertakings{?handle}`).
- A `handle` that is empty, longer than 128 characters or holds a control character is `400 parameter_invalid`.

## 0.5.0 (candidate, 1 January 2027)

The service answers what an undertaking's recorded definition expects it to hold. Additive: no answer of 0.4.0 lost a
member or changed a meaning.

- New operation `GET /undertakings/{undertakingId}/expectations` (`listExpectations`), with the selectors `ref` and
  `revision`; `workspace` is refused as on the revisions route. It answers `ExpectationListing`: the `definition` the
  undertaking recorded (`DefinitionRecord`: `id`, `artefactId`, `provenance`, relation `content`) and its
  `expectations` (`Expectation`), one per artefact declaration of that definition, in its order: `key`, `class`,
  `pathPattern`, `blocking`, `step`, `direction`, `template`, `held`, `heldTruncated`, relation `template`.
- Bounds: at most the first 512 declarations are listed, and one whose `key` or `pathPattern` is longer than 256
  characters is left out.
- The definition is read from the undertaking's own material at the source, and from nowhere else. An undertaking
  that recorded none, more than one, one that cannot be understood or one over 2 MiB is answered `definition: null` with no
  expectations, `200`. At a `revision` the answer is what was recorded then.
- `DefinitionProvenance` (`source`, `activation`, `revision`, `governanceFingerprint`, `sourceFingerprint`, `pack`,
  `lifecyclePack`, `sha256`) is as recorded, not verified by this service.
- `pathPattern` is read relative to the undertaking, as an `artefactId` is. `held` names at most 200 artefacts.
  The service does not say whether an expectation is met.
- `Artefact.kind` is unchanged: the `key` of the first expectation whose pattern names the artefact.
- New relation `expectations` on an undertaking (when its source is resolved) and on a committed artefact listing
  (at the source asked for). **A consumer that validates answers strictly must tolerate the new relation in `_links`
  and the new operation in the contract document.** `Links` already requires a client to tolerate a relation it does
  not know.
- The examples `ArtefactListing.committed`, `UndertakingDetail.resolved`, `UndertakingPage.first` and
  `UndertakingPage.by-handle` gained the new relation by hand.

## 0.6.0 (candidate, 2027-01-01)

The service records a revision, when its launcher opts in. Every read operation of 0.5.0 answers as it did, but for
the two required members and the one relation named below.

- New operation `POST /undertakings/{undertakingId}/revisions` (`recordRevision`): one Git commit on the local branch
  `ref` names, whose parent is `expectedRevision`, by compare-and-swap on the branch's tip. Request `RevisionRequest`
  (`ref`, `expectedRevision`, `message`, optional `body`, `author`, optional `workspace`, optional `onDraft`
  (`refuse`, the default, or `leave`), `changes` of `ArtefactChange`: `artefact` with `content` or
  `fromWorkspace: true`). Answer `201` `RevisionReceipt` (`revision`,
  `previousRevision`, `committedAt`, `artefacts` of `RecordedArtefact` with `change` `added`, `modified` or
  `unchanged`, `workingPlaces` of `WorkingPlaceOutcome` with `outcome` `updated`, `unchanged`, `left_as_draft`,
  `not_checked_out` or `not_updated`) and a `Location` header. The request body is validated strictly: an unknown
  member, a member given twice and a second document are refused.
- New problem codes: `request_invalid` (400), `request_too_large` (413), `writes_disabled`, `ref_protected`,
  `ref_not_writable`, `artefact_not_writable` (403), `revision_conflict`, `nothing_to_record`, `working_place_busy`,
  `workspace_not_on_ref`, `draft_conflict`, `store_busy` (409), `too_many_writes` (429, a status no other operation
  answers). **A consumer that validates `Problem.code` against the closed list must accept them.**
- `Problem` gained the optional `currentRevision` (with `revision_conflict`: the branch's tip when the write was
  refused) and the optional `drafts` (with `draft_conflict`: each working place with the artefacts it holds a draft
  of), and `reason` gained `undertaking_record`, `recorded_definition`, `lane_record` and `short_name_alias` (with
  `artefact_not_writable`).
- New required `Capabilities.writes` in the API root, and new required `writes` in the endpoint file, after
  `working_drafts`. **A consumer that validates either strictly must accept the new member.**
- New relation `record-revision` on an undertaking and on an artefact listing, only when the instance records
  revisions and the answer was read from a local branch it may write. It is the one link of the contract that is
  posted to, not followed with GET; `Link` says so.
- LAUNCH.md: `--writes`, `--write-default-branch`, `--protected-ref <ref>` (repeatable), and a section "Writes": what
  is written, who may write (one token, no authorisation per actor, an asserted author), that no Git hook is run,
  what a crash leaves, and the platforms on which working files are brought along.
- Changed after the review of the candidate (1 January 2027), before any release:
  - **A working place's draft refuses the write.** A working file or staged entry of a changed artefact that is
    neither the previous content nor the new one is answered 409 `draft_conflict` before the branch moves, unless the
    request says `onDraft: leave`. Before, such a file was always left (`left_as_draft`), and committing in that
    working place afterwards silently put it over the recorded revision.
  - **A checkout that converts line endings is clean.** A working file that is the previous content with CR LF line
    endings is `updated` and written with CR LF, not left as a draft.
  - **Protection fails closed.** An instance that protects the default branch and cannot tell which branch that is
    (no remote, a remote without `HEAD`) refuses every write with 403 `ref_protected` and offers no `record-revision`
    relation. `--write-default-branch` now means that the launcher names everything that is protected. No
    `record-revision` relation is offered from a branch that is another name for a branch.
  - `store_busy` instead of `revision_conflict` (with `currentRevision` equal to `expectedRevision`) or
    `content_inaccessible` when the branch could not be locked or written. `working_place_busy` also while a merge,
    cherry-pick, revert, bisect or rebase is under way, and, on a platform that writes no working file, for a branch a
    working place has checked out (before: a 201 with every file `not_updated`).
  - `artefact_invalid` for a new name longer than 255 bytes of UTF-8 or that is an existing name of its folder but for
    case or Unicode composition. Names a rule protects are protected under every spelling that folds to them (NFKC and
    case): on writes, and for credential-like names and Events' records on reads too, where a file under such a
    spelling is no longer listed or served.
  - `message`, `author.name` and `author.email` hold no formatting or line-separating character (U+2028, U+2029, the
    zero-width and direction controls); a parameter in the path of the address is refused as a query is
    (`parameter_invalid`).
  - `Expectation.heldTruncated` and a null `Artefact.kind` also say that the answer's matching budget (50 000 000
    comparison steps) was spent. Before, a definition with hundreds of costly patterns made these two answers never
    arrive.
- Not in this version: deleting or renaming an artefact, an idempotency key, a compare-and-swap narrower than the
  branch's tip.
- The examples `RevisionRequest.inline`, `RevisionRequest.from-workspace`, `RevisionReceipt.recorded`,
  `Problem.revision-conflict`, `Problem.draft-conflict` and `Problem.store-busy` are the service's requests and
  answers on a scratch repository; `ApiRoot.root` gained `writes` by hand, and `Problem.too-many-writes` is written by
  hand from the service's text.
