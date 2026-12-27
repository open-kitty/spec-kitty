# Tracker changes (Op 01MAVP8S5S0WT8VCB8JYHDANXY) — APPLIED 27 Dec 2026 12:16–12:24 UTC on the Operator's direct confirmation in this session; holds below remain

Auto mode blocked the first write: the Operator's approval reached this session only as a relayed message, which this session may not act on alone. Nothing below has run. Counts are from 27 Dec 12:07 UTC.

## 1. Shared definitions (create or align name, colour, description)

```
align spec-kitty status:triage ['description']
align spec-kitty priority:P2 ['description']
create spec-kitty home:doc-kitty
align spec-kitty-charter status:triage ['description']
align spec-kitty-charter status:blocked ['description']
align spec-kitty-charter status:deferred ['description']
align spec-kitty-charter priority:P2 ['description']
align spec-kitty-charter follow-up ['color']
align spec-kitty-charter home:core ['description']
create spec-kitty-charter home:charter
align spec-kitty-charter home:open-packs ['description']
create spec-kitty-charter home:events
align spec-kitty-charter home:wayfinder ['description']
create spec-kitty-charter home:doc-kitty
align open-packs status:triage ['description']
align open-packs priority:P2 ['description']
align open-packs triage:maybe-duplicate ['description']
align open-packs triage:needs-revision ['description']
align open-packs triage:stale ['description']
align open-packs triage:repro-needed ['description']
align open-packs triage:needs-investigation ['description']
align open-packs triage:needs-decision ['description']
align open-packs follow-up ['description']
align open-packs good first issue ['description']
align open-packs home:core ['description']
align open-packs home:charter ['description']
align open-packs home:open-packs ['description']
align open-packs home:events ['description']
align open-packs home:wayfinder ['description']
create open-packs home:doc-kitty
align open-packs pr:pause-ci ['color']
align open-packs pr:p0-repro ['color']
align doc-kitty status:triage ['description']
align doc-kitty status:ready ['description']
align doc-kitty status:blocked ['description']
align doc-kitty status:deferred ['description']
align doc-kitty priority:P0 ['description']
align doc-kitty priority:P1 ['description']
align doc-kitty priority:P2 ['color', 'description']
align doc-kitty priority:P3 ['color', 'description']
create doc-kitty triage:maybe-duplicate
create doc-kitty triage:needs-revision
create doc-kitty triage:stale
create doc-kitty triage:repro-needed
create doc-kitty triage:needs-investigation
create doc-kitty triage:needs-decision
create doc-kitty follow-up
align doc-kitty good first issue ['description']
create doc-kitty home:core
create doc-kitty home:charter
create doc-kitty home:open-packs
create doc-kitty home:events
create doc-kitty home:wayfinder
create doc-kitty home:doc-kitty
align doc-kitty pr:pause-ci ['color']
align spec-kitty-events status:triage ['description']
align spec-kitty-events priority:P2 ['description']
align spec-kitty-events triage:maybe-duplicate ['description']
align spec-kitty-events triage:repro-needed ['description']
align spec-kitty-events triage:needs-investigation ['description']
align spec-kitty-events follow-up ['description']
align spec-kitty-events good first issue ['description']
align spec-kitty-events home:core ['description']
align spec-kitty-events home:charter ['description']
align spec-kitty-events home:open-packs ['description']
align spec-kitty-events home:events ['description']
align spec-kitty-events home:wayfinder ['description']
create spec-kitty-events home:doc-kitty
align spec-kitty-events pr:pause-ci ['color']
align spec-kitty-events pr:p0-repro ['color']
align wayfinder status:triage ['description']
align wayfinder priority:P2 ['description']
create wayfinder home:doc-kitty
```

## 2. Per-repo retirements, merges and holds (open / closed / PRs carrying)

### spec-kitty
- research→design-spike (relabel carriers, then delete research)  (6/16/1)
- create domain:governance-provider
- HELD Q22: rename domain:charter/glossary/agent-profiles/orchestrator → legacy:* after the Core session re-homes their open carriers

### spec-kitty-charter
- strip+delete documentation  (4 open / 17 closed / 0 PRs)

### doc-kitty
- set type on closed untyped kind-label carriers, then strip+delete bug, enhancement, chore, documentation
- strip+delete from:ci  (0 open / 0 closed / 0 PRs)
- strip+delete from:controller  (0 open / 0 closed / 0 PRs)
- strip+delete from:groom  (0 open / 0 closed / 0 PRs)
- strip+delete from:implementer  (0 open / 1 closed / 0 PRs)
- strip+delete from:merge  (0 open / 0 closed / 0 PRs)
- strip+delete from:qa  (0 open / 0 closed / 0 PRs)
- strip+delete from:review  (0 open / 4 closed / 0 PRs)
- strip+delete from:squad  (0 open / 3 closed / 0 PRs)
- strip+delete needs:implementer  (0 open / 0 closed / 0 PRs)
- strip+delete needs:merger  (0 open / 0 closed / 0 PRs)
- strip+delete qa:hold  (0 open / 0 closed / 0 PRs)
- strip+delete ready-for-squad  (0 open / 0 closed / 0 PRs)
- strip+delete squad:exhausted  (0 open / 0 closed / 0 PRs)
- strip+delete squad:majors  (0 open / 0 closed / 0 PRs)
- strip+delete squad:passed  (0 open / 0 closed / 0 PRs)
- strip+delete squad:running  (0 open / 0 closed / 0 PRs)
- strip+delete ci:green  (0 open / 0 closed / 0 PRs)
- strip+delete ci:red  (0 open / 0 closed / 0 PRs)
- strip+delete status:claimed  (0 open / 0 closed / 0 PRs)
- strip+delete taken-by-human  (0 open / 0 closed / 0 PRs)
- strip+delete track:convergence  (0 open / 0 closed / 0 PRs)
- strip+delete severity:major  (0 open / 1 closed / 0 PRs)
- strip+delete severity:minor  (0 open / 7 closed / 0 PRs)
- strip+delete question  (0 open / 0 closed / 0 PRs)
- strip+delete invalid  (0 open / 0 closed / 0 PRs)
- strip+delete wontfix  (0 open / 0 closed / 0 PRs)
- strip+delete help wanted  (0 open / 0 closed / 0 PRs)
- strip+delete epic  (0 open / 3 closed / 0 PRs)
- create the routing family (Q18, confirmed by the doc-kitty session 27 Dec), colour 1D76DB:
  - `domain:rendering`: layouts, components, styles, themes, diagrams, navigation, print/PDF
  - `domain:content-pipeline`: loaders, remark/rehype plugins, generated reference, validators, scaffold
  - `domain:agent-surfaces`: llms.txt, agent API, OKF export, mcp/
  - `domain:ci`: workflows, deploy, release
  - `domain:own-docs`: doc-kitty's own site/, docs/ and doctrine/
- create the optional shared `design-spike` (colour FBCA04, "Design or research needed before implementation"); the doc-kitty session applies it to #350, #409, #463 and #478
- KEEP `status:ready` (shared), `nightly-smoke`, `pr:pause-ci`

### spec-kitty-events
- from:squad → follow-up on its carriers, then delete from:squad  (4/4/0)
- strip+delete domain:events  (32 open / 44 closed / 1 PRs)
- strip+delete __groom_probe__  (0 open / 0 closed / 0 PRs)
- strip+delete base:stale  (0 open / 0 closed / 3 PRs)
- strip+delete ci:green  (0 open / 0 closed / 7 PRs)
- strip+delete ci:red  (0 open / 0 closed / 1 PRs)
- strip+delete from:groom  (0 open / 5 closed / 0 PRs)
- strip+delete goal:live-work-now  (0 open / 1 closed / 0 PRs)
- strip+delete hold:review  (0 open / 0 closed / 0 PRs)
- strip+delete mvp  (0 open / 5 closed / 0 PRs)
- strip+delete needs:implementer  (0 open / 0 closed / 0 PRs)
- strip+delete p1-decision:close-if-stale  (0 open / 0 closed / 0 PRs)
- strip+delete p1-decision:defer  (0 open / 1 closed / 0 PRs)
- strip+delete p1-decision:keep  (0 open / 4 closed / 0 PRs)
- strip+delete p1-decision:split  (0 open / 0 closed / 0 PRs)
- strip+delete p1:verified  (0 open / 5 closed / 0 PRs)
- strip+delete ready-for-squad  (0 open / 0 closed / 0 PRs)
- strip+delete squad:majors  (0 open / 0 closed / 0 PRs)
- strip+delete squad:running  (0 open / 0 closed / 0 PRs)
- strip+delete stage:accepted  (0 open / 4 closed / 0 PRs)
- strip+delete stage:implemented  (0 open / 0 closed / 0 PRs)
- strip+delete stage:merged  (0 open / 0 closed / 0 PRs)
- strip+delete stage:verified  (0 open / 0 closed / 0 PRs)
- strip+delete documentation  (0 open / 6 closed / 0 PRs)
- strip+delete invalid  (0 open / 0 closed / 0 PRs)
- strip+delete wontfix  (0 open / 0 closed / 0 PRs)
- strip+delete question  (0 open / 0 closed / 0 PRs)
- strip+delete help wanted  (0 open / 0 closed / 0 PRs)
- give pr:pause-ci a description
- KEEP squad:passed, squad:exhausted (Q11)
- HELD Q6: delete status:frozen-event-horizon after the Events session dispositions its issues
- Q20 (agreed 27 Dec): no Events routing family

### open-packs
- HELD Q14: delete status:claimed, invalid, wontfix, help wanted, epic after Cloud Kitty Open Packs owner confirms

### wayfinder
- PR: keep .github/labels.yml in step (home:doc-kitty, status:triage, priority:P2 descriptions)
## 3. Scripts

`ops.py` and `shared.py` (alongside) run as a dry run by default and need `--apply` to write. A label is deleted only when nothing carries it, re-checked just before the delete.
