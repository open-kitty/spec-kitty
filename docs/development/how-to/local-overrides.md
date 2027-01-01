---
title: Local Overrides for Cross-Package Development
description: Dev-only patterns for editable installs of a sibling package, and why committing [tool.uv.sources] path overrides in pyproject.toml is prohibited.
doc_status: active
kind: How-To
updated: '2027-01-01T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Written for the Lead Developer reader.
---
# Local Overrides for Cross-Package Development

When working across `spec-kitty-cli` and a sibling package it consumes, such as
the generated client `openkitty-events-mission-write-client`, you may need an editable install of the sibling package so that local changes to one are
picked up by the other without
publishing intermediate releases.

> **Do NOT commit `[tool.uv.sources]` editable / path entries for these
> packages in `pyproject.toml`.** That committed override is exactly what
> got [PR #779](https://github.com/open-kitty/spec-kitty/pull/779)
> rejected: it masked a missing dependency in CI's clean-install
> environment and re-imposed cross-package release lockstep.

Instead, use one of the following dev-only patterns.

## Pattern A — ad-hoc editable installs

In your local `spec-kitty-cli` checkout's venv:

```bash
pip install -e <path to the client>
```

The editable installs override the wheel-installed copies for the current
venv only. Nothing is committed; `git diff` is empty.

When you're done, drop the editables and reinstall from the lockfile:

```bash
pip install --force-reinstall openkitty-events-mission-write-client
# or, with uv:
uv sync
```

## Pattern B — a personal `pyproject.local.toml`

Neither `uv` nor `hatch` reads a `pyproject.local.toml`; it is only a
personal, gitignored scratch file where you keep your override set so you
don't retype it. Apply it through Pattern A (or copy the entries into a
throwaway, uncommitted edit of `pyproject.toml` and revert before you commit).

```toml
# pyproject.local.toml — gitignored
[tool.uv.sources]
openkitty-events-mission-write-client = { path = "<path to the client>", editable = true }
```

`.gitignore` already excludes `pyproject.local.toml`, so the file itself can
never be committed.

## Work against an unreleased Charter

Core compares no Charter version, so a change on Charter's `main` or on a branch can be tried with Core before Charter
releases it. Do not ask for a release only to try the two together.

**The service.** In a `spec-kitty-charter` checkout, build the jar and start it on a port and a configuration root of
your own (Charter's guide *Run the service* gives the details; Java 25, and a token of at least 32 characters):

```bash
./gradlew :deployable:bootJar
CHARTER_TOKEN="$(cat <token file>)" java -jar service/deployable/build/libs/deployable-<version>-SNAPSHOT.jar \
  --configRootLocation=<scratch directory> --server.port=<free port>
```

Point Core at it with `SPEC_KITTY_CHARTER_URL` and `SPEC_KITTY_CHARTER_TOKEN_FILE`. The released client is enough for
everything the two contracts share.

**The client**, when you need an operation or a field the released client does not have. Charter builds its snapshot as a
development release (`0.4.0-SNAPSHOT` becomes `0.4.0.dev0`):

```bash
# in the spec-kitty-charter checkout
./gradlew :client-java:generatePythonClientPackage
python3 -I scripts/release/python-client-wheel.py client-java/build/generated/client-python-package \
  openkitty_charter_client openkitty-charter-client <existing directory>
# in the Core checkout
uv pip install <existing directory>/openkitty_charter_client-*.whl
```

Then run `.venv/bin/spec-kitty` or `uv run --no-sync`: a plain `uv run` puts the locked client back. Nothing is
committed. `pyproject.toml` and `uv.lock` keep naming a released client, which is what users install.

## CI guard

`tests/architectural/test_pyproject_shape.py` fails CI when the
**committed** `pyproject.toml` contains an editable / path source for any
package. The
guard exists specifically to prevent re-introducing the pattern that
contributed to PR #779's failure.

## Verification before pushing

```bash
# Confirm your changes don't add committed overrides:
git diff pyproject.toml | grep -E "openkitty-.*path"
# Expected: empty
```

If the grep finds a match, you committed a path source by accident. Move
it to your `pyproject.local.toml` (Pattern B) or drop it and use Pattern A
for the duration of your work.
