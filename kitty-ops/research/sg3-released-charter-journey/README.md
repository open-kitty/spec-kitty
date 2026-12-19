# SG-3 released-Charter journey harness

Saved from SG-3's session before its environment shut down (2026-12-19), so a successor can run the
governed Core journey against the released Charter service once `service-v0.1.0-rc.6` (jar only) is published.

- `run_released_journey.sh <service command…>`: starts the service with a fresh token and config root
  (packs copied from `$SCRATCH/live/charter/packs`: Open Packs 4042b7c, pack_level built-in), establishes
  activation `sg3-rel` over `built-in` with preset `minimal`, installs `$CORE_WHEEL[charter]` from
  `https://open-kitty.github.io/spec-kitty/simple/` with pip, runs `journey.py`, stops the service and
  runs the stopped-service checks.
- `journey.py`: prints one PASS or GAP line per check (governed create with provenance, governance on
  discovery/specify/plan, `qa` refused `CHARTER_MISSION_TYPE_NOT_IN_FORCE`, `CHARTER_CLIENT_MISSING`
  without the client, ungoverned project unaffected, service stopped -> `CHARTER_NO_ANSWER` with HEAD
  unchanged, query-mode `next` and status still work).

Dry run against a local build of the rc.5 tag passed all checks (2026-12-18). Gaps: Core-side ->
`status:triage` issue in open-kitty/spec-kitty; Charter-side -> dispatcher (relay only).
