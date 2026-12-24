---
name: spk-mission-types
description: "Explain Spec Kitty mission types, step contracts, action indices, and when to choose each mission workflow."
---

# spk-mission-types

Use this skill when the user asks which kind of mission to run or how mission
types differ.

## Workflow

1. Identify the requested work: software change, standalone planning,
   documentation, research, or custom/team workflow.
2. Compare available mission types before creating new process.
3. A Mission Type is defined by the project or its governance provider, not
   by Spec Kitty; read the definition the Mission recorded for its steps.

## Boundary

Mission types define workflow behavior. Skills explain how to operate that
behavior; they do not redefine the mission DAG.

## Available Types

Spec Kitty bundles no Mission Type. `spec-kitty mission-type list` shows the
types a Mission can be created from: in a governed project, the ones its Charter
activation puts in force (`mission-type add` refuses there); otherwise the ones
the project supplies. Open Packs (`open-kitty/open-packs`) publishes common
definitions a project can supply.
