# Research Mission

Mission type for structured research workflows that produce findings, evidence, and
synthesized knowledge artifacts.

## Step order

```
scoping → methodology → gathering → synthesis → output → accept
```

Two checks of the method are practice: synthesis needs at least three kept
(documented, not excluded) sources, and the operator approves publication before
acceptance. The mission type declares no guard for either: the performer checks
them and the `accept` step confirms them.

**Spec Kitty 4.0.0rc9 and earlier** still enforce both through runtime events,
which Core after that release no longer waits for: they hold gathering until three
`source_documented` events are observed, and output until a
`publication_approved` gate event is recorded. On those releases the performer,
or its harness, emits one `source_documented` event per kept source and records
the `publication_approved` event once the operator approves publication. The
step guidance refers back here.

## Contents

- `research.mission-type.yaml` — The mission type: its steps in run order, the on-demand
  `retrospect` step, and each step's expected artifacts and references, and its role where set
- `steps/` — The step prompts (`<step>.prompt.md`) and guidelines (`<step>.guidelines.md`)
- `templates/` — Content scaffolds (spec, plan, tasks, data-model, task-prompt)
- `templates/research/` — Research-specific artifacts (evidence-log.csv, source-register.csv)
