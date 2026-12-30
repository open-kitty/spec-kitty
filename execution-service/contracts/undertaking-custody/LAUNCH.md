# Launch contract: undertaking-custody-api

CANDIDATE, version 0.3.0. The process contract around the routes of
[`openapi.yaml`](./openapi.yaml). It mirrors Events' launcher contract
(`spec-kitty-events/contracts/service-launch/LAUNCHER.md`) so that a launcher
that starts the Mission Status service can start this one the same way. Where
the two differ, this page says so.

## Start

```
java -jar undertaking-custody-api-<version>.jar serve --root <absolute directory> --state-dir <absolute path> [--idle-timeout <seconds>] [--working-drafts]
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
reads, logs or serves. It reads no Git configuration of the user or the system
and runs no `git` program.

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
  service writes nowhere else. A launcher should name
  `<git common dir>/spec-kitty-custody-service`, the sibling of Events' state
  directories. The service creates it owner-only when absent (its parent must
  exist) and refuses (exit 1) a symbolic link, a non-directory, or a directory
  others can reach.
- `--idle-timeout`: seconds without a request before the service drains and
  exits: a whole number from 1 to 31536000 (one year). Default 1800. Any other
  value exits 2, before anything is created.
- `--working-drafts`: a switch without a value. Absent (the default), the
  service reads committed Git objects only: it opens, lists and stats no file
  of any working tree, the workspaces route and every request with `workspace`
  answer 403 `working_drafts_disabled`, and no answer links to a working place.
  Present, the service also lists working places and serves uncommitted drafts
  when a request names the workspace. The switch holds for this start only: it
  is not recorded in `binding.json`, and the next start decides again. The
  endpoint file (`working_drafts`) and the API root
  (`capabilities.workingDrafts`) say which it is. Given twice, exit 2. On a
  platform that cannot open a directory by handle (Windows) the switch is
  refused with exit 1 and a message: reading by handle is what keeps a read
  inside a working tree, and the service has no second way.

**Difference from Events:** there is no `--storage-dir`. The repository is the
store, and the service writes nothing to it: no file, no ref, no lock, no
object.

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
  "contract": { "name": "undertaking-custody", "version": "0.3.0" },
  "working_drafts": false
}
```

Its form is [`schemas/EndpointFile.yaml`](./schemas/EndpointFile.yaml).

**Difference from Events:** no `storage_dir` key, and `working_drafts` added
last: whether this instance was started with `--working-drafts`. The other keys
have Events' names, order and forms.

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

## Stop

`POST /api/v1/shutdown` answers 202; the service finishes the reads it holds,
removes its endpoint file and exits 0. `SIGTERM` and the idle timeout do the
same. The whole stop takes at most 5 s: a read still held then is cut off, the
endpoint file is removed and the process ends with exit 0.

## Exit codes

| Code | When |
|---|---|
| `0` | Another instance holds the state directory's lock; or the service stopped after a shutdown request, its idle timeout or `SIGTERM` |
| `1` | The root is no repository or is a linked working tree; the state directory is refused; the endpoint file cannot be published; `--working-drafts` on a platform that cannot serve them |
| `2` | The command line is not the form above |
| `3` | `STATE_DIR_ROOT_MISMATCH` |

## Requirements

A Java 25 runtime, or later. No `git` binary. Linux, macOS and Windows;
`--working-drafts` on Linux and macOS only.
