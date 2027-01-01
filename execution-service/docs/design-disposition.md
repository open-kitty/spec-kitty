---
title: "Undertaking custody, first increment: design disposition"
description: "What the first increment of the execution service is, the decisions taken to build it, and what stays open."
doc_status: draft
updated: 2027-01-01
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

**Since 1 January 2027 (Operation Second Light)** the same service also
**records a revision** of an undertaking's artefacts, only when its launcher
starts it with `--writes` (D17, below). Everything this page says about a
service that writes nothing is about the default start, and stays true of it:
without `--writes` no object, ref, lock or file is written, and nothing that
could write is constructed.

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
| D9 | **Which state is current: among the states the declared line holds (the default branch, and the target and Mission branches the record names), the one the others do not supersede; with no declared line, the same among all states; else refused.** Revised twice on 30 December 2026 after runs on real data; see below. | Hundreds of branches carry a stale copy of a finished Mission, and work is landed by squash, which leaves a branch that no merge base orders against the branch it landed on. The first version asked history first and let an unrelated branch that edited the material win. The second asked the recorded target first and so served a landed pull-request branch that still existed, instead of what the default branch holds now: 70 undertakings of spec-kitty. No ordering of branch names is right for both an in-flight target and a landed one; what orders them is which one holds the other's state in its past. | The rule is one class. |
| D10 | **Refs are read again on every request; only content-addressed data is cached** (ES-6). | Agents move branches and edit files directly. A commit, tree or blob never changes, so caching by object id cannot serve stale material. | — |
| D11 | **Committed Git objects only, by default. Working drafts are served only when the launcher opts in (`--working-drafts`), then only on request and marked.** Rewritten 30 December 2026; see below. | Inspecting committed objects and reading mutable files of a working tree are two guarantees with different security and consistency obligations (Architect, 30 December 2026). The first is what every consumer needs; the second is useful and carries obligations this increment does not meet in full. | One switch at launch; the working-tree adapter is one class behind one port. |
| D12 | **Text only, capped at 2 MiB, bytes with a media type.** | #455 asked for decoded text, the later requirements for bytes; UTF-8 bytes with a media type serve both. | Raise the cap or add types. |
| D13 | **An ineligible artefact is refused with its reason, not answered as absent** (Wayfinder Q8, open). | "Never a guess." A consumer shows a better message for "refused: credential name" than for "not found". The names refused are ones the listing already withholds. | One status code. |
| D14 | **Hexagonal packages under `org.openkitty.custody`** (Operator, 30 December 2026: the root package stays `org.openkitty`): `domain` (the answers, the current-state rule, eligibility), `application` (the use cases, `port/in`, `port/out`), `adapter/out/git` (JGit), `adapter/out/mission` (the only code that knows where a Mission keeps its files), `adapter/out/workingtree`, `adapter/in/http`, `launch`, `config`. One ArchUnit test pins it. | The Events services' structure. The rules pinned are the ones whose breach would cost something: a domain that needs a framework, a second place that knows Core's directory layout, transport shapes in the domain. | Packages are names; the two Gradle modules already keep the domain free of Spring at compile time. |
| D15 | **The API is REST with hypermedia (HATEOAS)** (Operator, 30 December 2026), in the pattern of Charter's ADR-0007: one `Link`/`Links` component, `_links` on every resource, an API root at `GET /api/v1`, and RFC 8288 `Link` headers on the raw content answers. A consumer follows links and builds no URL. | One pattern across the services. A consumer no longer needs to know which selector pins a listing to its source; the links carry it. | The link relations are contract; removing one is a breaking change. |
| D16 | **Expectations are passed through from the definition the undertaking recorded, and from no other** (1 January 2027). `GET .../expectations` answers every artefact declaration of that definition with the step that declares it, the recorded template it names and the artefacts its pattern names at the source. See below. | Consumers (a Studio, Core's CLI) need to know what an undertaking is expected to hold and from which template without knowing Core's layout. Wayfinder's ruling of 21 December 2026 (definition continuity): running work continues under the definition recorded when it was established. | The port method `Arrangement.definitionOf` and one parser in the Mission-layout adapter. |
| D17 | **A write is one commit on a local branch the consumer names, by compare-and-swap on the revision it read; off unless the launcher opts in (`--writes`)** (1 January 2027). `POST .../revisions`. The default branch and the branches the launcher names are protected. See below. | Git stays the only store (D4) and the revision stays the commit (D8), so a written revision is read back by every route there already is. Custody enforces identity, containment, eligibility, the compare-and-swap and a truthful outcome; it does not decide on which branch material belongs, which no definition declares (D16). | Two out-ports (`MaterialWriter`, `WorkingFiles`), two adapter classes (`JGitMaterialWriter`, `WorkingFileWriter`), the recording part of `Custody`, and one operation of a candidate contract. Nothing read depends on it. |

### What "current" means (D9)

An undertaking's material may be present on many refs: its Mission branch, lane
branches, the target branch after landing, a pull-request branch that was
squash-landed and never deleted, and every branch forked since.

The rule decides only what every piece of evidence it has agrees on. Evidence
that contradicts itself, and a proof that could not be completed, both end in
`undertaking_source_ambiguous`. The outcome does not depend on the order of
commit ids, on the order of ref names, or on how many unrelated commits a
branch has.

1. **Holders** are the local branches and remote-tracking branches whose tip
   holds the undertaking. Holders with the same content are one **state**.
   One state: it is current (`only`).
2. **The declared line** is the refs that hold the undertaking and are
   - the repository's default branch, or
   - the `target_branch` or the `mission_branch` a record names,

   each as the local branch and as the branch of the **default remote**. The
   default remote is the one remote whose `refs/remotes/<remote>/HEAD` names
   its default branch, which is then the repository's default branch; or the
   only remote there is, when it has no such `HEAD`. With several remotes and
   not exactly one `HEAD` among them there is no default remote, and no
   remote-tracking branch is on the line. A branch of any other remote (a
   contributor's fork) is a holder, listed and readable with `ref=`, and never
   on the line. In a bare repository the default branch is the branch `HEAD`
   points at.

   **Whose record.** When the default branch holds the undertaking, the
   target and Mission branch are read from the default branch's copy of the
   record, and from no other. A branch therefore cannot put itself on the
   line by editing its own copy. Only when the default branch does not hold
   the undertaking (work that has not landed) does each state's own record
   name the branches that put that state on the line. A repository with no
   default branch known (no remote, not bare) is always in the second case.
3. **Among the states the declared line holds**, every state that another of
   them supersedes is dropped. One left: it is current, with selection
   `default-branch` when the default branch holds it and `recorded-branch`
   otherwise. More than one left: the service refuses with
   `undertaking_source_ambiguous` and those states as candidates. A branch
   outside the declared line never takes part, whatever it did to the material.
4. **No declared line** (no ref of step 2 holds the undertaking): the same
   among all states and all their holders. One left: it is current
   (`supersedes`). Otherwise the service refuses in the same way.

   This is the weakest selection and is documented as such in the contract.
   Nothing the repository declares stands behind it: no default branch, no
   recorded branch. It picks the state that the others did not change since
   they forked, from the shape of the history alone, so any branch that
   edited the material after forking wins over those that did not. A consumer
   that needs certainty should treat `supersedes` as provisional and name a
   `ref`.

**Superseded.** The **witnesses** of a state are the commits at which the
refs of the line hold it (all its holders, when there is no line). For two
states A and B, every pair of their witnesses is asked both questions below,
in both directions. A is superseded by B when at least one answer says that A
is the earlier one **and none says that B is**:

- *Unchanged since the fork.* The two witnesses have a merge base, and the
  material at **every** merge base of the two equals A. A's branch did not
  change the material since it forked; B's did. When there are several merge
  bases (a criss-cross merge) and they do not all hold A, this says nothing.
- *In the other's past.* A's exact state, the same directory name with the
  same tree, was held at the witness of B or at an ancestor of it: B's branch
  once held exactly what A holds. This is what a squash or rebase landing
  leaves behind, where the merge base is older than the material. At most 500
  trees are remembered for one directory, the oldest dropped first; a state
  beyond that is not found.

**What cannot be read is not absent.** A ref of the declared line whose tip
cannot be read, or that holds the identity in two directories, leaves the
undertaking ambiguous, whatever the other refs hold. An unreadable ref the
line does not name decides nothing: one damaged branch does not take the
others down. (A ref only its own unreadable record would name cannot be told
from one nothing names.) With no declared line every holder counts, so there
one holder that has the identity twice, or a record of it that cannot be
understood, is enough.

A default branch the repository names and has no commit for is unreadable, not
unknown, and a local branch of that name does not stand in for the remote's:
after a rename at the remote it is the one left behind. When several remotes
have a `HEAD`, one whose branch is gone does not count beside one whose branch
is there. A ref that is damaged or names nothing is an unreadable branch; Git
libraries leave it out of their listing, so the service compares that listing
with the ref files. A record that is there and is no JSON, or is over the read cap, makes
its branch unreadable for one undertaking: the one another branch holds in
that same directory. A directory renamed as well as damaged, at a tip or at an
older revision, is therefore not recognised; the listing names its branch in `incompleteRefs`. A record whose
object is missing makes the whole branch unreadable, because nothing under it
can be kept as read: while `main` lacks one, every undertaking is refused.

A history that cannot be read leaves the pair of
states it was asked for undecided. Neither answer is kept, so an object
supplied later counts at the next request.

A contradiction leaves the pair undecided: neither is dropped on account of
the other. That is the case when main merged a branch and then went back to
what it had (the branch's state is in main's past, and main's state is in the
branch's), and when a stale `origin/main` and the local `main` hold the same
material at two commits from which the branch looks ahead and behind. When
every state is superseded by another, none is ruled out.

One resolution compares at most 256 pairs of witnesses and asks for the past
of at most 64 witnesses, divided evenly among the pairs of states. A pair of
states with more witnesses than its share is **not decided at all**: a
conclusion from some of the witnesses could be contradicted by the rest. On
the declared line the witnesses are a handful; the bound matters only with no
line, where every holder is one.

What this decides, and what it refuses:

| Situation | Answer |
|---|---|
| Target or Mission branch ahead of the default branch, whose copy is as it was at the fork | the branch, `recorded-branch` |
| Branch landed by squash and still there; the default branch changed the material since | the default branch, `default-branch` |
| The same, and the default branch did not change it since | one state, `only`, named as the default branch |
| Both changed the material, neither state in the other's past | refused |
| Mission branch left behind with content the squash on its target never had | refused |
| A merge that was undone on the default branch | refused |
| Criss-cross merges that each kept their own | refused |
| A branch that names itself in its own copy of the record, while the default branch holds the undertaking | not on the line; the default branch |
| A fork's branch ahead of the default remote's | not on the line; the default branch |

Both proofs are answered from memory. The service reads the parents of every
commit once, and with them the commits at which each undertaking's directory
took a tree none of that commit's parents had; a tip that was not seen before
is read down to the commits already known. A commit never changes (D10). What
can change is how much history a **shallow** repository holds: these readings
are kept per content of the repository's `shallow` file and are dropped when
it changes, and the resolutions made from them with them, so a repository
that is deepened while the service runs is answered from its whole history at
the next request. A history walk filtered to one directory was measured
first: it cost about as much for each undertaking as this reading costs for
all of them (on spec-kitty, 142 seconds for the first listing of 969
undertakings against 2.5).

When several refs hold a state, the answer names the default branch if it is
among them, then the recorded target branch, then the recorded Mission branch,
then a local branch before a remote-tracking one, by name; within one name,
the local branch first. The material is the same on each, but `/revisions`
walks the history of the ref named. A candidate of a refusal is named the
same way.

Every answer says which ref and commit it came from and which rule selected it
(`only`, `recorded-branch`, `default-branch`, `supersedes`, `requested`).

### Committed by default, drafts by opt-in (D11)

A default start reads committed Git objects and nothing else of the repository's
content. The working-tree adapter is not constructed: the port is filled by an
object that refuses. Without `--writes` the service opens, lists and stats no
file of any working tree (with it, D17 reads and writes the changed artefacts'
files where the branch is checked out); `GET .../workspaces` and any request with `workspace` answer 403
`working_drafts_disabled`; no answer carries a `workspaces` relation or a link
with `workspace=`. The API root says which start it is
(`capabilities.workingDrafts`), and so does the endpoint file
(`working_drafts`).

Why the default is off: a committed object is immutable and addressed by its
content, so an answer from it can be verified and cannot be changed under the
reader. A working tree is whatever its users and tools last wrote there. Reading
it means following names on a file system that others control (links, forged
worktree entries), and answering from a state no one committed to. The reviews
of this increment found their serious defect there. A consumer that needs only
what was committed should not carry that exposure.

`serve ... --working-drafts` turns drafts on for that start; it is not recorded
in `binding.json`, so the next start decides again. With drafts on, the
protections of the fix pass apply (no link is followed, a working place is one
Git lists for this repository, a file is opened without following links and
checked after opening), and these obligations **remain unmet**:

- **Hard links are served.** A hard link in a working tree is a regular file to
  the service; it serves the bytes, wherever else the file is also named.
- **No sparse-checkout awareness.** A file absent because of a sparse checkout
  is reported as a deleted draft.
- **No line-ending conversion.** A draft is compared with the committed blob
  byte for byte; a checkout that converts line endings shows every such file as
  a draft.
- **Untracked and ignored files are served.** A draft is any eligible file
  under the undertaking's directory in the working tree. A file Git does not
  track, and one a `.gitignore` excludes, is listed as added and served like
  any other: a new uncommitted document is the point of drafts, and the
  service reads no index and no ignore rule to tell them apart. Whatever a
  tool leaves in that directory under an eligible name is readable.
- **A file over the cap is not read.** It is listed as unreadable
  (`artefact_too_large`) without a content hash, neither opened nor hashed. It
  counts as a draft when it is new or its size differs from the committed
  file's; one rewritten to exactly the committed size is not noticed.
- **Reads race with writers.** The service takes no lock. A file being written
  while it is read may be returned half written, and a listing and a later read
  may see different states. The content hash of the answer is of the bytes
  served, not of any state a writer intended.

A launcher that turns drafts on accepts these for that instance.

Drafts are read by directory handle and in no other way. A platform that
cannot hold a directory open (Windows) cannot give the guarantee that a read
stays inside the working tree, so the service refuses `--working-drafts` there
at start (exit 1) and serves committed material only. The earlier fallback
that walked by path and checked afterwards is removed: it was a weaker
protection under the same name.

### Expectations come from the recorded definition (D16)

A Mission records its Mission Type definition under `mission-type/` when it is
created, with its templates and a `provenance.yaml`. The expectations route
reads that folder in the undertaking's own tree, at the source asked for, and
answers what it declares.

- **Passed through, not modelled.** The adapter reads the lists Core's
  definition reader reads (the definition's `expected_output_artifacts`, and
  `expected_input_artifacts` and `expected_output_artifacts` of each entry of
  `steps` and `on_demand_steps`), in document order, and reports what each entry
  with an `artifact_key` and a `path_pattern` says: key, `artifact_class`,
  pattern, `blocking`, `template_path`. `kind` uses the same declarations. The
  `id` of the step gives `step`, and the list's name gives `direction`.
  The service holds no list of steps, classes or templates of its own, and
  does not say whether an expectation is met: `held` names what is there.
  Unlike `kind`, where the first matching declaration names an artefact, every
  declaration is listed, also the same key at two steps.
- **The pattern is read relative to the undertaking's directory**, as an
  `artefactId` is. The definition schema says "the mission's workspace" and
  does not define its base. That is an upstream gap: the reading here is the
  one under which the published patterns (`spec.md`, `tasks/WP*.md`) name
  files that exist, and is not a ruling.
- **No definition recorded means `definition: null` and no expectations.**
  Also for more than one definition file, or one that cannot be parsed. The
  service never asks Charter, a pack or the project for a definition to put
  in its place, so at an earlier revision the answer is what was recorded
  then.
- **Provenance is reported as recorded and is not verified.** The values of
  `provenance.yaml` are passed on as text. The service compares no hash and
  asks no other service whether the activation or revision exists.
- **A template is answered only when the undertaking holds it.** The declared
  `template_path` is read relative to `mission-type/`; it is a template when
  that names an eligible regular file of the undertaking at the source, so a
  path that leaves the undertaking, a dot file and a missing file are `null`.
- **Placement is not answered.** No definition declares on which branch an
  artefact belongs (Core's coordination and primary partitions are code, not
  authored material), so nothing here says so.
- **Bounds.** At most 512 declarations are read; a pattern, key or template
  path over 256 characters is passed over, other text is cut at 512
  characters; `held` names at most 200 artefacts. The answer is kept by the
  undertaking's tree id (D10).
- **Matching has a budget of work, not of time.** Patterns and artefact names
  are committed content, and 512 patterns against tens of thousands of long
  names is more work than an answer may cost: without a bound such a
  definition made the expectations and the artefact listing never answer.
  One computed answer (one expectations answer, one artefact listing) may
  spend 50 000 000 matcher steps, a step being one character or path segment
  compared; a definition of ordinary size uses thousands. When the budget is
  spent the answer stops matching and says so: the declaration it was at and
  every later one are `heldTruncated: true` (with what was found until then,
  which for the later ones is nothing), and `kind` is `null` for the artefact
  it was at and every later one. Truncated never means "holds none". There is
  no deadline by the clock, so the same material gives the same answer on
  every machine, and the truncated answer is kept by tree id like any other.
  Many requests for the same tree at once compute it once: the others wait
  for the first (`Lru.once`).

### Recording a revision (D17)

**What it is.** One operation, `POST /undertakings/{undertakingId}/revisions`,
on an instance started with `--writes`. The request names a local branch
(`ref`), the revision the consumer read there (`expectedRevision`), an author,
a message, and 1 to 64 artefacts, each with its whole new content: inline, or
as the working draft of a named working place (`fromWorkspace`). The answer
(`201`, `RevisionReceipt`) names the new revision, what it did to each
artefact, and what became of the files of each working place that has the
branch checked out.

**Both directions of Wayfinder Q6 are served**, and neither is chosen over the
other. Inline content is the direction in which performers write *through*
custody. `fromWorkspace` is the direction in which a performer writes in a
working place and custody *ingests* what it wrote. Core hands the text over
inline.

**Ahead of the candidate design.** Wayfinder's
[candidate design](https://github.com/open-kitty/wayfinder/blob/main/docs/design/execution-domain-and-undertaking-custody.md)
advises that custody stay read-only first (R5) and leaves open whether it
ingests what performers write or they write through it (Q6). On 1 January 2027
the Operator, who holds the Architect role, ruled for Core:

> For documents/artefacts pertaining to undertaking governance ( spec.md /
> plan.md / workpackage descriptions , .... ) -> route through custody. Regular
> FS commands should stay regular FS commands for now, unless there is a good
> reason not to do this.

Two Core commands write through custody so far, both opt-in: `setup-plan`
(`plan.md`) and `spec-commit` (the Mission documents it is given). The performer
still writes the file in its checkout, and Core hands the text over. Whether
this becomes the default is not decided. Wayfinder does not record the ruling
yet.

**What custody enforces, and what it leaves.**

- *Identity.* The branch's tip must hold the undertaking, exactly once: the
  refusals of a read at a `ref` apply unchanged.
- *Containment.* An artefact id is relative to the undertaking's directory and
  cannot leave it. In the tip's tree every existing segment on the way must be
  a directory and an existing target a regular file: nothing is written
  through or onto a committed symbolic link, a submodule or a folder. A new
  name that Git refuses on some platform (another spelling of `.git`, a
  Windows device name, a trailing dot) is refused on all of them. So is a new
  name longer than 255 bytes of UTF-8, which no common file system can check
  out, and a new name that is the name of an existing entry of the same tree
  but for case or Unicode composition, which macOS and Windows would check out
  as one file. The comparison is NFC, then upper and lower case in the root
  locale: an approximation of full case folding, not the table of any one
  file system. Ids of one request are compared the same way.
- *Eligibility.* What a listing would not serve is not written (dot segments,
  credential-like names, Events' archived records), nor text over 2 MiB or
  bytes that are no UTF-8 text. Some more files are served and not written
  (`artefact_not_writable`): the record that establishes the undertaking
  (`undertaking_record`) and everything of the definition it recorded
  (`recorded_definition`); also Core's `lanes.json` (`lane_record`) and a
  top-level name of the Windows 8.3 alias form (`short_name_alias`).
  Establishing an undertaking and its definition is
  its creator's act (Wayfinder's ruling on definition continuity), not an
  artefact edit; the arrangement adapter names those files, as it names every
  other (D14). A name that a rule protects is protected under every spelling
  that folds to it after NFKC and case folding (`miſſion-type/x`,
  `ſtatus.json`, `META.JSON`, a full-width letter), and an id that folds to
  no well-formed id is refused. The folding is applied to the credential-name
  and Events-record rules on reads too: a committed file under such a spelling
  was listed before and is withheld now. Nothing else about reads changed.
- *Compare-and-swap.* The branch must be at `expectedRevision`. If it is not,
  nothing is written and the answer carries where it is (`revision_conflict`,
  `currentRevision`). The service never rebases, merges or retries: the
  consumer reads again and decides anew. The comparison is on the branch's
  tip, so it is coarse: a commit that touched other files conflicts too.
- *Protection.* The default branch unless `--write-default-branch`, and the
  branches `--protected-ref` names. A remote-tracking branch is never written,
  nor a name that stands for another branch (a symbolic ref): what protects a
  branch is its name, and no `record-revision` link is offered from either.
  **Protection fails closed.** The default branch is known only through the
  default remote's `HEAD` (or a bare repository's own). A service that was
  not started with `--write-default-branch` and cannot tell the default
  branch, asked at each request, refuses every write with `ref_protected` and
  offers no `record-revision` link: a repository with no remote, one whose
  remote has no `HEAD`, one that lost it while the service ran, and one where
  the `HEAD` of any remote names a branch that is gone (for reads such a
  `HEAD` does not count beside one that is there, see D9; for protection it
  does, because it may be the remote the work goes to). Guessing
  (`main`, `master`, the checked-out branch) was rejected: a wrong guess
  protects the wrong branch silently. `--write-default-branch` therefore
  means "nothing is protected by default; the launcher names what is".
- *Placement is the consumer's.* The service does not choose the branch. The
  hypermedia says where a revision would not be refused outright
  (`record-revision`, on an undertaking and on a listing read from a writable
  local branch) and nothing about where it belongs.

**The order of a write**, under one lock in the process (one write at a time).
It is the order of `git commit` up to the move of the branch; what follows is
this service's own, because `git commit` has no working files to write:

1. The branch is read again (D10). Not at `expectedRevision`: refused.
2. The blobs, the trees and the commit are written. Each tree on the way is
   rewritten entry by entry; every entry the request does not name is copied
   as the bytes it was. The commit's parent is the tip, its author and
   committer the identity given, its time now, its message the summary, the
   body and the trailer `Recorded-By: undertaking-custody-api <version>`
   (joined to the body's own trailers when it ends in some). Objects no ref
   reaches are not material: a refusal after this point leaves them, as an
   interrupted `git commit` does.
3. The index of every working place that has this branch checked out is
   locked (`index.lock`). A lock that someone else holds in any working place
   of the repository (it may be a `git switch` to this branch, which is seen in
   `HEAD` only when it is done), an index JGit cannot read (a
   sparse index, a split index), or a merge conflict on a written path refuses
   the whole write (`working_place_busy`) with the locks released. So does an
   operation under way: `MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD` or
   `BISECT_LOG` in a working place on the branch, or a rebase of the branch in
   any working place (`rebase-merge/head-name`, `rebase-apply/head-name`).
3a. **The drafts are looked for, with the locks held.** For each changed
   artefact in each locked working place: a staged entry that is neither the
   previous blob nor the new one, or a working file that is neither content,
   is a draft (also a file deleted there, something that is no regular file
   in its place or on the way to it, and a present file of a `skip-worktree`
   entry). Unless the request says `onDraft: leave`, a draft refuses the
   whole write with `draft_conflict` and the list of working places and
   artefacts, before the branch moves. A working file that cannot be read, a
   folder that cannot be written, or a platform that cannot write working files at all, refuses it with
   `working_place_busy` whatever `onDraft` says. What is staged for an
   artefact the request publishes from that very working place
   (`fromWorkspace`) is not counted: it is an older state of the file its
   author asked to record, and step 3b replaces it.
3b. **Each index is written, as it will be, into its `index.lock`.** It takes
   the new blob for a written path **when its entry was as the previous
   revision had it** (or absent, for a new path), with no cached facts of the
   file, so that Git reads the file again. An entry that held something else,
   a staged deletion included, is someone's staged work and is left staged,
   against the new revision once that exists. The exception is an artefact
   published from that very working place (`fromWorkspace`): its entry takes
   the published content whatever it held (an earlier draft, a staged
   deletion, a file only announced with `git add -N`), as `git commit --
   <path>` would do. Left there, the older state would undo the publication at
   the next plain `git commit`. A disk that does not take the
   file refuses the whole write (`store_busy`).
3c. The working places are listed again: one that came to the branch since
   step 3, or whose index is locked now, refuses the write as step 3 does.
4. **The branch is moved by compare-and-swap.** This is the one point of
   truth: before it nothing a reader can see has changed, after it the
   revision exists. When the move fails and the branch is somewhere else, it
   is a `revision_conflict`. When it fails and the branch is still at the
   expected revision (its lock is held, its directory cannot be written), or
   the store took no new object, it is `store_busy`: nobody moved it, and
   reading again would show the consumer nothing new.
5. **With the indexes still locked**, each working file is brought along, and
   **only when it is clean**: its bytes are
   those of the previous revision (or it is absent and there was none), or
   they are those bytes with every line feed written as CR LF. It then holds
   the new content (`updated`), with CR LF line endings in the second case. A
   file that already holds the new content is left (`unchanged`: the draft
   that was just recorded). A file that holds anything else is not touched and
   is a draft against the new revision (`left_as_draft`), as is a path whose
   index entry was left in step 3b: after step 3a that is a draft the request
   knowingly left, or a file that changed between 3a and here. An entry the
   place does not have checked out (skip-worktree), and a place with no index
   at all, is `not_checked_out`.
6. Each `index.lock` becomes the index. This comes last because an index given
   back before the files are written says that the old files are changes: a
   `git commit -a` in that instant recorded the old content over the revision,
   without a conflict.

**Why a draft refuses by default.** Leaving a differing file and advancing the
index, which was the first design, turns the draft into a silent revert: the
file was written against the previous revision, and after the move Git shows
it as a plain change against the new one. `git commit -a` in that working
place then records the old or half-written content over the recorded
revision, with no conflict anywhere. Refusing first puts the decision where
the knowledge is: the consumer publishes the draft, or leaves it knowingly.

**Line endings.** The service reads no Git configuration (LAUNCH.md), so it
cannot ask whether a checkout converts line endings. It measures: a file that
is the previous content with every line ending a CR LF and no carriage return
on its own is what `core.autocrlf=true` makes of a blob with line feeds, and
is clean. The new content is written to it with CR LF, unless it holds a
carriage return itself (Git leaves such content alone too). This is applied
wherever the bytes say so, also in a repository that converts nothing, where
a file changed only in its line endings is then overwritten with the new
content in the same line endings. Filters, `ident` and working-tree encodings
are not recognised; such a file is a draft.

A failure in step 5 or 6 is never reported as a failed write: the revision
exists. It is reported in the `201` as `not_updated` and logged by the class
of what failed; errors are caught there too, not only exceptions.

**Killed in the middle.** The residual window is wider than `git commit`'s by
the writing of the working files. Killed after step 4 and before the end of
step 6, the process leaves the branch at the new revision, each working file
old or new but never half-written, an index at the old content and a stale
`index.lock`. The old content in that index is a staged change against the new
revision, so a plain `git commit` after the lock is removed would record it:
LAUNCH.md ("After a crash") says what to do first. Killed during step 4 it can
leave the branch's own lock file (`refs/heads/<branch>.lock`) too. A stop that
is asked for never does this: it waits for the write (LAUNCH.md, "Stop").

**Working files are written as they are read** (D11): from the working tree's
root one segment at a time by directory handle, never through a symbolic link,
to a temporary file in the target's directory that is then moved over the
target through the same handle. Nothing that is not a regular file is
replaced. Two things fall short of that and are disclosed. The JDK cannot
create a directory relative to an open one, so a missing directory is created
by path, after checking that the path so far holds no link, and then entered
by handle: a link put in the way in that instant gets an empty directory made
where it points, and the file is not written. And between the comparison of a
file and its replacement another writer's change to that file is lost, as it
is under `git checkout`. On a platform without directory handles (Windows) no
working file is written, so a write to a branch that a working place has
checked out is refused there (`working_place_busy`) instead of leaving every
file of it stale; a branch nobody has checked out is written as everywhere.

**Receiving.** A request body is held whole (up to 8 MiB), with what is parsed
from it, until its revision is recorded. At most two are received at once; a
third waits two seconds and is answered `429 too_many_writes` unread, so that
parallel bodies cannot exhaust the recommended 256 MB heap.

**Who may write.** The loopback token, `--writes`, the protected branches and
eligibility are the whole of it. One token covers reads and writes; there is
no authorisation per actor, and the author is asserted by the caller and
recorded as given, because the host's Git identity is deliberately hidden from
the service (LAUNCH.md). The holder of the token is the operating-system user
that runs the service, or someone it gave the endpoint file to; that user can
commit with `git` under any name already.

**Considered and not chosen.**

- *Stay read-only for now*, as R5 advises. It leaves Core's commit router the
  only writer. Not followed for governance documents, by the ruling above, and
  today only when the user opts in; see "Ahead of the candidate design" above.
- *The service chooses the destination from the undertaking's record* (its
  `mission_branch`, or the current source of D9). Rejected: on which branch an
  artefact belongs is not declared by any definition (D16); Core decides it in
  code, in its placement seam. A second rule here would be a competing
  authority for the same decision. The consumer names the branch, and Core
  will name the one its seam resolves.
- *A staging store* (drafts kept by the service until published). Rejected by
  D4: a second store, with its own consistency and retention questions.
- *Write working files only and leave the commit to `git`.* It would leave two
  writers of history (this service's consumers and whoever then commits), and
  no revision to answer a write with.
- *Run `git commit`.* The service runs no program (LAUNCH.md), and a hook
  would run with the service's authority on behalf of an asserted author.

**Limits of this increment.** No deletion and no rename of an artefact; no
partial edit (an artefact is written whole); no hooks, no signing, no push; no
line-ending conversion on the way into the repository, and in a working place
only the CR LF of `core.autocrlf` is recognised;
the compare-and-swap is per branch, not per artefact; no idempotency key, so a
request repeated after a lost answer is a `revision_conflict` and the consumer
finds its revision by reading; the reflog of the branch records the move and
the `HEAD` reflog of a working place does not (JGit writes it only for an
update made through `HEAD`, and doing that would write whichever branch
`HEAD` names at that instant); optional index extensions JGit
does not know (the untracked cache) are dropped when it writes an index, which
Git rebuilds; an index entry marked `assume-unchanged` is read like any
other; a file that changes between the look for drafts and the move of the
branch is reported afterwards, not refused; the name folding is an
approximation, and a new name is compared with the entries of its own folder
at the branch's tip only.

### Two guarantees, kept apart

**(a) An identified revision is retrievable while a ref reaches it.** A request
that names a `revision` is answered while a branch or remote-tracking branch of
the repository reaches that commit. When the last such ref is deleted, the
service answers `revision_unavailable`, even though the objects may still exist
in the object database: an unreachable object is no longer under any custody
arrangement, and Git may remove it at any time.

**(b) Preserving the material a review or a decision was made on is not
provided by this service.** Today it depends on Git retention in the
repository: the commit staying reachable, through a landed branch, a tag or a
kept ref. Deleting the only branch that reached a reviewed revision ends its
retrieval, as (a) says.

No second store is introduced to close the distance between the two. Which
retention arrangement consumers need is an open question for them. Ocelle
Studio's wording is "as it was when a phase was reviewed": whether that means
the revision id recorded at the review (enough when the commit stays reachable),
or a kept ref per review, or something else, is theirs to say before anything is
built.

### Eligibility

An artefact is listed when it is **held** (a regular file of the undertaking's
directory at that revision), **safe** (no dot segment, no symbolic link, no
submodule, no credential-like name) and **not Events' record** (the archived
`status.events.jsonl`, `status.json`, `mission-events.jsonl`). `kind` comes from
the Mission's recorded definition when it declares the artefact, and is `null`
otherwise; the service keeps no list of file kinds of its own.

## What is not built

Remote mutation (a push, a fetch), execution endpoints, a store of its own, a
CLI verb in Core, authentication beyond the loopback token, authorisation per
actor, deletion of an artefact, Governed Operation records (Wayfinder Q9).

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
  a missing object is answered `content_inaccessible`, or leaves the source
  ambiguous where it would have decided which one is current.
- **Hard links in a working tree are served.** A working file is refused when
  it is a symbolic link or lies behind one; a hard link to a file outside the
  repository is indistinguishable from a regular file and is served.
- **Repository content is untrusted.** `title`, `handle`, `author`, `summary`
  and the artefact bytes come from the repository. A consumer must escape them
  as it would any user-supplied text.
- **Shallow clones**: answers computed from history (supersession, revisions)
  are kept per extent of the history, which is the content of the repository's
  `shallow` file, and are dropped when it changes (D9, "Both proofs are
  answered from memory"), so a deepened repository is answered from its whole
  history at the next request. An earlier version of this page said they could
  stay stale until a restart; that was true of the first implementation and is
  not of this one. **Partial clones** are not supported (above).
- **Writes are used by two Core commands**, `setup-plan` and `spec-commit`, and
  only when the user opts in (`SPEC_KITTY_CUSTODY_WRITES=1`). Core passes its protected branches at
  launch.
- **Core as a consumer.** Not migrated in this increment. See
  [next extractions](./next-extractions.md).
