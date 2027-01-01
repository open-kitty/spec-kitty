---
title: 'Context: Charter'
description: 'Glossary context for the Charter provider terms Core uses: the charter-service.json pointer, the three provider situations, the CHARTER_* codes and the provider seam.'
doc_status: active
kind: Explanation
updated: '2027-01-01T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Use these definitions when you connect a project to Charter or read a CHARTER_* code.
- profile: internal/lead-developer
  guidance_text: Use this to name the provider seam and its states exactly in code and docs.
related:
- context/governance
- context/configuration-project-structure
- context/execution
---
## Context: Charter

Terms for how Core consumes governance from the Charter service. Core 4.0.0 carries no
governance machinery of its own: Charter (`spec-kitty-charter`) establishes a project's
governance in an activation, and Core asks it through one provider seam. The vocabulary of
packs, activations and doctrine artifacts is Charter's and Open Packs'; it is defined in
those repositories, not here. To connect a project, see
[How to connect a project to a Charter service](../guides/how-to/governance/connect-to-a-charter-service.md).

### charter

| | |
|---|---|
| **Definition** | The governance a project runs on, as the Charter service establishes it in an activation. Core does not author, compile, store or resolve a charter: it asks the established provider for the governance in force for an operation and delivers the answer. |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Do NOT use when** | The concept is the `.kittify/charter/charter.md` file or the other incumbent files under `.kittify/charter/`: Core reads none of them since 4.0.0. The concept is the Charter service as a system: say **Charter** or **the Charter service**. |
| **Related terms** | [Charter service pointer](#charter-service-pointer), [Governance provider](#governance-provider), [Charter (governance)](./governance.md#charter) |

---

### Charter service pointer

| | |
|---|---|
| **Definition** | The tracked file `.kittify/charter/charter-service.json`. It names the Charter activation the project runs on (`activation_id`), carries a required `revision` text and the project's one statement about unavailability ([`on_unavailable`](#on_unavailable)). Core sends the `activation_id` with every ledger row it writes, as the row's project identity. The file's presence is the one discriminator between a governed and an ungoverned project. Delete it to disconnect the project. |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Location** | `.kittify/charter/charter-service.json`; read by `specify_cli.core.governance_provider` (`POINTER_PATH`) |
| **Related terms** | [Provider situation](#provider-situation), [Governed project](./governance.md#governed-project) |

---

### Governance provider

| | |
|---|---|
| **Definition** | The seam through which Core asks for governance. `specify_cli.core.governance_provider` decides which [provider situation](#provider-situation) a project is in; `specify_cli.core.charter_provider` is the one place Core talks to Charter, through the client Charter generates for its contract (`openkitty-charter-client`, the optional `charter` extra). Each question is asked once per operation, every read is bounded by a request timeout, and Core holds no copy of the activation and no fallback resolver. |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Configuration** | `SPEC_KITTY_CHARTER_URL` (the service's base URL) and `SPEC_KITTY_CHARTER_TOKEN_FILE` (a file holding its token) |
| **Related terms** | [Provider situation](#provider-situation), [CHARTER_* code](#charter_-code) |

---

### Provider situation

| | |
|---|---|
| **Definition** | One of the three situations Core keeps apart. **No provider established**: no [pointer](#charter-service-pointer); an ordinary operating condition in which Core runs with what the project itself supplies. **Established, answering**: the provider answers with guidance, with an authoritative determination that nothing applies, or with an explicit refusal. **Established, unavailable**: the pointer is present but no answer could be obtained; this is never read as "nothing applies". |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Related terms** | [`on_unavailable`](#on_unavailable), [CHARTER_* code](#charter_-code), [Ungoverned project](./governance.md#ungoverned-project) |

---

### `on_unavailable`

| | |
|---|---|
| **Definition** | The pointer key that states what work handed to a performer does when an established provider gives no answer: `refuse` (the default) stops the operation and says why; `report` lets it go on with the gap stated to the performer and the operator. It never makes a required input optional and never overrides an explicit refusal: creating a Mission always refuses without a definition from Charter. |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Related terms** | [Provider situation](#provider-situation), [Stated gap](#stated-gap) |

---

### CHARTER_* code

| | |
|---|---|
| **Definition** | A stable code naming why Core could not use the provider's answer. Unavailability: `CHARTER_POINTER_UNREADABLE` (the pointer cannot be read), `CHARTER_CLIENT_MISSING` (the Charter client is not installed), `CHARTER_NOT_CONFIGURED` (no endpoint, or an unreadable token file), `CHARTER_NO_ANSWER` (the service did not answer, or its answer changed while it was read) and `CHARTER_CONTRACT_MISMATCH` (the service gave an answer the client cannot read; a difference of version alone is none). `CHARTER_PROVIDER_NOT_ESTABLISHED` names the first situation where an operation exists only to read the provider. Every other `CHARTER_<CODE>` is Charter's own refusal, passed on unchanged (for example `CHARTER_MISSION_TYPE_NOT_IN_FORCE`, `CHARTER_MISSION_TYPE_NOT_FOUND`); `CHARTER_DEFINITION_UNRECORDABLE` means a definition Charter supplied cannot be recorded safely in the Mission. |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Location** | `UnavailableCode` in `specify_cli.core.governance_provider`; the refusal codes in `specify_cli.core.charter_provider` |
| **Related terms** | [Provider situation](#provider-situation), [`on_unavailable`](#on_unavailable) |

---

### Stated gap

| | |
|---|---|
| **Definition** | An operation that continues without the live governance it would normally carry, with the gap told to the performer and the operator. It arises in two cases only: `on_unavailable: report` when the provider gives no answer, and a Mission already in flight whose type the live activation no longer puts in force (`CHARTER_MISSION_TYPE_NOT_IN_FORCE`), which continues under the definition recorded at its creation. Creating a Mission of that type still refuses. |
| **Context** | Charter |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Related terms** | [`on_unavailable`](#on_unavailable), [CHARTER_* code](#charter_-code) |

---
