# Functional milestones for Core: existing set plus CANDIDATES (the candidates are not yet approved)

The Operator's direction (21 Dec): close milestones #16, #15, #12, #8 and #4, and move entirely to functional milestones. Release timing moves to GitHub Projects or the docsite planning pages, not milestones. Every open issue gets exactly one functional milestone. An issue that fits none is a close candidate, or it shows that a new functional milestone is needed.

## Existing (created 21 Dec)
- M1 Core consumes governance (4.0.0rc10). Done when #8393 is merged, Core runs on the rc.7 Charter client, declared requirement kinds are consumed (#8389), and the stated transitional limitations are recorded.
- M2 Governed Charter integration qualified (4.0.0). Done when Core passes the governed Charter integration qualification and no open P0 Bug remains.
- M3 Missions land honestly. Done when a Mission plans, implements, reviews, consolidates or PR-lands, and records its landing, on every supported topology, target and clone arrangement, using spec-kitty commands alone. This covers checkout ownership, Op-record placement, backfill, the commit surface, status, lanes, worktrees and consolidation.
- M4 Review and approval say what happened. Done when approvals, review independence, guards, force, attestations and post-merge review record the review actually performed, and every legitimate case has an unforced route.
- M5 Upgrade and project identity. Done when every project state is identified and has a supported upgrade, migration or salvage route.
- M6 Release and distribution integrity. Done when release artefacts, tags, checksums, install routes and packaging are reproducible and verifiable, and cannot resolve foreign packages.
- M7 Successor architecture. Done when Keystone D8 definition-driven execution (lifecycles, steps, guards, gates from definitions) and Events-service integration (status read/write API, event-native core) are in place. Not a 4.0.0 gate.

## CANDIDATES (proposed; the Operator approves before creation)
- M8 CI and verification tell the truth. Done when every CI gate and lane runs what it claims, every red is escalated, routing has no holes, and every test can fail when the product breaks. This covers CI topology, the nightly, flakiness, vacuous tests, coverage and Sonar.
- M9 Agent harnesses and skills. Done when each supported agent harness installs, renders and runs the Mission loop, with no writes outside the project, and deprecated harnesses are marked. This covers skills, command rendering and new-harness support.
- M10 Cross-platform parity. Done when the CLI keeps the same guarantees on Windows and macOS as on Linux (paths, encodings, shells, locks).
- M11 Operator experience and authoring. Done when CLI messages, remedies, help, docs and Mission-authoring steps lead an operator to the next correct action without dead ends. This covers usability, docs and onboarding.
- M12 Maintainable core. Done when Core's structural liabilities have been assessed and either retired, remediated or explicitly accepted. Retained architectural constraints and verification mechanisms protect identifiable, relevant guarantees without obstructing legitimate evolution. (Revised by the Operator on 21 Dec 2026. Disposition principles: challenge whether a mechanism is needed before improving it; retiring an unnecessary ratchet is a valid outcome; delete unnecessary code before improving its coverage, typing or structure; preserve guarantees, not necessarily their incumbent implementations; add no replacement enforcement by default; counts and ratchet values inform the assessment but are not completion criteria. An issue's presence in M12 commits no one to its originally proposed solution.)

Guidance: prefer M1–M7 when the issue is about that capability. Use M8–M12 for the rest. Use "close" (with a reason) for items that are superseded, delivered, duplicate, retired-surface, or stale ideas with no realistic functional home. Use "NEW:<name>" only when none fits, and give a Done-when line.
