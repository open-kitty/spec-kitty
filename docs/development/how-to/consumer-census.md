---
title: 'Consumer census: keep CI fan-out honest'
description: What the committed consumer census is, when its CI gates go red, how to regenerate it with --write or --check, and how to fix an unrouted consumer.
doc_status: active
kind: How-To
updated: '2026-10-19T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
---
# Consumer census: keep CI fan-out honest

The consumer census, `.github/ci-consumer-census.json`, records which test module
consumes which `src/**` path. It is built by `scripts/ci/consumer_census.py` from a static
scan of test imports (including dynamic `importlib.import_module("...")` string literals)
resolved to their `src/**` files.

Since 4.0.0 the census records no pack paths: Core no longer ships, pins or reads packs, so
the runtime half that captured `packs/built-in/missions/**` reads, the pack fan-out groups and
`make sync-packs` are gone (Mission `core-consumes-only-01MA3P9W`).

## When it goes red

- **Stale census.** The `architectural-fast` job runs `consumer_census.py --check` on
  every PR. It fails when a new or changed consumer is not reflected in the
  committed file.
- **Unrouted consumer.** `tests/architectural/test_consumer_census_routing.py` fails
  when a recorded consumer (the historical pin `cli/commands/lifecycle.py → agent`) is no
  longer selected for its test module by the router and registry.
- **Module missing from its fan-out group.** `tests/ci/test_fanout_derivation.py`
  fails when the census derives a module for a group but the module is in neither
  `GROUP_MODULE_FANOUT` nor `FANOUT_ALLOWLIST` (`scripts/ci/gate_selection.py`).

## Regenerate

```bash
python scripts/ci/consumer_census.py --write   # rebuild and write the artifact (about 25 s)
python scripts/ci/consumer_census.py --check   # exit 1 if the committed file is stale
```

Commit the regenerated file with the change that caused it.

## Fix a red

1. Read the failure: it names the source path and the consuming module.
2. For an unrouted consumer, add the path to the matching group's router glob in
   `ci-router.yml`.
3. For a module-missing red, open the census `via` evidence for that module. If its
   tests assert on the shipped content, add the module to `GROUP_MODULE_FANOUT`.
   If the read is incidental (a fixture or side effect), add it to `FANOUT_ALLOWLIST`
   with a one-line reason.
4. Re-run `--write`, then the two tests above.

The census covers source paths only. The `uv.lock` route to the `upgrade`
and `status` shards lives in `DEPENDENCY_MODULE_FANOUT` (`scripts/ci/gate_selection.py`),
outside the census, because a lock file has no test consumer to derive (#6238).
