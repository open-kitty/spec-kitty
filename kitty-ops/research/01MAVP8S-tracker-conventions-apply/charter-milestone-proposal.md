# Charter milestone proposal — APPLIED 27 Dec 2026 ~13:05 UTC (Operator: "Apply; #883 to Integration", "(b) Schedule them now"; confirmed directly in this session)

Op `01MAVP8S`, 27 Dec 2026, 12:55 UTC. Charter's own model (`docs/plans/milestones.md`):
- **Integration (responsibility transfer)**: mandatory transfer of governance responsibilities from Core, in increments, and nothing else.
- **Charter capability**: other capability and quality work.
- **Infra & Enablers**: background work, CI, release, deployment; never on the critical path.
- **Backlog**: spikes and ideas not committed to a milestone.

## Proposed placements

| # | Title (short) | Proposed | Why |
|---|---|---|---|
| 880 | Mission Type: which step creates work packages | Integration | A contract field Core's work-package execution needs, so that Core stops selecting behaviour by step name (Cloud Kitty rebuild research). This moves lifecycle responsibility from Core code to definitions Charter serves. |
| 881 | Mission Type: transitions on work-package standing | Integration | Same source and the same transfer (Crossroads gap G3) |
| 882 | Mission Type: performer constraints, `action.per` | Integration | Same source and the same transfer |
| 883 | Mission Type: undertaking outcomes, `completion.all_of` | Integration | Same source. The Operator deferred declared Mission outcomes "until a consumer need is shown", and this issue names that need. **Flag:** whether the need is now shown is the Operator's call. If it isn't, Backlog. |
| 884 | Where are `evidence-cited` / `opposed-review-recorded` specified | Integration | Core's rebuild treats both as builtins and Charter's closed builtin list has neither. Deciding the home is part of the transfer. |
| 862 | Packs contract: a type cannot declare a required spec section | Integration | Core #8447 checks the type id `research` because no field exists; the field ends that keying |
| 847 | Question: does Charter owe two guarantees lost in Saving Grace | Integration | The guarantees lost their home in the responsibility transfer itself (Core #8393) |
| 841 | Contract: completeness outcome for a partial resolution | Charter capability | Contract vocabulary for Charter's own reads; not on the transfer path |
| 892 | Offer: Core documentation retired by Alexandria | Charter capability | Charter's own documentation of the responsibilities it now owns. It is an offer, not mandatory transfer scope. |
| 870 | Release: a release candidate from a single tag | Infra & Enablers | Release procedure |
| 857 | Flaky: `MixedReadConcurrencyTest` times out | Infra & Enablers | Test infrastructure; fixed at the root under the flakiness policy |
| 887 | Font licensing in the javadoc docsite stack | Infra & Enablers | Docsite tooling |
| 846 | Tracker conventions: align with the shared taxonomy | Infra & Enablers | Tracker upkeep. Partly delivered today: `home:events` exists and the `status:*` descriptions match the shared ones. On item 1, the Operator ruled (27 Dec) that Rule 3 stays as it is. Item 3 (Rule 4's stale repository name) is a Charter docs fix. |
| 856, 844, 802, 782 | `follow-up` issues (P3) | **Decision below** | Rule 3 says an auto-filed follow-up carries "no milestone" until the Operator schedules it |

## Decision for the Operator

Charter's **Rule 3** (a follow-up has no milestone until it is scheduled, and is closed after 21 days without a milestone or an assignee) conflicts with **Rule 7** (every open issue has a milestone). The four follow-ups (#782 at 11 days, the oldest) cannot satisfy both rules.

- **(a)** Leave them without a milestone. Rule 3 already governs them, and the 21-day close would take effect. This adds nothing new; it reads Rule 7 together with the existing Rule 3.
- **(b)** Schedule them now. Each one leaves Rule 3 (it loses `follow-up`) and gets a milestone: #782 Charter capability; #844 Charter capability; #802 Infra & Enablers; #856 Infra & Enablers.

Recommendation: (a), since the Operator ruled today to keep Rule 3 unchanged.

## Not proposed here

13 of the 17 have no native type, and 10 carry `status:triage`. That is triage work for whoever triages Charter. This proposal covers milestones only.
