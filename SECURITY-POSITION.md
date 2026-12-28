# Security Position: Spec Kitty

**Last updated**: 2026-12-28

## Executive Summary

Spec Kitty core is a deterministic workflow CLI. It does not force external AI tools into unrestricted execution modes.

Spec Kitty ships no autonomous orchestrator and no external orchestration interface. The `spec-kitty orchestrator-api` interface was withdrawn on 2026-12-25 (#8569); an agent or tool drives Spec Kitty through the same ordinary CLI commands an operator uses.

## What Spec Kitty Core Does

1. Manages repository-native workflow artifacts and status transitions.
2. Creates and coordinates isolated worktree-based implementation flow.
3. Provides deterministic CLI command surfaces for plan/task/accept/merge operations.

## Security and Policy Boundaries

1. **No forced YOLO mode in core**: core does not set external AI CLI approval/sandbox/network flags.
2. **State authority in host CLI**: workflow mutations must go through host commands.
3. **No autonomous runtime in core**: Spec Kitty ships no autonomous orchestrator. The former external provider (`spec-kitty-orchestrator`) and `spec-kitty-mcp` are archived, and the `orchestrator-api` interface they used is withdrawn.
4. **One door for automation**: an agent or tool that automates Spec Kitty runs the ordinary CLI commands (with `--json` where it needs machine-readable output), under the same guards as an operator.
5. **No direct provider to SaaS write path**: observability is host-event driven.

## Enterprise Deployment Guidance

1. Run AI CLIs under organization-approved controls (approval mode, sandbox profile, network egress, credential scoping).
2. Treat any autonomous provider as a separately governed component.
3. Use repository/workstation controls appropriate for your environment (least privilege, isolated credentials, endpoint controls).

## Clarification

Historic concerns about bundled autonomous paths in earlier implementations are addressed: core host workflow lives in `spec-kitty`, which bundles no autonomous runtime and no external orchestration interface. The former external provider in `spec-kitty-orchestrator` is archived, and any autonomous driver you run is a separately governed component.

## Reporting a vulnerability

Report security issues privately, never in a public issue, discussion or pull request. Follow the [Open Kitty security policy](https://github.com/open-kitty/.github/blob/main/SECURITY.md#reporting-a-vulnerability): it gives the private route, what to include and what to expect.
