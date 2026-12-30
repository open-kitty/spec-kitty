# Lifecycle fixtures

Test fixtures for the recorded work-package lifecycle (Mission
`lifecycle-consumption-and-legality-01MAMSVZ`, WP01). They are test facts, not a Core runtime pin.

- `foundation/` is a pack root in the packs contract's layout: Open Packs
  `packs/foundation/{missions/software-dev,lifecycles,guards}` copied verbatim at `d9302ce`
  (foundation 4.1.0, open-kitty/open-packs#502 and #503), except the `review-approved` guard and its
  entries on the moves out of `in_review`, which carry `review_states` as the released foundation does (open-kitty/open-packs#531).
  `missions/renamed-dev/` is the same definition with the steps `implement` and `review` renamed
  `build` and `inspect` (its README says what differs).
- `research-inquiry/` is the Operation Crossroads specimen from Wayfinder
  (`docs/research/operation-crossroads-2026-12/probes/definitions/packs/crossroads-xdefs/` at
  `3e3f779`): the `research-inquiry` lifecycle and the two guards it names, copied verbatim, and the
  `architectural-research` Mission Type with `work_package_lifecycle: {lifecycle: research-inquiry}`
  added and its step prompts renamed from `.prompt.txt` to the `.prompt.md` paths it declares. None
  of its states is one of the foundation's, and its steps move no work package.
