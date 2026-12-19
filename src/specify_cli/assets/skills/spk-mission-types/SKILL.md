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

## Built-In Types

- `software-dev`: default feature/change workflow with tasks and WP iteration.
- `research`: evidence-gathering workflow before or during product decisions.
- `plan`: planning-only workflow.
- `documentation`: documentation-oriented workflow.

`research` and `documentation` are **experimental** Mission types: known workflow gaps are tracked in #4221, #4034 and #4906; prefer `software-dev` for work you need to accept.
