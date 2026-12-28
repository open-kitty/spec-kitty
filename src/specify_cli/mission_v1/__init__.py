"""``specify_cli.mission_v1`` -- the Mission event log module.

Only :mod:`specify_cli.mission_v1.events` lives here now: the name of a
Mission's ``mission-events.jsonl`` and its commit. The provisional
``emit_event`` writer and its ``MissionNextInvoked`` row are retired
(Operator ruling, Decision Moment 01MASGC7MC7G20RYWWD1AMAYW4); the log holds
the Mission's progression record (``runtime/next/progression_record.py``).

The mission-DSL v1 state machine that used to share this package
(``compat`` / ``runner`` / ``guards`` / ``schema``, backed by the
``transitions`` library) was retired in mission
``dead-port-disposition-01M1TZVN``; git history before that mission carries
the full implementation. The package name is kept (decision OD4 of that
mission) because relocating ``events`` would touch the runtime consumers
above, their seam test, and the runtime import ledger for no behavioural
gain.

Importing this package must stay side-effect free and must never pull the
retired stack (or its transitive ``six``) back in --
``tests/specify_cli/mission_v1/test_import_hygiene.py`` pins that invariant.
"""
