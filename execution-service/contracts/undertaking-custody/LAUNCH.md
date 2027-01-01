# Launch contract: undertaking-custody-api

CANDIDATE, version 0.6.0. The process contract around the routes of
[`openapi.yaml`](./openapi.yaml). It mirrors Events' launcher contract
(`spec-kitty-events/contracts/service-launch/LAUNCHER.md`) so that a launcher
that starts the Mission Status service can start this one the same way. Where
the two differ, this page says so.

## Start

```
java -jar undertaking-custody-api-<version>.jar serve --root <absolute directory> --state-dir <absolute path> [--idle-timeout <seconds>] [--working-drafts] [--writes [--write-default-branch] [--protected-ref <refs/heads/...>]...]
```

One other form prints which build this is and exits 0:

```
java -jar undertaking-custody-api-<version>.jar --version
undertaking-custody-api version <version> build <commit>
```

`<commit>` is the commit the jar was built from, with `-dirty` when tracked files
differed, or `unknown`. `GET /api/v1/build` answers the same, with the build date.

Any other command line exits 2 and publishes nothing. The service takes no
other configuration: no property file, environment variable, JVM system
property, `SPRING_APPLICATION_JSON` or `--server.*` key changes what it binds,
reads, logs, serves or writes. It reads no Git configuration of the user or
the system and runs no `git` program.

That sentence is about what the service itself takes as configuration. What
whoever starts the process gives the JVM is outside the service's control:
`JAVA_TOOL_OPTIONS`, a `-D` or `-javaagent` before `-jar`, another
`java.io.tmpdir`. A JVM started with such options is that launcher's JVM, and
this contract promises nothing about what those options make it do.

A heap of `-Xmx256m` (before `-jar`) is recommended. It was measured to serve a
repository of about 970 undertakings and 590 branches at about 520 MB resident.

- `--root` names the repository: its main working tree, or a bare repository.
  A linked working tree is refused (exit 1): the root must be the same from
  every checkout. The service takes the real path at start. Its digest is the
  handshake's `repositoryId`, the same digest Events' services answer for that
  root.
- `--state-dir` is the service's own directory: its single-instance lock,
  `endpoint.json`, `binding.json` and, while it runs, `server-work/` (the
  embedded server's working directory, owner-only, removed at the stop). The
  service writes nowhere else, unless it is started with `--writes` (below).
  A launcher should name
  `<git common dir>/spec-kitty-custody-service`, the sibling of Events' state
  directories. The service creates it owner-only when absent (its parent must
  exist) and refuses (exit 1) a symbolic link, a non-directory, or a directory
  others can reach.
- `--idle-timeout`: seconds without a request before the service drains and
  exits: a whole number from 1 to 31536000 (one year). Default 1800. Any other
  value exits 2, before anything is created.
- `--working-drafts`: a switch without a value. Absent (the default), the
  service answers reads from committed Git objects only and serves no draft:
  the workspaces route and every request with `workspace` answer 403
  `working_drafts_disabled`, and no answer links to a working place. Without
  `--writes` it then opens, lists and stats no file of any working tree. With
  `--writes` it does, in a working place that has the branch of a write checked
  out: it reads the files of the changed artefacts, to refuse on a draft, and
  writes them (see "Writes").
  Present, the service also lists working places and serves uncommitted drafts
  when a request names the workspace. The switch holds for this start only: it
  is not recorded in `binding.json`, and the next start decides again. The
  endpoint file (`working_drafts`) and the API root
  (`capabilities.workingDrafts`) say which it is. Given twice, exit 2. On a
  platform that cannot open a directory by handle (Windows) the switch is
  refused with exit 1 and a message: reading by handle is what keeps a read
  inside a working tree, and the service has no second way.

- `--writes`: a switch without a value. Absent (the default), the service
  writes nothing to the repository and nothing to any working tree: no file, no
  ref, no lock, no object. The one operation that records a revision answers
  403 `writes_disabled`, no answer carries a `record-revision` relation, and
  nothing that can write is constructed. Present, that operation records a
  revision as one commit on a local branch (see "Writes" below). Like
  `--working-drafts` it holds for this start only and is not recorded in
  `binding.json`; the endpoint file (`writes`) and the API root
  (`capabilities.writes`) say which it is. Given twice, exit 2. The two
  switches are independent: `--writes` without `--working-drafts` records
  revisions from inline content and serves no draft. The switch is refused
  with exit 1 and a message on a repository whose checkouts the service cannot
  all see, because it would then move a branch under one of them without a
  word: one whose refs are not stored as files (`extensions.refStorage`, such
  as `reftable`), and one whose working tree is in another place than `--root`
  (`core.worktree`; a submodule's names the root itself and is served). Without `--writes` such a repository is served.
- `--write-default-branch`: a switch, only with `--writes` (otherwise exit 2).
  Absent, the repository's default branch is **protected**: a write to it is
  refused 403 `ref_protected`. The default branch is the one the service's
  current-state rule knows: the local branch named by the default remote's
  `HEAD` (`refs/remotes/<remote>/HEAD`), or, in a bare repository, by its own
  `HEAD`. **When nothing says which branch that is, the service writes to no
  branch at all**: every write is refused 403 `ref_protected`, with a detail
  that says why, and no answer carries a `record-revision` relation. That is so
  in a repository with no remote, in one whose remote has no `HEAD` (after
  `git init`, `git remote add` and `git push -u`), where the `HEAD` of any
  remote names a branch that is not there (after the remote renamed its default
  and `git fetch --prune`), and from the moment that `HEAD` is removed while the
  service runs: the question is asked again on every request. **One case cannot
  be detected locally:** a `HEAD` that is out of date while the branch it names
  still exists protects that old branch and not the new default, until
  `git remote set-head origin --auto` is run. There are two ways on. Make the default branch known
  (`git remote set-head origin --auto`), or start the service with this
  switch. Present, the switch means: **nothing is protected by default; the
  launcher names every branch that is**, with `--protected-ref`. The default
  branch may then be written unless it is named there.
- `--protected-ref <ref>`: only with `--writes` (otherwise exit 2), any number
  of times. The full name of a local branch (`refs/heads/...`), exact: no short
  name, no pattern. A write to it is refused 403 `ref_protected`. A protected
  name that is another name for a branch (a symbolic ref), the default branch
  included, protects that branch too. A name given
  twice, or one that is no full local branch name, exits 2.

**Difference from Events:** there is no `--storage-dir`. The repository is the
store. Started without `--writes` the service writes nothing to it: no file,
no ref, no lock, no object.

The first start on a state directory records the service name and the root in
`binding.json`. A later start with another root, or of another service, exits 3
(`STATE_DIR_ROOT_MISMATCH` on the first line of stderr).

## The endpoint file

When it is ready, the service writes `<state-dir>/endpoint.json` (mode 0600,
whole, through a temporary file renamed into place) and removes it when it
stops:

```json
{
  "schema_version": 1,
  "host": "127.0.0.1",
  "port": 49152,
  "token": "<43 characters, URL-safe base64 of 32 random bytes>",
  "instance_id": "<ULID>",
  "pid": 12345,
  "protocol_versions": [1],
  "started_at": "2026-12-30T12:00:00+00:00",
  "contract": { "name": "undertaking-custody", "version": "0.6.0" },
  "working_drafts": false,
  "writes": false
}
```

Its form is [`schemas/EndpointFile.yaml`](./schemas/EndpointFile.yaml).

**Difference from Events:** no `storage_dir` key, and `working_drafts` and
`writes` added last: whether this instance was started with `--working-drafts`
and with `--writes`. The other keys have Events' names, order and forms.

## Readiness

A client reads `endpoint.json`, then calls `GET /api/v1/handshake` with the
token. It uses the service only when `instanceId` equals the file's
`instance_id` and `repositoryId` equals its own digest of the root. A missing
endpoint file, a refused connection or a mismatch means **the service is not
available**: the client starts it or reports that, and never falls back to
reading the repository's files itself.

## Requests

- The service binds `127.0.0.1` only, on a port the operating system picks.
- A request whose `Host` is not `127.0.0.1:<port>` or `localhost:<port>`, that
  carries an `Origin`, or whose `Sec-Fetch-Site` is not `none` or absent, is
  refused 403 `request_refused` before the token is looked at. A browser page
  therefore cannot call the service; a UI reaches it through its own back end.
- Every route takes `Authorization: Bearer <token>`; otherwise 401
  `token_invalid`. The token is never logged.
- A request the server cannot read at all (a request target that does not
  decode, an encoded slash or null, a header larger than it reads) is answered
  400 before any of the above, as the problem `bad_request`, or with an empty
  body when not even that can be written. The answer names no server.

## Writes

What a launcher accepts when it starts the service with `--writes`.

**What is written.** One operation, `POST /api/v1/undertakings/{undertakingId}/revisions`,
writes: Git objects, one local branch (moved by compare-and-swap from the
revision the request names to the new commit, with a line in that branch's
reflog), and, in each working place that has that branch checked out, its
index and the files of the changed artefacts that were as the previous
revision had them. Nothing else: no other ref, no remote-tracking branch, no
tag, no configuration, no working place on another branch or with a detached
head. While it brings a working place along it holds that place's
`index.lock`, as `git` does. A write that finds the index of **any** working
place of the repository locked is refused 409 `working_place_busy` with nothing
changed, whatever that place has checked out, because a `git switch` to the
branch reads the branch first and says which branch it is on last. The working
places are looked at again just before the branch moves. Two instants of a
switch stay unseen, before it locks the index and after it gives the index
back. A branch moved in one of them leaves that place with the previous
revision's files and index, which `git status` shows there as staged changes;
committing them would undo the revision. Nor is a linked working place seen
that was moved without `git worktree move`, until `git worktree repair` tells
the repository where it is, nor a directory used as a working tree through
`GIT_WORK_TREE` or `--work-tree`, of which the repository knows nothing.

Refused in the same way is a write while a merge, a cherry-pick, a revert or a
bisect is under way in a working place that has the branch checked out
(`MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`, `BISECT_LOG`), or a rebase of
the branch in any working place (`rebase-merge/head-name`,
`rebase-apply/head-name`). Two such operations are **not noticed**: a `git am`
that stopped, which then puts its next patches on top of the revision, and a
`git rebase --update-refs` of another branch that means to move this one too,
which then says that it could not and leaves the revision where it is.

An index the service cannot read is answered `working_place_busy`
as well, and stays so until it is changed: a split index
(`git update-index --no-split-index` ends it), a sparse index
(`git sparse-checkout reapply --no-sparse-index`), a damaged one. So does a
working file that cannot be read, or whose folder cannot be written.

A branch that is at the expected revision and cannot be locked or written
(another process holds `<ref>.lock`, or the directory cannot be written) is
answered 409 `store_busy`: nothing moved, and the same request can be sent
again.

**Drafts in a working place.** A working place that has the branch checked out
may hold a draft of an artefact the revision changes: a working file, or a
staged entry, that is neither the previous revision's content nor the new one
(also a file deleted there, or replaced by a link or a folder, and a file that
is present although the place does not check it out, `skip-worktree`). By
default such a write is refused before the branch moves, 409 `draft_conflict`,
and the answer names the working places and artefacts. The consumer publishes
the draft (`fromWorkspace`, which needs `--working-drafts`) or sends the request
again with `onDraft: "leave"`.
A draft published with `fromWorkspace` is the whole state of that file in that
working place: an earlier state staged there is replaced by what was recorded,
as `git commit -- <path>` does.
**With `leave` the revision is recorded and the draft stays where it is, and a
later `git commit -a` in that working place records the draft's content over
the recorded one, without any conflict**: to Git the draft is simply a change
against the new tip. The answer reports each such file as `left_as_draft`.
Two things are not seen: an index entry marked `assume-unchanged` is read like
any other (the flag hides a changed file from `git status`, not from this
check), and a file that changes between the check and the move of the branch
is reported as it is found afterwards (`left_as_draft`), not refused.

**Who may write.** Whoever holds the bearer token of the endpoint file. One
token covers reading and writing; there is no authorisation per actor and no
second credential. The `author` of a revision is **asserted by the caller and
recorded as given**: the service reads no Git identity of the host and
verifies none. This adds no power a holder of the token's file did not have:
it is readable only by the operating-system user that runs the service, who
can commit to the repository with `git` under any name. What the service adds
are limits a caller cannot lift: the switch itself, the protected branches,
the eligibility of each artefact, and the compare-and-swap.

**Branch protection is the launcher's policy.** The service knows no hosting
platform's branch rules. It protects the default branch unless told otherwise
and the branches `--protected-ref` names, by exact name. This is not Core's
rule: Core protects `main` and `master` plus the remote's default, or exactly
the list in `.kittify/config.yaml`, with a per-mission scope. With `develop` as
the default branch, `main` is writable here unless the launcher names it. Where an
undertaking's material belongs is not the service's to decide either: the
request names the branch.

**Not done.** The service runs **no Git hook** (`pre-commit`, `commit-msg`,
`post-commit`, `reference-transaction` and the others are not run), signs no
commit and pushes nothing. An artefact is stored as the bytes it was given: no
line ending is converted on the way into the repository.

**Line endings in a working place.** The service reads no Git configuration
and no attribute, so it does not know whether a checkout converts line
endings. It measures instead: a working file that is the previous revision's
content with every line feed written as CR LF (and no carriage return on its
own) is clean, as `core.autocrlf=true` leaves it, and is given the new content
with CR LF line endings, unless the new content holds a carriage return
itself, which is written as it is (Git does the same). `git status` is clean
afterwards. A new file is written as the bytes given. Other conversions
(a `working-tree-encoding`, a `filter`, `ident`) are not recognised: such a
file differs from its blob, is a draft to this service, and refuses the write
unless `onDraft` is `leave`.

**After a crash.** The order is: lock the index of each working place on the
branch, move the branch, write the working files, write the indexes. A service
that is killed, or a machine that fails, leaves one of these:

| Killed | Branch | Working files | Index | To remove by hand |
|---|---|---|---|---|
| before the branch moves | previous revision | previous | previous | `index.lock`, if there; `refs/heads/<branch>.lock`, if there |
| while the branch moves | previous or new revision | previous | previous | both, if there |
| after that | **new revision** | each is previous or new, none half-written; a `.custody-*.tmp` may be left | **previous** | `index.lock` |

Each lock file is in the Git directory (for a linked working place,
`index.lock` is in its own directory under `worktrees/`), and is stale only
when neither the service nor a `git` runs. **When the branch is at the new
revision and the index at the previous one, commit nothing there yet**: to Git
the previous content is staged, and the next `git commit` would record it over
the revision. Remove the lock, then `git restore --staged -- <undertaking's
directory>` brings the index to the revision, and `git status` shows which
working files still hold the previous content; `git restore -- <file>` brings
those along. A failure the service survives is reported in the 201 answer
(`not_updated`), never as a failed write. **`not_updated` asks for the same
care**: the file there still holds the previous content, which Git takes for a
change against the revision, and a `git commit -a` in that working place
records it over the revision. `git restore --staged --worktree -- <file>` puts
the file at the revision.

**Do not remove a lock file of a running service.** While a write is under way
`index.lock` and `refs/heads/<branch>.lock` are the service's. The library it
writes refs and indexes with deletes the target when a rename fails, so taking
a lock away, or a disk that refuses the rename, at that instant can lose the
branch's ref file or the whole index. The commits are not lost: the branch's
reflog (`git reflog show <branch>`, or `.git/logs/refs/heads/<branch>`) names
them, and `git branch <branch> <commit>` or `git reset` (which keeps the
working files) puts back what is missing; what was only staged is not kept. A
proper fix is #8848.

**Platforms.** Working files are written only where the platform can open a
directory by handle (Linux, macOS). Elsewhere `--writes` is accepted and a
branch that no working place has checked out is written as everywhere; a write
to a branch that a working place has checked out is refused 409
`working_place_busy`, because its files could only be left stale.
`not_updated` in a 201 is kept for what fails after the branch moved.

**Names.** A new artefact or folder is refused (400 `artefact_invalid`) when
its name is longer than 255 bytes of UTF-8, or is the name of an existing
entry of the same folder but for case or Unicode composition (NFC, then upper
and lower case: an approximation of what macOS and Windows fold, not the table
of either). Names a rule protects (`meta.json`, `mission-type/`, Events'
records, credential-like names, dot segments) are protected under every
spelling that folds to them after compatibility normalisation (NFKC) and case
folding, on reads as on writes. Not written either: `lanes.json`, which Core
writes, and at the top of the undertaking's folder a name of the Windows 8.3
alias form (`META~1.JSO`), which can be a protected file's other name there.

**How many at once.** One revision is recorded at a time, and at most two
requests are received at a time (each may hold an 8 MiB body). A third waits
two seconds for its turn and is then answered 429 `too_many_writes`, unread.

## Stop

`POST /api/v1/shutdown` answers 202; the service finishes the reads it holds,
removes its endpoint file and exits 0. `SIGTERM` and the idle timeout do the
same, and so do `SIGINT` and `SIGHUP` where the platform has them. The whole
stop takes at most 5 s: a read still held then is cut off, the endpoint file is
removed and the process ends with exit 0.

**A revision that is being recorded is never cut off**, however long it takes:
the process ends when the branch, the working files and the index are done, and
then with exit 0. The endpoint file is removed after 5 s all the same. Writes
take milliseconds, so this shows only where the disk does not answer. A signal
that comes during a stop changes nothing. `SIGKILL` ends the process at once,
and leaves what "After a crash" describes.

## Exit codes

| Code | When |
|---|---|
| `0` | Another instance holds the state directory's lock; or the service stopped after a shutdown request, its idle timeout or `SIGTERM` |
| `1` | The root is no repository or is a linked working tree; the state directory is refused; the endpoint file cannot be published; `--working-drafts` on a platform that cannot serve them; `--writes` on a repository whose checkouts cannot all be seen |
| `2` | The command line is not the form above |
| `3` | `STATE_DIR_ROOT_MISMATCH` |

## Requirements

A Java 25 runtime, or later. No `git` binary. Linux, macOS and Windows;
`--working-drafts` on Linux and macOS only; with `--writes`, working files are
brought along on Linux and macOS only (elsewhere a branch that a working
place has checked out is not written).
