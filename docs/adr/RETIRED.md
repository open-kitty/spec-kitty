---
title: Retired architectural decision records
description: 'ADRs retired from docs/adr because they decide responsibilities Core no longer has: where each one last lived in Git and what succeeds it.'
doc_status: active
kind: Reference
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/system-architect
  guidance_text: Written for the System Architect reader.
---

# Retired ADRs

Operation Alexandria (Mission `core-docs-alexandria-01MAQJEF`) retired these ADRs from `docs/adr/` because they decide hosted, tracker, sync, governance, doctrine, pack or Events-service responsibilities that Core no longer has. Each one is preserved in Git: read it with `git show e1ff192f:docs/adr/<path>`, or on GitHub at `open-kitty/spec-kitty@e1ff192f`.

A retained ADR that links to one of these keeps the link as a permalink at that commit.

| ADR | Path (under `docs/adr/`) | Recoverable at | Successor |
|---|---|---|---|
| 2026-01-27-11 Dual-Repository Pattern for Private spec-kitty-events Dependency | `2.x/2026-01-27-11-dual-repository-pattern.md` | `e1ff192f` | ADR [2026-02-11-6](2.x/2026-02-11-6-pypi-exact-pinning-for-spec-kitty-events.md) |
| 2026-01-27-12 Two-Branch Strategy for SaaS Transformation | `2.x/2026-01-27-12-two-branch-strategy-for-saas-transformation.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-02-11-1 Docker-Sandboxed Agent Execution | `2.x/2026-02-11-1-docker-sandboxed-agent-execution.md` | `e1ff192f` | — |
| 2026-02-11-3 Entire.io Checkpoint Import for Session History Interoperability | `2.x/2026-02-11-3-entire-checkpoint-import-interoperability.md` | `e1ff192f` | — |
| 2026-02-11-5 Task-Tracker-Agnostic Connector Architecture | `2.x/2026-02-11-5-task-tracker-agnostic-connector-architecture.md` | `e1ff192f` | ADR [2026-12-17-1](4.x/2026-12-17-1-the-tracker-integration-is-retired.md) |
| 2026-02-27-1 CLI Tracker Surface Gated by SaaS Sync Flag | `2.x/2026-02-27-1-cli-tracker-surface-gated-by-saas-sync-flag.md` | `e1ff192f` | ADR [2026-12-17-1](4.x/2026-12-17-1-the-tracker-integration-is-retired.md) |
| 2026-02-27-2 Host-Owned Tracker Persistence Boundary | `2.x/2026-02-27-2-host-owned-tracker-persistence-boundary.md` | `e1ff192f` | ADR [2026-12-17-1](4.x/2026-12-17-1-the-tracker-integration-is-retired.md) |
| 2026-02-27-3 SaaS Tracker Integration via Existing Connectors Journey | `2.x/2026-02-27-3-saas-tracker-integration-via-existing-connectors-journey.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-04-04-1 Tracker Binding Context Is Discovered, Not User-Supplied | `3.x/2026-04-04-1-tracker-binding-context-is-discovered-not-user-supplied.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-04-06-2 ADR: Connector Installation, User Link, and Resource Mapping Separation | `3.x/2026-04-06-2-connector-auth-binding-separation.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-04-06-3 ADR: GitHub App Installation Identity Is Provider-Authoritative; Nango Is Secondary | `3.x/2026-04-06-3-github-app-installation-authority.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-04-09-2 CLI-to-SaaS Authentication Is Browser-Mediated OAuth, Not Password Login | `3.x/2026-04-09-2-cli-saas-auth-is-browser-mediated-oauth-not-password.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md); Core ships nothing hosted (#6164) |
| 2026-04-11-1 SaaS Rollout Gate and Hosted Readiness Split | `3.x/2026-04-11-1-saas-rollout-and-readiness.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md); Core ships nothing hosted (#6164) |
| 2026-04-19-1 CLI Auth Uses Browser-Mediated OAuth With Encrypted File-Only Session Storage | `3.x/2026-04-19-1-cli-auth-uses-encrypted-file-only-session-storage.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-04-21-1 Private Teamspace and Repository Sharing Boundary | `3.x/2026-04-21-1-private-teamspace-and-repository-sharing-boundary.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-04-26-2 ADR: Centralized Auth Transport Boundary | `3.x/2026-04-26-2-auth-transport-boundary.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-05-18-2 ADR 2026-05-18-2 — DELETE specify_cli.auth.transport (deferred to Robert) | `3.x/2026-05-18-2-delete-specify-cli-auth-transport.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-06-30-1 ADR: Sync Daemon Identity Contract and Cleanup Classification | `3.x/2026-06-30-1-sync-daemon-identity-and-cleanup-classification.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md); Core ships nothing hosted (#6164) |
| 2026-08-09-1 ADR: One Project UUID Owns One Sync Store and One Consent Decision | `3.x/2026-08-09-1-project-sync-store-boundary.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md); Core ships nothing hosted (#6164) |
| 2026-09-26-3 ADR: hosted interaction is opt-in, twice, with no packaged endpoint | `3.x/2026-09-26-3-hosted-interaction-opt-in.md` | `e1ff192f` | ADR [2026-10-06-1](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md) |
| 2026-02-23-1 Doctrine Artifact Governance Model | `2.x/2026-02-23-1-doctrine-artifact-governance-model.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-02-23-2 Living Glossary Context and Curation Model | `2.x/2026-02-23-2-living-glossary-context-and-curation-model.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-03-25-1 ADR: Glossary Primitive Type Ownership and the Kernel Package | `2.x/2026-03-25-1-glossary-type-ownership.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-04-08-4 ADR 4 (2026-04-08): Charter and Doctrine Are Not Init-Time Concerns | `3.x/2026-04-08-4-charter-doctrine-not-init-time.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-04-15-2 ADR 2026-04-15-2: Explicit Empty Charter Selections Remain Empty | `3.x/2026-04-15-2-explicit-empty-charter-selections-remain-empty.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-04-17-1 Charter Synthesizer — Adapter Seam and Provenance Identity | `3.x/2026-04-17-1-charter-synthesizer-adapter-seam.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-04-17-2 Charter Synthesizer — Atomicity via Stage + Ordered Promote + Manifest-Last Commit | `3.x/2026-04-17-2-charter-synthesizer-atomicity.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-04-22-5 Glossary Chokepoint p95 Latency Measurement | `3.x/2026-04-22-5-glossary-chokepoint-p95-measurement.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-05-12-2 PROPOSAL: Charter-content encoding chokepoint location (WP06) | `3.x/2026-05-12-2-wp06-charter-encoding-chokepoint-PROPOSED.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-05-16-1 ADR: Doctrine Layer Merge Semantics — Field-Level Merge with Collision Warnings | `3.x/2026-05-16-1-doctrine-layer-merge-semantics.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-05-18-1 ADR-8: Monorepo charter scope via `CharterScope` abstraction | `3.x/2026-05-18-1-monorepo-charter-scope.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-05-24-1 ADR: Charter Freshness UX Contract | `3.x/2026-05-24-1-charter-freshness-ux-contract.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-05-24-2 ADR: Pack Augmentation Vocabulary — `overrides` and `enhances` as Declarative Fields | `3.x/2026-05-24-2-pack-augmentation-vocabulary.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-05-24-3 ADR: `shipped` → `built-in` Vocabulary Cutover for Doctrine Layer Label | `3.x/2026-05-24-3-shipped-to-built-in-cutover.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-07-15-1 ADR: Doctrine Offers, Charter Activates, Runtime Consumes Only Activated (default-charter provisioning) | `3.x/2026-07-15-1-doctrine-offers-charter-activates-runtime-consumes.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-18-1 ADR: charter.yaml is the authoritative structured source; charter.md is a curated companion; retire the prose→triad extractor | `3.x/2026-07-18-1-charter-yaml-authoring-authority-and-extractor-retirement.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-21-1 in_tension_with and reconciles_tension DRG edges (retiring opposed_by) | `3.x/2026-07-21-1-in-tension-with-drg-edge.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-21-2 ADR: promote the glossary to a first-order doctrine artefact (GLOSSARY_PACK kind), retire the runtime glossary, and deliver terminology enforcement as an executable ASSET gate | `3.x/2026-07-21-2-glossary-first-order-doctrine-artefact.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-22-1 ADR: gate bindings reuse `mission_step_contract` — the content-vs-relationship principle | `3.x/2026-07-22-1-gate-binding-content-vs-relationship.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-26-1 ADR: DRG edges are the canonical artefact-relationship authority; inline `references:` blocks are pre-DRG residue to be migrated and retired | `3.x/2026-07-26-1-drg-edges-are-the-canonical-relationship-authority.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-26-2 ADR: doctrine artefacts live at `<type>/<pack>/[<category>/]<name>` — misplacement is an error, not invisibility | `3.x/2026-07-26-2-doctrine-artefact-pack-layout-convention.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-07-26-3 ADR: a signed `impacts` edge subsumes `in_tension_with` — one relation, sign carries the direction of effect | `3.x/2026-07-26-3-impacts-edge-subsumes-in-tension-with.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-07-28-1 ADR: doctrine context is delivered as navigable links, not inlined bodies — `when`/`reason` carry the fetch guidance | `3.x/2026-07-28-1-progressive-disclosure-of-doctrine-context.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-08-02-1 ADR: Charter-Wheel Assessment — Extractable in Principle, Cut Over Kernel→Doctrine→Charter as One No-Partial Follow-On | `3.x/2026-08-02-1-charter-wheel-assessment.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-08-16-1 ADR: Unify Pack Metadata on a Single Manifest — Enumerated Constituents + Delegated Lineage | `3.x/2026-08-16-1-pack-metadata-manifest-unification.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-08-16-2 ADR: Open-packs Is the Source of Truth for Built-in Doctrine; Core Pins and Fetches It (amended) | `3.x/2026-08-16-2-open-packs-is-source-of-truth-for-built-in-doctrine.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-08-16-3 ADR: spec-kitty-internal Is One Public Org Pack, Consumed via the Org Tier, Never Force-Shipped | `3.x/2026-08-16-3-spec-kitty-internal-is-a-public-org-pack-not-force-shipped.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-09-21-1 ADR: kebab-case canonical doctrine artifact slug — id/slug decoupling, single slug authority, manifest-driven bundle validation | `3.x/2026-09-21-1-kebab-canonical-doctrine-artifact-slug.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-09-27-1 ADR: pack skills — share and co-maintain agent commands through charter packs | `3.x/2026-09-27-1-pack-skills-share-commands-through-charter-packs.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-09-29-1 ADR: Catalog languages — four states and the reserved unknown value | `3.x/2026-09-29-1-catalog-languages-states-and-reserved-unknown.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-10-03-1 ADR: replace charter reads and writes through a staged Java service strangler | `4.x/2026-10-03-1-charter-read-write-service-strangler.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-10-05-3 ADR: org packs ship their own built-in override sanction | `4.x/2026-10-05-3-org-packs-ship-their-builtin-override-sanction.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-10-06-2 ADR: charter offering, active charter and activation presets | `4.x/2026-10-06-2-charter-offering-active-charter-and-activation-presets.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-10-11-2 ADR: a Charter Pack declares its level in pack.yaml | `4.x/2026-10-11-2-a-pack-declares-its-level-in-pack-yaml.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-10-12-2 ADR: the charter becomes an external contract package in its own repository | `4.x/2026-10-12-2-charter-extraction-to-its-own-repository.md` | `e1ff192f` | Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007 |
| 2026-10-16-1 ADR: extract the charter offering layer first as the GA gate leg; the activation rework rides the post-GA stable line | `4.x/2026-10-16-1-extract-charter-offering-first-activation-rework-post-ga.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-10-19-1 ADR: one activation ledger persists deactivation, and nothing silently reinstalls it | `4.x/2026-10-19-1-activation-ledger-persists-deactivation.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-10-31-1 ADR: a charter-write budget for repository-scale projects, and why 2 s is not it | `4.x/2026-10-31-1-charter-write-budget-for-repository-scale-projects.md` | `e1ff192f` | Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007 |
| 2026-10-22-1 ADR: the Java write service is the canonical event writer, one resident service per repository | `4.x/2026-10-22-1-the-java-write-service-is-the-canonical-event-writer.md` | `e1ff192f` | Owner: `open-kitty/spec-kitty-events`; ADR [2026-10-29-1](4.x/2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events.md). Its Amendment 2026-12-25 is pending (S1b-α, Mission `authored-states-and-asset-guards-01MAPJKZ`) |
| 2026-10-27-1 ADR: the write-service protocol is loopback HTTP with a bearer token from the git common dir | `4.x/2026-10-27-1-the-write-service-protocol-is-loopback-http-with-a-bearer-token.md` | `e1ff192f` | Owner: `open-kitty/spec-kitty-events`; ADR [2026-10-29-1](4.x/2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events.md). Its Amendment 2026-12-25 is pending (S1b-α, Mission `authored-states-and-asset-guards-01MAPJKZ`) |
| 2026-09-06-1 ADR: Convergence Retirement and Client-Repo Inversion | `3.x/2026-09-06-1-convergence-retirement-and-client-repo-inversion.md` | `e1ff192f` | — (the Convergence is complete) |
| 2026-02-23-3 Versioned 1.x/2.x Documentation Site Without Hosted-Platform Scope | `2.x/2026-02-23-3-versioned-1x-2x-docs-site-without-hosted-platform-scope.md` | `e1ff192f` | ADR [2026-10-31-1, docsite](4.x/2026-10-31-1-the-docsite-is-built-with-doc-kitty.md) |

## Considered, retained

These candidates were kept because Core still relies on them:

- [`3.x/2026-06-07-2-session-presence-multi-harness-architecture`](3.x/2026-06-07-2-session-presence-multi-harness-architecture.md): src/specify_cli/session_presence implements it; open issue #2344 builds on it.
- [`4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on`](4.x/2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on.md): Core code cites it for the publish/subscribe seam it keeps live (status/adapters.py, skills/retired.py).
- [`4.x/2026-12-17-1-the-tracker-integration-is-retired`](4.x/2026-12-17-1-the-tracker-integration-is-retired.md): Records Core's own removal of the tracker; Core code and tests cite it.
- [`3.x/2026-08-13-2-gates-are-declarative-asset-backed-doctrine-artefacts`](3.x/2026-08-13-2-gates-are-declarative-asset-backed-doctrine-artefacts.md): Mission gates are Core's design of record (docs/architecture/mission-gates.md).
- [`3.x/2026-08-13-3-gate-execution-targets-through-kernel-surface-selector`](3.x/2026-08-13-3-gate-execution-targets-through-kernel-surface-selector.md): As above.
- [`3.x/2026-08-13-4-executable-doctrine-runs-only-from-trusted-publishers`](3.x/2026-08-13-4-executable-doctrine-runs-only-from-trusted-publishers.md): As above.
- [`3.x/2026-08-13-5-local-daemon-amortizes-doctrine-parse-and-caches-gate-verdicts`](3.x/2026-08-13-5-local-daemon-amortizes-doctrine-parse-and-caches-gate-verdicts.md): As above.
- [`3.x/2026-08-13-6-gate-outcomes-carry-severity-operator-strategy-decides-effect`](3.x/2026-08-13-6-gate-outcomes-carry-severity-operator-strategy-decides-effect.md): As above; review parity fixtures cite it.
- [`3.x/2026-09-29-1-requirement-id-grammar-single-authority`](3.x/2026-09-29-1-requirement-id-grammar-single-authority.md): Core's requirement-id grammar; changelog fixtures cite it.
- [`3.x/2026-09-29-1-closed-world-refuse-on-mixed-lanes`](3.x/2026-09-29-1-closed-world-refuse-on-mixed-lanes.md): Core consolidation rule; tests/terminus cite it.
- [`4.x/2026-10-31-1-the-docsite-is-built-with-doc-kitty`](4.x/2026-10-31-1-the-docsite-is-built-with-doc-kitty.md): Core's docsite; CI workflows cite it.
