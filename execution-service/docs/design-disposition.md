---
title: "Undertaking custody, first increment: design disposition"
description: "What the first increment of the execution service is, the decisions taken to build it, and what stays open."
doc_status: draft
updated: 2026-12-30
type: Explanation
audience: maintainers of Core, Events and Charter; consumers who evaluate the candidate contract
---

# Undertaking custody, first increment: design disposition

**Standing.** A dispatcher's design disposition for an authorised implementation
(the Architect's commission "Execution Service: First Light", 30 December 2026).
It records ordinary engineering decisions and names the consequential ones that
are escalated. It is not accepted architecture; Wayfinder holds that
([candidate design](https://github.com/open-kitty/wayfinder/blob/main/docs/design/execution-domain-and-undertaking-custody.md),
[wayfinder#180](https://github.com/open-kitty/wayfinder/issues/180)).

## What is built

One capability of the execution domain: **read-only undertaking custody**. A
resident loopback service that answers, over a published HTTP contract:

1. which undertakings a repository holds, by identity;
2. which authored artefacts an undertaking holds;
3. the content of one artefact, now or at an identified revision;
4. the revisions of one artefact;
5. for every answer: the source, the revision and whether the material is
   committed or a working draft.

It decides no progression, holds no governance, and records no facts. Status and
history stay with Events; definitions and governance stay with Charter.

The consumer evidence is Ocelle Studio's
([spec-kitty-events#455](https://github.com/open-kitty/spec-kitty-events/issues/455),
[discussion #20](https://github.com/orgs/open-kitty/discussions/20)).

## Decisions

Each is reversible at the cost stated. "Escalated" marks a choice the commission
reserves for the Architect; the build does not wait for it.

| | Decision | Grounds | Cost of reversal |
|---|---|---|---|
| D1 | **JVM (Java 25), Gradle, Spring Boot**, the stack of the Events services (ES-1). | The consumer asks for a jar that runs on macOS. Events and Charter are JVM services with a working launch contract, release line and CI conventions. The custody rules have no Python implementation worth keeping: Core finds Missions by walking a checkout, which is the defect. It follows the conventions those services follow: Events' contract module layout and conformance checks, Charter's REST-HATEOAS pattern (D15), hexagonal packages pinned by one ArchUnit test (D14), Open Packs `java-conventions`, build identity per Open Packs DIRECTIVE_055, and the supply-chain precedent of `acceptance-jvm` in Core's repository (a declared Java 25 toolchain, `gradle/verification-metadata.xml`, reproducible archives). | The domain module is framework-free; the HTTP adapter is thin. |
| D2 | **Ships inside the spec-kitty (Core) repository for now** (Operator, 30 December 2026). The dispatcher makes the move; until then the work continues in the local repository `spec-kitty-execution`, kept relocatable under one directory: no absolute path, and nothing assumes that the Gradle root is the repository root. | The Operator's decision. History: the first disposition proposed a repository of its own and escalated it (ES-2), on the grounds that the service must not depend on Core's CLI package, needs its own release line and pinnable contract, and that a directory in Core's repository ties a Java build and release to Core's Python release line during the 4.0.0 cutover. Those grounds stand as costs of the present placement, not as a decision. | The directory moves out with its history when a repository of its own is wanted. |
| D3 | **One deployable for now**, `undertaking-custody-api`, started per repository by whoever needs it (ES-3). Whether custody later shares a process with execution is not decided here. | The first increment is custody only. The contract module is named for the capability, not the process, so the routes can move into a wider service unchanged. | None for consumers who pin the contract. |
| D4 | **Git is the custody store; JGit reads it.** No second store, no migration, no `git` binary needed. A `MaterialStore` port leaves room for a separate tracking location (wayfinder#164). | The commission: use the existing Git-backed arrangement. JGit reads the object database and refs of the common git directory, so no checkout is needed. | Replace the adapter behind the port. |
| D5 | **The launch contract is Events' `service-launch`, mirrored**: `serve --root --state-dir [--idle-timeout]`, loopback only, random port, `endpoint.json` with a bearer token, `/handshake`, `/health`, `/shutdown`, Host/Origin guard, idle timeout, the same exit codes. No `--storage-dir`: the repository is the store. | Ocelle Studio asks for the same token, handshake and health checks as Mission Status. Core's launcher already speaks this contract. | — |
| D6 | **The launcher code is re-implemented here, not shared.** Follow-up: ask Events to publish `service/launcher` as a library (bears on wayfinder#165). | The library is not published. Copying one small module is cheaper today than a release dependency; it is duplication and is recorded as such. | Replace with the published library. |
| D7 | **Identity is `mission_id`**, read from the committed `meta.json` of each `kitty-specs/<dir>/`, across all local and remote-tracking branches (ES-5). The route says `undertakings`; the answer says `arrangement: mission`. | The Architect's answer to Q2: the Undertaking's own identity; `mission_id` is today's addressing identifier. The index is built from refs, never from a working tree or the directory a caller stands in. | Another arrangement adds another index adapter. |
| D8 | **Revision = Git commit id. Content identity = SHA-256 of the bytes** (ES-4). | Both are verifiable by the consumer and need no new record. | — |
| D9 | **Which state is current: the recorded target branch, then the recorded Mission branch, then the default branch, then the state a trivial three-way merge would keep, else refused.** Revised 30 December 2026 after review; see below. | Hundreds of branches carry a stale copy of a finished Mission, and a squash-landed Mission leaves a Mission branch that history cannot order against its target. The record names where the Mission lands; that is asked first. The first version asked history first and let an unrelated branch that edited the material win. | The rule is one class. |
| D10 | **Refs are read again on every request; only content-addressed data is cached** (ES-6). | Agents move branches and edit files directly. A commit, tree or blob never changes, so caching by object id cannot serve stale material. | — |
| D11 | **Working drafts are served only on request and marked.** The default answer is committed material. | The commission asks for the distinction; the local assessment proposed exactly this. | — |
| D12 | **Text only, capped at 2 MiB, bytes with a media type.** | #455 asked for decoded text, the later requirements for bytes; UTF-8 bytes with a media type serve both. | Raise the cap or add types. |
| D13 | **An ineligible artefact is refused with its reason, not answered as absent** (Wayfinder Q8, open). | "Never a guess." A consumer shows a better message for "refused: credential name" than for "not found". The names refused are ones the listing already withholds. | One status code. |
| D14 | **Hexagonal packages under `org.openkitty.custody`** (Operator, 30 December 2026: the root package stays `org.openkitty`): `domain` (the answers, the current-state rule, eligibility), `application` (the use cases, `port/in`, `port/out`), `adapter/out/git` (JGit), `adapter/out/mission` (the only code that knows where a Mission keeps its files), `adapter/out/workingtree`, `adapter/in/http`, `launch`, `config`. One ArchUnit test pins it. | The Events services' structure. The rules pinned are the ones whose breach would cost something: a domain that needs a framework, a second place that knows Core's directory layout, transport shapes in the domain. | Packages are names; the two Gradle modules already keep the domain free of Spring at compile time. |
| D15 | **The API is REST with hypermedia (HATEOAS)** (Operator, 30 December 2026), in the pattern of Charter's ADR-0007: one `Link`/`Links` component, `_links` on every resource, an API root at `GET /api/v1`, and RFC 8288 `Link` headers on the raw content answers. A consumer follows links and builds no URL. | One pattern across the services. A consumer no longer needs to know which selector pins a listing to its source; the links carry it. | The link relations are contract; removing one is a breaking change. |

### What "current" means (D9)

An undertaking's material may be present on many refs: its Mission branch, lane
branches, the target branch after landing, and every branch forked since.

1. **Holders** are the local branches and remote-tracking branches whose tip
   holds the undertaking. Holders with the same content are one **state**.
2. One state: it is current (`only`).
3. **Recorded target.** The states held by the branch their own `meta.json`
   records as `target_branch` (`refs/heads/<name>` or
   `refs/remotes/*/<name>`). If any state qualifies, the choice is among those
   states only (`recorded-branch`).
4. Else **recorded Mission branch**: the same with `mission_branch`
   (`recorded-branch`).
5. Else **default branch**: the states held by the repository's default
   branch, which is the branch `refs/remotes/<remote>/HEAD` points at, as a
   local branch or that remote's; in a bare repository, the branch `HEAD`
   points at. A repository that names none skips this step
   (`default-branch`).
6. Else **supersession** over all states (`supersedes`): a state is superseded
   when, at a merge base of one of its holders and a holder of another state,
   the material equals the first state. That branch did not change the
   material since it forked; the other did.
7. Otherwise the service refuses with `undertaking_source_ambiguous` and lists
   the candidate refs; the consumer names one with `ref=`.

In steps 3 to 5, when the qualifying refs hold more than one state (a local
branch and its remote-tracking branch that differ, for example), supersession
is applied among those states only. One left: it is current, with that step's
selection. Otherwise the answer is ambiguous, with those states as candidates.

The landed place comes first because a Mission that was squash-landed leaves
its Mission branch behind with content the target never saw as a commit;
history alone cannot tell which of the two is newer, and an unrelated branch
that edited the material must not win over the recorded target.

Supersession does not depend on branch names. Holders are tried by distinct tip
commit, the step's own refs first and then in commit-id order, until one pair
proves supersession or all are tried, within 64 merge-base computations for
one resolution, divided evenly among the pairs of states. A pair that runs out
is not superseded, so the answer errs towards ambiguous.

When several refs hold the current state, the answer names the recorded target
branch if it is among them, then the recorded Mission branch, then the default
branch, then a local branch before a remote-tracking one, by name. The material
is the same on each.

Every answer says which ref and commit it came from and which rule selected it
(`only`, `recorded-branch`, `default-branch`, `supersedes`, `requested`).

### Eligibility

An artefact is listed when it is **held** (a regular file of the undertaking's
directory at that revision), **safe** (no dot segment, no symbolic link, no
submodule, no credential-like name) and **not Events' record** (the archived
`status.events.jsonl`, `status.json`, `mission-events.jsonl`). `kind` comes from
the Mission's recorded definition when it declares the artefact, and is `null`
otherwise; the service keeps no list of file kinds of its own.

## What is not built

Remote mutation, publication, execution endpoints, a store of its own, a CLI
verb in Core, authentication beyond the loopback token, Governed Operation
records (Wayfinder Q9).

## Open, disclosed

- **Release and pinning inside Core's repository** (D2): how the jar is built, released and pinned there is the dispatcher's, at the move. The Gradle wrapper is kept for now; `acceptance-jvm` uses a sha256-pinned Gradle distribution and commits no wrapper jar.
- **Handshake and health carry no `_links`**, so that one reader parses them for every service; they have Events' shapes.
- **`endpoint.json` has no `storage_dir`**, which Events' schema requires. A
  strict reader shared with Mission Status would reject it. For Ocelle Studio.
- **No per-artefact "last changed" revision in the listing.** The listing
  carries the revision the answer was read at; an artefact's own history is
  `/revisions`. Computing it for every file of every listing is a history walk.
  For Ocelle Studio: is it needed in the list?
- **History does not follow renames**, and follows the selected ref only.
- **Tying a review to a revision** needs an Events fact that names a commit
  (`lane_head` on approval is one); the service does not join them.
- **SHA-256 Git repositories and partial clones**: JGit reads neither fully;
  a missing object is answered `content_inaccessible`.
- **Hard links in a working tree are served.** A working file is refused when
  it is a symbolic link or lies behind one; a hard link to a file outside the
  repository is indistinguishable from a regular file and is served.
- **Repository content is untrusted.** `title`, `handle`, `author`, `summary`
  and the artefact bytes come from the repository. A consumer must escape them
  as it would any user-supplied text.
- **Shallow and partial clones**: answers computed from history (supersession,
  revisions) are cached by commit id; after a deepen they can stay stale until
  the service restarts.
- **Core as a consumer.** Not migrated in this increment. See
  [next extractions](./next-extractions.md).
