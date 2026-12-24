# Lifecycle fixtures

Test fixtures for the recorded work-package lifecycle (Mission
`lifecycle-consumption-and-legality-01MAMSVZ`, WP01). They are test facts, not a Core runtime pin.

- `foundation/` is a pack root in the packs contract's layout: Open Packs
  `packs/foundation/{missions/software-dev,lifecycles,guards}` copied verbatim at `d9302ce`
  (foundation 4.1.0, open-kitty/open-packs#502 and #503; unchanged on `main` at `afe92a5`).
  `missions/renamed-dev/` is the same definition with the steps `implement` and `review` renamed
  `build` and `inspect` (its README says what differs).
- `research-inquiry/` is the Operation Crossroads specimen from Wayfinder
  (`docs/research/operation-crossroads-2026-12/probes/definitions/packs/crossroads-xdefs/` at
  `3e3f779`): the `research-inquiry` lifecycle and the two guards it names, copied verbatim, and the
  `architectural-research` Mission Type with `work_package_lifecycle: {lifecycle: research-inquiry}`
  added and its step prompts renamed from `.prompt.txt` to the `.prompt.md` paths it declares. Its
  states are not ones Events 12 records, so Core refuses it with `LIFECYCLE_NOT_RECORDABLE` (spec C-005).
