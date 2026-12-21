---
affected_files: []
cycle_number: 2
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-21T09:04:13Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP11
---

# WP11 review cycle 2 (reviewer-renata, 2026-12-21)

Verdict: changes requested. One item blocks.

Every cycle-1 item is fixed and checked first-hand:

- **Blocking items from cycle 1:**
  - `upgrade-floor.md` no longer names any removed command, and the languages section is
    scoped to releases before 4.0.0.
  - The retrospective-learning-loop page is retired in place.
  - The `docs/context/README.md` index entries are corrected.
  - `make sync-packs` is gone from all three maintainer pages, and the consumer-census page
    matches `scripts/ci/consumer_census.py` (`src/**` only, the `lifecycle.py` pin).
- **Changelog:**
  - `/spec-kitty.charter` and the `spec-kitty-charter` skill have an entry.
  - Research scaffolding has an entry.
  - There is an internal calibration fragment.
- **Other pages and strings:**
  - In the 04 mapping, Loop B now names the recorded prompt, and Loop C is current with the
    old loops marked historical.
  - The how-to's step-guard pairs match `runtime_bridge_cores.py:804-808`.
  - The `MISSION_NOT_FOUND` row now covers both cases.
  - The Pack skill wording is fixed in the source page and in the regenerated `execution.yml`.
  - `from-charter-2x` and `charter-pack-cutover` are retired.
- **Keeping `mission-type-flag-deprecation.md` active is right.**
  `selector_resolution._doc_path_for` still links the live `--mission` deprecation warning to
  it, and the removed-command lines are gone.
  - Optional, not required: the page still lists `spec-kitty lifecycle specify`, which is not
    in the CLI tree (this predates WP11), and its banner still says "not the current 3.2 happy
    path".

## Blocking

1. **`incumbent_notice.GUIDE` points at a URL that the docs site will not serve**
   (`src/specify_cli/upgrade/incumbent_notice.py`, `GUIDE = "https://open-kitty.github.io/spec-kitty/guides/how-to/installation/upgrade-to-4-0.html"`).
   - The site (Astro/doc-kitty, `site/astro.config.mjs`) publishes pages at directory URLs.
     For example, `site/legacy-redirects.json` maps
     `/guides/how-to/installation/upgrade-project.html` to
     `/guides/how-to/installation/upgrade-project/`, and the config's own redirects target
     `/spec-kitty/architecture/retrospective-learning-loop/`.
   - `.html` routes exist only as stubs generated for the legacy routes in
     `site/url-baseline.txt`. `upgrade-to-4-0` is a new page and is not in that file, so
     `…/upgrade-to-4-0.html` has no stub and will 404.
   - This string is the one pointer the FR-008 notice gives, printed at the moment of change,
     and in `--json` output as `incumbent_notice_guide`.
   - Fix: use `https://open-kitty.github.io/spec-kitty/guides/how-to/installation/upgrade-to-4-0/`.
     Also correct the code comment. `test_incumbent_notice.py` compares against the constant,
     so no test needs to change.
