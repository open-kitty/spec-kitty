---
title: Run the External Orchestrator
description: Try the experimental spec-kitty-orchestrator integration with spec-kitty orchestrator-api, and know why it cannot complete acceptance on 4.0.0.
doc_status: active
kind: How-To
updated: '2026-12-21T00:00:00Z'
audience:
- profile: external/architect-evaluator
  guidance_text: Written for the External Architect Evaluator reader.
related:
- guides/how-to/collaboration/build-custom-orchestrator
---
# Run the External Orchestrator

This guide describes running `spec-kitty-orchestrator` against a Mission managed by
`spec-kitty`: one agent implements, another reviews, and Spec Kitty remains the
workflow host.

## Status for 4.0.0: experimental and unqualified

The external Orchestrator is **not a supported automation route for Spec Kitty 4.0.0**.
No release of `spec-kitty-orchestrator` has been verified as compatible with this
release, and the one checked cannot bring a Mission through acceptance.

**Reproduced limitation.** On 4.0.0rc9 with `spec-kitty-orchestrator` 0.1.3 (commit
`55df93b`), `spec-kitty accept --mission <m>` refuses the Mission with
`REVIEW_NOT_INDEPENDENT`. It has one cause: the Orchestrator records one identity
(tool `spec-kitty-orchestrator`, with no profile or model) for both the implementer
and the reviewer, so the reviewer cannot be shown to be someone other than the
implementer. Its move from `in_review` straight to `done` is not a cause: an unforced
`in_review -> done` counts as the approval, and with distinct recorded identities the
same move raises no independence refusal.

Spec Kitty requires the approver to be a distinct identity from the
implementer of record (see `REVIEW_NOT_INDEPENDENT` in the
[Orchestrator API Reference](../../../api/orchestrator-api.md)). That requirement is
not relaxed for the external Orchestrator, and no attestation lifts it. A reviewer
distinct only by its self-declared profile is admitted, and reported as distinct; its profile is self-declared, not
independently verified.

**What is historical and what is verified.** The workflow below records how the
external Orchestrator was used with earlier Spec Kitty releases. It is kept for
reference, not as a description of a working 4.0.0 setup: none of it is verified as
compatible now. The Orchestrator's future role, and the technology chosen for it,
belong to a later architectural assessment, not to the 4.0.0 release.

**The integration surface.** What Spec Kitty does commit to is the host contract,
`spec-kitty orchestrator-api` ([reference](../../../api/orchestrator-api.md)): host
workflow state is owned by `spec-kitty`, and an external provider changes it only
through that contract. A provider that wants its Missions accepted must record each
review approval (a move into `approved`, or an unforced move from `in_review` to
`done`) under a reviewer identity that differs from the implementer's. To write such
a provider, see
[How to Build a Custom Orchestrator](build-custom-orchestrator.md).

**Caution.** The independence check compares the recorded identity strings, nothing
more. A provider that records distinct labels for the implementer and reviewer roles
passes it without any independent review having taken place. Meeting the check is
not evidence that an independent review happened.

## Historical workflow (unverified on 4.0.0)

The rest of this page describes the earlier workflow. Expect the acceptance step to
refuse as described above.

### Prerequisites

- `spec-kitty` installed and available on `PATH`
- a host-compatible `spec-kitty-orchestrator` build installed and available on `PATH`
- A prepared mission (`spec.md`, `plan.md`, `tasks.md`, and `tasks/WP*.md`)
- At least one supported agent CLI installed
- A clean enough git repository for worktree creation

### Version compatibility

The orchestrator is published on
[PyPI as `spec-kitty-orchestrator`](https://pypi.org/project/spec-kitty-orchestrator/).
No published version is verified as compatible with Spec Kitty 4.0.0. A passing
`contract-version` check (step 1) says the host contract can be queried; it does not
say the provider's runs will pass acceptance.

### Install from PyPI

Use `pipx` for an isolated command-line install:

```bash
pipx install spec-kitty-orchestrator
```

If you already have it installed:

```bash
pipx upgrade spec-kitty-orchestrator
```

If you prefer `uv` tool management:

```bash
uv tool install spec-kitty-orchestrator
```

Or upgrade an existing uv-managed install:

```bash
uv tool upgrade spec-kitty-orchestrator
```

Then verify the installed console script:

```bash
spec-kitty-orchestrator --help
spec-kitty-orchestrator orchestrate --help
```

If the command is not found, you installed into a Python environment whose
script directory is not on `PATH`. Activate that environment or install from
the environment where you run Spec Kitty.

The source repository is
[`spec-kitty/spec-kitty-orchestrator`](https://github.com/spec-kitty/spec-kitty-orchestrator)
if you want to inspect code, issues, or release history. Do not install from
GitHub unless you are intentionally testing unreleased provider changes.

Run the rest of this guide from your Spec Kitty project root.

For the common "Claude implements, Codex reviews" workflow, install and
authenticate both CLIs before starting:

```bash
claude --version
codex --version
```

### 1. Verify the Host Contract

```bash
spec-kitty orchestrator-api contract-version
```

Expected result:

- `success: true`
- `data.api_version` is present
- `data.min_supported_provider_version` present

Do this before debugging provider behavior. If the host contract cannot be
queried, the external orchestrator cannot safely mutate mission state.

### 2. Choose Implementer and Reviewer Agents

The most common pairing is Claude Code for implementation and Codex for review:

```bash
spec-kitty-orchestrator orchestrate \
  --mission 034-my-feature \
  --impl-agent claude-code \
  --review-agent codex \
  --max-concurrent 1 \
  --dry-run
```

Useful pairings:

| Implementer | Reviewer | When to use |
|---|---|---|
| `claude-code` | `codex` | Default local automation: broad implementation, a different review agent. |
| `codex` | `claude-code` | Codex implementation with Claude review. |
| `claude-code` | `opencode` | Only when OpenCode has a working local model/provider config. |

`--max-concurrent 1` is a conservative first run. Increase it after the first
mission succeeds and your agents handle parallel work safely.

### 3. Run a Dry Run

```bash
spec-kitty-orchestrator orchestrate \
  --mission 034-my-feature \
  --impl-agent claude-code \
  --review-agent codex \
  --max-concurrent 1 \
  --dry-run
```

Use this to validate configuration before mutating WP lanes.

### 4. Start Orchestration

```bash
spec-kitty-orchestrator orchestrate \
  --mission 034-my-feature \
  --impl-agent claude-code \
  --review-agent codex \
  --max-concurrent 1
```

Historically, the orchestrator loop ran these steps:

1. Read ready WPs via `list-ready`.
2. Claim/start via `start-implementation`.
3. Prepare a usable WP worktree and run the implementation agent there.
4. Transition to `for_review`.
5. Run the reviewer.
6. Claim `in_review`.
7. Transition to `done` on approval with review evidence, or back to `in_progress` for rework.

Step 7 is where 0.1.3 departs from what acceptance needs: it records the same
identity for implementer and reviewer, whichever agents you chose in step 2. The move
from `in_review` to `done` itself counts as the approval.

The host returns the intended workspace path. The provider must ensure that
path exists and is usable before spawning an agent. The host remains the source
of truth for lane events.

### 5. Monitor or Recover

```bash
spec-kitty-orchestrator status
spec-kitty-orchestrator resume
spec-kitty-orchestrator abort --cleanup-worktrees
```

Use `resume` after interruption. Use `abort --cleanup-worktrees` to remove the
provider-local run state. This does not rewrite the mission event log.

Agent logs are written under:

```text
.kittify/logs/
```

### 6. Confirm Host State

```bash
spec-kitty orchestrator-api mission-state --mission 034-my-feature
```

This is the authoritative source of lane state.

### 7. Accept and Merge After Orchestration

If your workflow separates orchestration from merge, finish with the normal
accept/merge process:

```bash
spec-kitty orchestrator-api accept-mission \
  --mission 034-my-feature \
  --actor spec-kitty-orchestrator
```

On 4.0.0rc9 with `spec-kitty-orchestrator` 0.1.3 this refuses with
`REVIEW_NOT_INDEPENDENT`, as `spec-kitty accept --mission 034-my-feature` does.
The work packages have to be reviewed and approved again by a reviewer with another
recorded identity (`--agent <tool>:<model>:<profile>`) before the Mission can be
accepted.

### Troubleshooting

#### `No such command 'orchestrate'`

Expected for `spec-kitty` core CLI. Use:

- `spec-kitty-orchestrator orchestrate ...` for the external runtime
- `spec-kitty orchestrator-api ...` for host state operations

#### Contract mismatch

If `contract-version` returns mismatch, the host and the provider cannot talk to each
other. No provider version is verified as compatible with 4.0.0, so upgrading may not
help.

#### Policy validation failures

Mutation calls may fail with `POLICY_METADATA_REQUIRED` or `POLICY_VALIDATION_FAILED`. Ensure the provider sends required policy fields and does not include secret-like values.

#### OpenCode exits before review

If an OpenCode-backed run blocks with an error such as `Model not found`, fix
the local OpenCode provider/model configuration and rerun. The orchestrator
will surface the agent error, but it cannot repair an unavailable model.

#### Protected branch commit errors

Status-writing commands should run through orchestrator-managed worktrees, not
directly on protected `main`. If a custom provider invokes `append-history`
from `main`, the host may reject the commit. Use a lane/worktree branch for
mutation calls.

## See Also

- [Orchestrator Quickstart](../../tutorials/orchestrator-quickstart.md)
- [Orchestrator API Reference](../../../api/orchestrator-api.md)
- [How to Build a Custom Orchestrator](build-custom-orchestrator.md)
