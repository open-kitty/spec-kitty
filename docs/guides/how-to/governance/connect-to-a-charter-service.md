---
title: How to Connect a Project to a Charter Service
description: Install the Charter client, point a project at a running Charter service, and know what each command does when Charter answers, refuses or cannot be reached.
doc_status: active
kind: How-To
updated: '2027-01-01T00:00:00Z'
audience:
- profile: external/tech-lead-evaluator
  guidance_text: Written for the External Tech Lead Evaluator reader.
---
# How to Connect a Project to a Charter Service

This guide connects a Spec Kitty project to a running Charter service, so that the project's Missions run on
the governance an activation in that service establishes.

Once a project is connected:

- `spec-kitty agent mission create` takes the Mission Type definition from Charter and records it in the
  Mission, with the activation, its revision and its governance fingerprint.
- `spec-kitty mission-type list` and `show` present the Mission Types the activation puts in force;
  `mission-type record` records Charter's definition, and `mission-type add` refuses. The local
  `.kittify/mission-types/` store is not used.
- `spec-kitty next`, `spec-kitty agent action implement` and `spec-kitty agent action review` give the
  performer every item Charter puts in force for the step.
- Every other command works without asking Charter.

A project with no connection keeps working as before. Connecting is optional.

---

## Before you begin

You need:

1. **A running Charter service with an activation.** Running the service, giving it packs and establishing an
   activation are Charter's tasks: follow
   [Run the service](https://github.com/open-kitty/spec-kitty-charter/blob/main/docs/guides/run-the-service.md)
   in the `spec-kitty-charter` repository. In short, the service is a Java 25 jar,
   `spec-kitty-charter-service-<version>.jar` from a `v<version>` release, which you check against the
   release's `SHA256SUMS`. It reads its bearer token from `CHARTER_TOKEN` and its packs from a configuration
   root (`--configRootLocation`).
2. **The id of that activation**, for example `my-project`.
3. **A file holding the service's token**, readable only by you.

Any version of the service will do, an unreleased build included: Spec Kitty compares no version. It installs the client
`openkitty-charter-client` 0.3.0 and is tested against Charter `v0.3.0`. With a service on another version, two things can
stop a command, and each message names what it met and the contract each side is on:

- an answer the client cannot read, or one that says it is incomplete (`CHARTER_CONTRACT_MISMATCH`);
- a Mission Type that declares something this Spec Kitty does not record, such as a field a later Charter added
  (`CHARTER_DEFINITION_UNRECORDABLE`). It is refused by that field's name, because recording it without the field would run
  another definition than the one Charter put in force. Mission Types that do not use the field are recorded as usual.

Charter reads only packs whose `pack.yaml` declares `schema_version` `"2.0"`, which Open Packs publishes since
v0.4.0; its foundation aggregator is named `general-purpose`, so an activation over the foundation packs names
that.

Steps 2 to 4 were last run on 2026-12-30, with the released `v0.3.0` jar and client and the Open Packs v0.7.0 packs,
on linux-x64 with Java 25, from a source checkout; `next` was run up to the `specify` step. All four steps were last
run in full on 2026-12-24, with the release candidate `service-v0.1.0-rc.10` and Open Packs v0.4.0.
Steps 1 to 4 were run again on 2026-12-31 with the released 4.0.0rc10 installed from the release index as in step 1,
against Charter `v0.3.0` on linux-x64; `next` was run up to the `discovery` step.
That is technical evidence, not a qualification of the journey (#8410).

## 1. Install Spec Kitty with the Charter client

The Charter client is the optional `charter` extra. Install it with uv, taking the client from the Spec Kitty release
index.

As a tool:

```bash
uv tool install --index https://open-kitty.github.io/spec-kitty/simple/ \
  "spec-kitty-cli[charter]==4.0.0"
```

Into an existing virtual environment (activate it first, or pass `--python <path>`):

```bash
uv pip install --index https://open-kitty.github.io/spec-kitty/simple/ \
  "spec-kitty-cli[charter]==4.0.0"
```

uv checks the client wheel against the `#sha256` the index lists, which is the checksum Charter's
`v0.3.0` release records. `spec-kitty --version` then reports `4.0.0`.

Do not add `--prerelease=allow`: it admits pre-releases of every dependency, for example a
development build of `httpx` without the `socks` extra Spec Kitty declares.

Do not install the extra with pip or pipx. The client, `openkitty-charter-client`, is served only by the
release index; the name is not registered on PyPI. pip's `--extra-index-url` gives PyPI and the release index
equal priority, so a package uploaded to PyPI under that name and version could be installed instead of the
real client. uv takes each package from the first index that lists it, so the client comes from the release
index only.

If Spec Kitty is already installed with pipx (the README's main route), remove that copy first with
`pipx uninstall spec-kitty-cli`; otherwise two `spec-kitty` executables are on your `PATH` and the one found first
may be the copy without the client.

uv's protection is its default index strategy, which takes each package from the first index that lists it. Setting
`UV_INDEX_STRATEGY=unsafe-best-match`, or `index-strategy = "unsafe-best-match"` in `uv.toml`, compares versions across
indexes the way pip does and removes that protection.

Without the extra, a connected project refuses the commands that need Charter with `CHARTER_CLIENT_MISSING`.

## 2. Tell Spec Kitty where the service is

Set two environment variables in the shell that runs `spec-kitty`:

```bash
export SPEC_KITTY_CHARTER_URL=http://127.0.0.1:8080       # the service's base URL, without /api/v1
export SPEC_KITTY_CHARTER_TOKEN_FILE="$HOME/.charter/token"  # a file holding the service's token
```

Spec Kitty reads the token from the file on each call. It never stores the token in the project.

A service on your own machine is contacted directly. A remote one is reached through the proxy your environment names
(`http_proxy`, `https_proxy`), unless `no_proxy` lists it.

## 3. Connect the project

Create `.kittify/charter/charter-service.json` in the project and commit it:

```json
{
  "activation_id": "my-project",
  "revision": "adopted",
  "on_unavailable": "refuse"
}
```

| Key | Meaning |
|---|---|
| `activation_id` | The Charter activation whose governance the project runs on. Required. At most 128 letters, digits, `.`, `_`, `:` or `-`. |
| `revision` | Required text. Spec Kitty does not use this value: when a Mission is created it records the revision Charter reports, in `kitty-specs/<mission>/mission-type/provenance.yaml`. |
| `on_unavailable` | `refuse` (the default when the key is absent) or `report`, which is transitional for 4.0.0. See [When Charter cannot be reached](#when-charter-cannot-be-reached). |

This file is what makes the project governed through Charter. Delete it to disconnect the project.

The Mission Type definition is pinned when the Mission is created; the guidance of each step is read live,
from the activation as it is when the step is issued. The step's prompt names the revision and governance
fingerprint that guidance was read at. Spec Kitty does not record them, so they can differ from the ones in
`provenance.yaml` without any notice. Whether and where a step's governance reference is recorded is an open
question ([open-kitty/wayfinder#203](https://github.com/open-kitty/wayfinder/issues/203)).

Spec Kitty also writes the activation id on every row it records in the Mission ledgers, so that a
reader can tell which project a row belongs to. Rows recorded before you connected the project carry no id, and it
cannot be added to them later. In a linked worktree Spec Kitty reads the id from the repository root checkout,
which the services serve.

## 4. Check the connection

First ask which Mission Types the activation puts in force. This reaches Charter and writes nothing:

```bash
spec-kitty mission-type list
```

It prints `Mission Types in force under Charter activation <id>:` and the list. A refusal names one of the
[codes below](#refusal-codes).

Then create a Mission of one of those types:

```bash
spec-kitty agent mission create demo --mission-type software-dev --json
```

The new Mission records where its definition came from in `kitty-specs/<mission>/mission-type/provenance.yaml`:
`source: charter`, with the activation, the revision and governance fingerprint the definition was read at, the
source fingerprint of the packs it was read from, and the pack that holds it.

Then have `next` issue the first step. Use the Mission's directory name under `kitty-specs/` and your agent's key:

```bash
spec-kitty next --agent claude --mission <mission> --result success
```

`next` without `--result` only reports where the Mission stands and issues no prompt. With it, `next` prints the
path of the step's prompt file. That file begins its governance section with
`Governance from Charter activation <id>`, or states that the activation determined that no governance applies to
that step.

---

## What each command does

| Command | Charter answers | Charter refuses | Charter cannot be reached, `refuse` | Charter cannot be reached, `report` |
|---|---|---|---|---|
| `agent mission create` | Takes and records the definition | Refused | Refused | Refused |
| `mission-type list`, `mission-type show <id>` | Lists the types in force; shows Charter's definition | Refused | Refused | Refused |
| `mission-type record <mission>` | Records Charter's definition of the Mission's type | Refused; nothing written | Refused; nothing written | Refused; nothing written |
| `mission-type add` | Not asked: refused (`MISSION_DEFINITION_GOVERNED`) | | | |
| `agent action implement`, `agent action review` | Delivers the governance in force for the step | Refused before any change | Refused before any change | Goes on; the prompt states the gap, and a `Warning:` line on stderr says so |
| `next` (advancing) | Delivers the governance in force for the step it issues | Refused before the run advances to that step | Refused before the run advances to that step | Goes on; the prompt states the gap. A `Warning:` line on stderr says so at a step of the Mission's definition such as `specify`, but not at a work-package step such as `implement`: there only the prompt states it (`agent action implement` and `review` print the line) |
| Every other command, including status and `next` without a result | Not asked | Not asked | Not asked | Not asked |

A command that writes a ledger row does not ask Charter for that, but it reads the activation id from
`charter-service.json`. If the file is there and cannot be read, the command refuses with
`CHARTER_POINTER_UNREADABLE` and the row is not written, whatever `on_unavailable` says. `next`, a self-reviewed
`move-task`, `mission close` and `consolidate` check this before they change anything else.

Creating a Mission always refuses without a definition from Charter. Spec Kitty never uses a local definition in
its place. The same holds for recording one into a Mission in flight: `mission-type record` takes no `<path>` in a
connected project (`MISSION_DEFINITION_GOVERNED`), and a Mission whose `meta.json` names no type needs
`--mission-type <id>` so Charter is asked for the right one. A refused record leaves the Mission's recorded
definition and its run as they were. A Mission that already records its definition keeps running from it.

`next` asks Charter about the step it is about to issue, for the Mission's type and that step's action, so whether
it refuses depends on what Charter says about that step. It asks before it records the step just completed or
advances the run, so a refused `next` leaves the run where it was. What happens before the question still happens:
a Mission's first `next` starts its run.

### When the activation no longer puts a Mission's type in force

When the live activation stops putting a Mission Type in force (Charter answers `CHARTER_MISSION_TYPE_NOT_IN_FORCE`
while the type is still in one of the activation's packs), creating a Mission of that type refuses. A Mission that
already exists continues under the definition recorded at its creation, with the gap stated: `next`,
`agent action implement` and `agent action review` warn with the code on stderr, the performer's prompt says that
no live governance is delivered, and `next --json` carries the gap as `governance_gap`. Putting the type back in force
restores live governance to Missions in flight.

`accept` and `consolidate` do not consult Charter, so they show no gap and behave as before.

Only this answer is a stated gap (the Operator's ruling on #8501). If the pack holding the type is removed from the
activation, or replaced by one without that type, Charter answers `CHARTER_MISSION_TYPE_NOT_FOUND`; if the step's
action is renamed, it answers `CHARTER_ACTION_NOT_FOUND`. Both still refuse, for a Mission in flight too, although
its recorded definition is intact.

### When Charter cannot be reached

`on_unavailable` is the project's statement about what work handed to a performer does when Charter gives no usable
answer. With `refuse`, nothing changes and the command says why. With `report`, the hand-off goes on without the
governance it is subject to, and both the performer's prompt and the operator are told.

`report` is a transitional arrangement for 4.0.0, kept as #8334 ships it. Work that goes on under `report` is not
shown to adhere to the project's governance: the governance information it required could not be obtained, so no
one checked the work against it. Read the warning and the prompt's `Governance: UNAVAILABLE` section as a record of
that gap, not as evidence of governed work.

`report` departs from Keystone decision D7, a discrepancy the Architect recorded in the disposition of
21 December 2026 (Wayfinder `docs/context/architect-disposition-2026-12-21-unavailable-provider-transitional.md`).
Under D7, Core owns the handling of operational failures and Charter owns what governance means, so Core may not
treat missing governance as an exemption. Spec Kitty adds no fallback governance of its own. Under Keystone ruling Q5
a temporary adaptation is retired when a corrected release is adopted: `report` goes when Wayfinder open decision
open-kitty/wayfinder#83 is decided, or when Charter publishes a policy for continuing without an answer, whichever
comes first.

---

## Refusal codes

| Code | What happened | What to do |
|---|---|---|
| `CHARTER_CLIENT_MISSING` | The `charter` extra is not installed, or the `spec-kitty` found first on your `PATH` is a copy without it. | Install with uv as in step 1 (`"spec-kitty-cli[charter]"`), after `pipx uninstall spec-kitty-cli` if pipx installed the CLI. |
| `CHARTER_NOT_CONFIGURED` | `SPEC_KITTY_CHARTER_URL` is not set, or the token file cannot be read. | Set the variables (step 2). |
| `CHARTER_POINTER_UNREADABLE` | `charter-service.json` is not valid JSON, lacks `activation_id` or `revision`, names an unknown `on_unavailable`, or holds an `activation_id` that a ledger row cannot carry. | Fix the file (step 3). |
| `CHARTER_NO_ANSWER` | The service did not answer: it is not running, the connection timed out (after 3 s to connect or 30 s to read), or it answered 5xx, 408 or 429. When creating a Mission, it also means the activation or its packs changed while the definition was read. | Start the service or check the URL, then rerun the command. |
| `CHARTER_CONTRACT_MISMATCH` | The service gave an answer the installed Charter client cannot read, or one that says it is incomplete. The message names the kind of answer and what was wrong with it, and the contract the service and the client are on. | If the two contracts differ, use a Spec Kitty release with a newer client, or a Charter service closer to the client's version. If they are the same, report it to Charter. |
| `CHARTER_DEFINITION_UNRECORDABLE` | The definition declares a field this Spec Kitty does not record (the message names it), names a file outside the directory Spec Kitty records it in, or supplies one file twice (two steps with one id, or a skeleton at a step prompt's path), so recording it would not record what Charter served. Nothing was written. | For a field Spec Kitty does not record, use a release that records it, or a version of the pack that does not declare it. Otherwise report it to whoever maintains the pack that holds the Mission Type. |
| `CHARTER_MISSION_TYPE_NOT_IN_FORCE` | The activation does not put this Mission Type in force. Creating a Mission of it refuses. A Mission that already exists continues under the definition recorded at its creation, with the gap stated: `next`, `agent action implement` and `agent action review` warn with this code, and the prompt says no live governance is delivered ([above](#when-the-activation-no-longer-puts-a-missions-type-in-force)). | Choose a Mission Type the activation adopts, or adopt it in Charter; adopting it again restores live governance to Missions in flight. |
| `MISSION_DEFINITION_GOVERNED` | `mission-type add`, or `mission-type record` with a `<path>`, in a connected project: Charter supplies its Mission Type definitions, so a local one is not used. Nothing was written. | Register the pack that holds the Mission Type with Charter and put it in force in the project's activation; then `spec-kitty mission-type list` shows it. To record into a Mission, omit the path (`spec-kitty mission-type record <mission>`). |
| `CHARTER_REFUSED` | Charter refused the request without a problem code of its own. `Unauthorized` means the service does not accept the token in `SPEC_KITTY_CHARTER_TOKEN_FILE`. | For `Unauthorized`, put the token the service was started with (`CHARTER_TOKEN`) in that file. Otherwise read the message. |
| `CHARTER_<PROBLEM>` | Charter refused the request with its own problem code, for example `CHARTER_ACTIVATION_NOT_FOUND`, or `CHARTER_MISSION_TYPE_NOT_FOUND` / `CHARTER_ACTION_NOT_FOUND` when the pack holding a Mission's type was removed or replaced, or a step's action renamed. These refuse for a Mission in flight too. | Read the message; correct the activation id or the activation in Charter. |

A refusal changes nothing in the project, apart from what a refused `next` records before it asks (above). The
command prints the code and message; with `--json`, `next` returns them in its JSON result.

When a step goes on with a stated gap instead (`CHARTER_MISSION_TYPE_NOT_IN_FORCE` for a Mission in flight, or
Charter unavailable under `"on_unavailable": "report"`), the warning is printed on stderr, and with `--json` the
result also carries it as `governance_gap`: `{"code": ..., "activation": ..., "detail": ...}`. The field is present
only when a gap applies, so a script reading stdout can tell governed work from work that went on without it.
