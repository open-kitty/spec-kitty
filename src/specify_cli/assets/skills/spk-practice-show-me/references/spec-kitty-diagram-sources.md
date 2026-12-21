# Spec Kitty diagram sources

Load only the on-demand artifact summary needed for the visual. Run one include
per command:

```bash
spec-kitty charter context --include toolguide:mermaid-diagramming
spec-kitty charter context --include toolguide:plantuml-diagramming
spec-kitty charter context --include directive:USE_C4_MODEL_TECHNIQUES
spec-kitty charter context --include tactic:architecture-diagram-review-checklist
```

An included artifact is canonical guidance, but inclusion alone does not
activate it as binding governance. First load the current action context:

```bash
spec-kitty charter context --action <action> --mission-type <type> --json
```

Treat guidance as binding only when that action context or the project charter
activates it. Otherwise use it as optional advice.

The full guides are the Mermaid and PlantUML diagramming toolguides in Open
Packs; this skill does not bundle copies of them. Reach them through the
`toolguide:` includes above.

Use this skill's portable `assets/mermaid-theme-common-template.md` or
`assets/mermaid-theme-bluegray-conversation-template.md` as optional visual
baselines. The bundled themes mirror Spec Kitty's diagram theme templates;
repository parity tests prevent silent drift.
