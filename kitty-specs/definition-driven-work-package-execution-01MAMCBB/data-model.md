# Data model: definition-driven work-package execution

These are domain entities. Where each operational fact is stored (an Events contract, or a remedy for a deficiency) is decided by research R-8 and spec C-009. This model doesn't fix it.

## 1. Recorded lifecycle (IC-01)

The Mission's copy of the lifecycle, in `kitty-specs/<m>/mission-type/`. It is read from its recorded definition, as Charter's resolved read serves it or as a standalone definition authors it.

| Field | Meaning |
|---|---|
| `lifecycle_id`, `pack` | Identity, as served |
| `initial` | The state a new Work Package starts in |
| `states[]` | `id`, `title`, `terminal`, optional `outcome` (author-defined, never classified) |
| `transitions[]` | `from`, `to`, `event` (`next` when none is authored), `guards[]` with `ref`, `config`, `source` and `blocking` |
| `guards{}` | Each named guard's `implementedBy` (builtin or asset), `configSchema`, `onIndeterminate` |
| `revision` | The recorded definition's `sha256` from `provenance.yaml` |

Per step:
- `work_package_moves[]`, as `(from, to)` pairs;
- `completes_when.work_packages_in[]`;
- `transitions[]`: Mission-level, with `to`, `event` and `guards`.

**Invariants.**
- Every move and every `completes_when` state names an edge or state of the lifecycle.
- No state or step id has meaning to Core beyond the definition.
- A Mission with no recorded lifecycle has no Work Packages.

## 2. Work Package standing

This is the state in force for the WP, as read from the record and interpreted under the `definition` reference the record carries.

Legality of a move from that state:
- the edge `(standing, to)` exists in the recorded lifecycle;
- every blocking guard on the edge passes;
- an indeterminate result counts as `onIndeterminate` says, and is refused when nothing is authored.

## 3. Guard evaluation (IC-02)

`evaluate(guard, config, context) -> pass | fail | indeterminate`. It is pure and records nothing.

The context is supplied by Core and contains:
- the WP's operational facts (§4);
- its declared dependencies and their facts;
- git facts about its contribution (commits, owned files);
- the mover's identity.

Core records each evaluated guard's outcome with the transition, as provenance.

Builtins Core implements:

| Guard | Passes when |
|---|---|
| `dependency-ready` | Every declared dependency has an admit decision in force, or stands in a terminal state the definition marks terminal |
| `implementation-ready` | The contribution has commits beyond its baseline that touch its owned files |
| `spec-kitty-pre-review` | Core's existing pre-review gate passes |
| `review-approved` | A recorded decision of kind `admit` with a review basis exists for the current contribution |
| `review-ref` | The move carries a review reference |
| `evidence-cited` | The WP's contribution cites evidence (per `config`) |
| `opposed-review-recorded` | At least `config.min_opposed` recorded review decisions on the current contribution came from actors independent of its contributors (`actor_identities_independent`) |

The exact semantics of the last two are to be confirmed with the Lab (research R-6).

## 4. Operational facts (IC-03)

None of these facts is derived from a state or step name.

| Fact | Fields | Asserted by |
|---|---|---|
| Contribution boundary | `contribution_id`, `starts` | The mover, explicitly (Q1). The default is continuation. |
| Contribution decision | `kind` (admit or exclude), `content_sha`, `decided_by`, `basis` (a review reference, an attestation, or none) | The mover, explicitly (Q1) |
| Guard outcome | `guard`, `result`, `evidence` | Core, at evaluation |
| Mission-level transition taken | `from_step`, `to_step`, `event`, `guard outcomes` | Core (#8497 progression record) |
| Landing | `content_sha` incorporated, `target`, `target_sha`, `strategy`, `wps[]` | Core, at a verified landing (C-008) |
| Lifecycle progression after landing | the declared transition attempted and its result (taken, or refused with reason) | Core (C-008), recorded beside the landing fact |
| Migration derivation | the derived decision and contribution facts, `actor: migration:<id>` | the derive-once migration (Q3) |

**Rules.**
- **Approved claim.** For each WP, the claim is bounded by the `content_sha` of the newest admit decision in force. Content beyond it is refused, whatever state the WP is in. An exclude decision in force takes the WP's content out of the claim.
- **Windows.** A window runs from the first `lane_head` of the current contribution to its newest admit decision. Rework stays within a contribution; a declared boundary starts a new one.
- **Independence.** No independence check is applied by default. It applies only through an authored guard such as `opposed-review-recorded`.
- **Kept checks.** Owned-file evidence (`IMPLEMENTATION_MISSING`, `OWNERSHIP_UNRESOLVED`) is kept as contribution integrity.

## 5. Acceptance (IC-05)

Each of the following is reported separately:

| Concept | Determined by |
|---|---|
| Terminal progression | Every WP stands in a state the definition marks terminal |
| Outcome | Each terminal state's authored `outcome`, reported as written |
| Fulfilment | Declared requirements (requirement kinds, blocking artifacts) and the `completes_when` of the final step hold |
| Acceptance | The authorised decision recorded by `accept` |

`accept` requires fulfilment. It never requires a particular state name.
