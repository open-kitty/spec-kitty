---
title: Core package and layer map
description: "A derived view of Spec Kitty Core's packages and their import direction, as the enforced pair (pyproject.toml and the layer-rule tests) defines them."
doc_status: active
kind: Reference
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/system-architect
  guidance_text: Read this for Core's package set and import direction; on any conflict the enforced pair wins.
- profile: internal/lead-developer
  guidance_text: Check here which package a new module belongs in and which way its imports may point.
---
# Core package and layer map

This page is a **derived view** of how Core's code is divided. It is not an authority: the
enforced pair below is, and on any conflict the enforced pair wins. The ecosystem around Core
(Charter, Events, Open Packs, the actors and their responsibilities) is described in
Wayfinder ([`open-kitty/wayfinder`](https://github.com/open-kitty/wayfinder)), not here.

## The enforced pair

- **Module inventory**: `pyproject.toml` `[tool.hatch.build.targets.wheel].packages`, checked by
  `tests/architectural/test_pyproject_shape.py`.
- **Import direction**: the `landscape` fixture in `tests/architectural/conftest.py` and
  `tests/architectural/test_layer_rules.py` (pytestarch `LayerRule`s, the `TestLayerCoverage`
  meta-tests, and the `mission_runtime` and `runtime` subpackage allowlists).

## Packages

| Package | Holds |
|---|---|
| `kernel` | Foundation primitives (clock, paths, atomic writes, git topology). The root layer: it imports none of the others. |
| `runtime` | The canonical Mission control loop (`runtime/next/`). |
| `mission_runtime` | The artifact-placement seam (`PlacementSeam`, its resolver port, identity, lifecycle phase). |
| `specify_cli` | The top adapter and application layer: the CLI, status, lanes, workspaces, consolidation, migrations and the governance provider seam. |

## Import direction

```
kernel <- {runtime, mission_runtime} <- specify_cli
```

`runtime` and `mission_runtime` both import `specify_cli`; their allowlists bound which
first-level subpackages they reach, not how many imports do, so the last step of the chain
holds only up to them.

Charter is not a layer. Core reaches the Charter service only through its provider seam
(`specify_cli.core.governance_provider`, `specify_cli.core.charter_provider`) and the
`openkitty-charter-client` package; see [Context: Charter](../../context/charter.md).

## Other views

- Component view of Core (C4 level 3): [`../diagrams/03_components/README.md`](../diagrams/03_components/README.md)
- Implementation mapping: [`../04_implementation_mapping/README.md`](../04_implementation_mapping/README.md)
