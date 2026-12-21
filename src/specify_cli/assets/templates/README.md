# Templates

Core's own scaffold templates: the few files Spec Kitty itself reads or installs.

| File | Read by |
|------|---------|
| `AGENTS.md` | `spec-kitty init` (the project's agent rules) |
| `claudeignore-template` | `spec-kitty init` (`.claudeignore`) |
| `vscode-settings.json` | command install for GitHub Copilot (`.vscode/settings.json`) |
| `occurrence-map-template.yaml` | the bulk-edit occurrence map (`specify_cli.bulk_edit.occurrence_map`) |
| `mission-tracer-files/` | the author-facing format of the Mission tracer files the retrospective reads |

Mission content templates come with each Mission Type's definition (Open Packs, or the
project's own `.kittify/mission-types/<id>/`); Core ships none. Analysis, architecture,
diagram, onboarding and triage templates are not Core's: they belong in Open Packs.
