# A2 release-gate evidence: Core against the released Charter service

Op `01MA8F8C9YEXMJ7CA85B4AXS1B` (researcher-robbie). Run on 2026-12-20, on linux-x64, by a cloud session
that took over SG-3 (#8334) and the #8363 research. This directory is the record behind the comment on
#8363.

## What ran

| Part | Identity | How it was checked |
|---|---|---|
| Charter service | `service-v0.1.0-rc.6`, tag at `956ec718` (open-kitty/spec-kitty-charter); `spec-kitty-charter-service-0.1.0-rc.6.jar`, sha256 `05cb0003120bcc15d450b9e838b9f0f3378fcfba558ef6bbffd06cce8f474b59` | matches the release's `SHA256SUMS` (copied here) and the jar's own `.sha256` |
| Java | Temurin 25.0.5+8 (`openjdk version "25.0.5" 2026-10-20 LTS`), x86_64 | `java -version` |
| Contracts | `contractVersion` `0.2.0-rc.6`, `packsContractVersion` `0.1.0-rc.3`, `serviceVersion` `0.1.0-rc.6` | `GET /api/v1/info` (`service-info.json`) |
| Packs | open-packs `v0.2.1` release tarballs: `built-in` 5.13.0 (it holds the `minimal` preset) and its six dependencies `foundation`, `writing`, `testing`, `refactoring`, `architecture` and `planning-analysis`, each 3.13.0 | each against its `.sha256` (`packs-v0.2.1.sha256`) |
| Core | #8334's wheel at `a4bc3329` (`spec_kitty_cli-4.0.0rc10`), with `[charter]`: client `openkitty-charter-client` 0.2.0rc5, `spec-kitty-events` 12.0.0 from `https://open-kitty.github.io/spec-kitty/simple/` | `pip --pre --extra-index-url` |

The released foundation tarball (`foundation-v0.2.1.tar.gz`) is not enough on its own: it carries no
presets, and Charter's "Run the service" guide applies `minimal` from the `built-in` pack. So this run
places `built-in` and every pack it depends on, all of them released and checked.

## Results

- `journey-run-20261220T012507Z.log`: the SG-3 harness (`run_released_journey.sh`, `journey.py`), 12 of 12
  PASS. The harness waits on `/api/v1/info`; its earlier `/api/v1/service` answers 404 on rc.6.
- The how-to `docs/guides/how-to/governance/connect-to-a-charter-service.md` (#8334), walked as written, with
  the pip install route and a local wheel standing in for the not-yet-released CLI:
  - step 4's bare `agent mission create demo --mission-type software-dev --json` creates the Mission, with
    the provenance it describes;
  - `next` prompts carry "Governance from Charter activation …", or state that no governance applies;
  - `report` mode with the service stopped: the step goes on, stderr has a `Warning: CHARTER_NO_ANSWER …`
    line, the prompt says "Governance: UNAVAILABLE", and `create` is still refused;
  - refusals as tabled: `CHARTER_NOT_CONFIGURED` (no URL, unreadable token file),
    `CHARTER_POINTER_UNREADABLE`, `CHARTER_ACTIVATION_NOT_FOUND`, `CHARTER_NO_ANSWER`;
  - gap: a wrong token is refused as `CHARTER_REFUSED` ("Unauthorized"), which the table did not list.
    Fixed in #8334 at `d3eeb71c`.
- Client 0.2.0rc6, the client of the released contract, swapped in for the pinned rc5: governed create and
  `next` behave the same.
- Gap filed: #8371 (`status:triage`). A project connected to Charter is advised to run
  `spec-kitty charter generate` on every `next`. Advisory only; also on `main`.
- Explained, not a gap: the recorded definition's `sha256` differs between activations with the same
  revision, because the frozen definition embeds links that carry the activation id.

## Not verified here

- `uv tool install --index … "spec-kitty-cli[charter]"`. In this session uv's fetch of the client's GitHub
  release asset gets a 401 from the asset store, while pip and curl fetch the same asset. The most likely
  cause is the session's GitHub credentials, which its proxy adds for an attached repository. Op B's
  release.yml step will qualify this route in CI.
- `CHARTER_CONTRACT_MISMATCH` against a real service on another contract minor (none is released).
- The `agent action implement` / `review` prompts against the rc.6 jar. #8334 verified them against an
  rc.5 build.
- Any platform other than linux-x64.

## Rerun after the client pin moved to rc6 (2026-12-20, about 07:10 UTC)

Operator ruling, relayed by the dispatcher: "move the Charter client pin to rc.6 in #8334". #8334 at
`8985c62b` pins `openkitty-charter-client==0.2.0rc6` (sha256 `6b95b0f9…7252`, equal to the release's
`.sha256`; the wheel's requirements are identical to rc5's). The same released jar, Java and packs:
`journey-run-20261220T070729Z-client-rc6.log`, 12 of 12 PASS, with pip installing client 0.2.0rc6 from the
release index.

The uv 401 above has a narrower cause. uv probes a release asset with HEAD, and GitHub redirects an
authenticated HEAD to `objects.githubusercontent.com`, which answers 401. This happens only for the
repositories attached to this session (spec-kitty-charter, spec-kitty); a spec-kitty-events asset's HEAD gets
200. It is an artefact of this session, not of the release index.

## Which evidence belongs to which combination

There is no released `service-v0.1.0-rc.5`: Charter's released services are rc.1, rc.3, rc.4 and rc.6. Every run
here is against the released rc.6 jar. The Core client differs, and so does the code:

| Run | Core code | Client | Service | Result |
|---|---|---|---|---|
| `journey-run-20261220T012507Z.log` | #8334 at `a4bc3329` | 0.2.0rc5 (contract `0.2.0-rc.5`) | rc.6 (contract `0.2.0-rc.6`) | 12/12 PASS; superseded by the remediation below |
| `journey-run-20261220T070729Z-client-rc6.log` | `8985c62b`, the rc.6 pin now carried by #8373, not #8334 | 0.2.0rc6 | rc.6 | 12/12 PASS; evidence for #8373's change, to be repeated on #8373's rebased code |
| `journey-run-20261220T095004Z-8334-7fd84796.log` | #8334 at `7fd84796`, after the landing-review remediation | 0.2.0rc5 | rc.6 | 16/16 PASS |

Client rc5 against service rc.6 is a cross-version combination: the handshake compares major and minor
(`0.2` on both sides), so the client reads the rc.6 service. The candidate combination for 4.0.0, client rc6
with service rc.6, is qualified on #8373 once it is rebased on the remediated #8334.

## Re-qualification after the #8334 landing review (2026-12-20, about 09:50 UTC)

Op `01MA9CKT3C31HNEYS2X4VYSZZN` (python-pedro): the remediation of the four findings of the landing review
(#8334, issuecomment-7883817235). The same released jar, Java and packs as above. Core is #8334's wheel at
`7fd84796`, with client 0.2.0rc5 installed from the release index by pip. The harness checks more than
before (`journey.py` here is the version that ran):

- the revision, governance fingerprint and source fingerprint `provenance.yaml` records are the ones Charter
  serves for the activation (finding 3);
- the frozen definition's steps and pack are those of Charter's mission type (13 steps, pack `foundation`);
- with the pointer naming an activation Charter does not hold, advancing `next` is refused with Charter's
  own code `CHARTER_ACTIVATION_NOT_FOUND`, the run stays at its step, and the only change is `next`'s record
  of its invocation in `mission-events.jsonl` (finding 2);
- with the service stopped: under `refuse` the run stays at its step; under `report`, `next` advances and
  stderr says `continues WITHOUT the governance`.

16 of 16 PASS. A first rerun the same morning (`run-20261220T094757Z`, not kept) showed that the harness's
own refusal checks were inconclusive: they ran at the `plan` step, whose advance an unmet dependency held
back whatever Charter answered. The harness now makes those checks on a fresh Mission, whose first advance
nothing else holds back; this log is from that harness.

Not exercised against the jar: a definition whose file names leave its directory (finding 1), and a change
to the activation while a definition is read (finding 3's refusal). Both are covered by #8334's unit tests
against the client double.

### Re-run after the remediation review's follow-up (2026-12-20 11:26 UTC)

Head `d9f3c88e` of #8334 (the gate now asks before composition records anything; clashing definition names are refused). Same jar (sha256 `05cb0003…74b59`), Temurin 25.0.5, linux-x64, client `openkitty-charter-client` 0.2.0rc5 from the index: 16/16 PASS, `journey-run-20261220T112613Z-8334-d9f3c88e.log`. Labelled client rc5 against service rc.6. The journey's refusal checks run at `discovery`, which does not go through composition; the composed-step refusal is covered by `tests/runtime/test_governance_gate_composition.py` (real engine, real composition, stand-in provider).

### Re-run after the duplicate-name remediation (2026-12-20 13:16 UTC)

Head `5c2d4f4c` of #8334 (each recorded file planned once; a repeat refused). Same jar, Temurin 25.0.5, linux-x64, client 0.2.0rc5: 16/16 PASS, `journey-run-20261220T131646Z-8334-5c2d4f4c.log`. The released `software-dev` definition (13 steps and its skeletons) records with no collision. Labelled client rc5 against service rc.6.

### The 4.0.0 candidate pairing: client rc6 + service rc.6 (2026-12-20 15:16 UTC)

#8373 rebased onto `main` after #8334 merged (`72de66df`), head `63aee220` (not yet pushed when run): the client pin `openkitty-charter-client==0.2.0rc6`, the Charter service pin at `service-v0.1.0-rc.6`, and the inapplicable-marking fix. Wheel `spec-kitty-cli[charter]` installed by `pip --extra-index-url` from the release index (client 0.2.0rc6, events 12.0.0); released jar sha256 `05cb0003…74b59`; Temurin 25.0.5; linux-x64. The service reports `contractVersion 0.2.0-rc.6`, the client's own contract. 16/16 PASS: `journey-run-20261220T151646Z-8373-63aee220-client-rc6.log`. **Labelled client rc6 against service rc.6**, distinct from the client rc5 runs above.

## Charter rc.7: client rc7 + service rc.7 (2026-12-21)

The Operator's ruling of 21 Dec on Saving Grace's J1 ("Land on rc.6, then adopt rc.7"): Core rc10 is qualified against Charter rc.7 before it ships. Op `01MAD6C5GQRYE64B297P46QFHF`, PR #8406. **This section is separate from the rc.6 evidence above, which stays as it was.**

**Run `run-20261221T211809Z`, at #8406 head `aaf17e6f`: 18/18 PASS.** Log: `journey-run-20261221T211809Z-8406-aaf17e6f-client-rc7-service-rc7.log`.

**Setup:**
- **Core:** this branch's wheel (`spec-kitty-cli` 4.0.0rc10), installed as `spec-kitty-cli[charter]` by `pip --extra-index-url https://open-kitty.github.io/spec-kitty/simple/`. That gave `openkitty-charter-client` 0.2.0rc7 from the index (no local find-links) and `spec-kitty-events` 12.0.0.
- **Service:** the released `service-v0.1.0-rc.7` jar, tagged at `40c66b7e`. Its sha256 `c0bb0870…0f1a` matches `service-v0.1.0-rc.7.SHA256SUMS`. Its build attestation was verified: signer `service-release.yml` at the tag. It reports `contractVersion 0.2.0-rc.7` and `packsContractVersion 0.1.0-rc.4`.
- **Packs:** Open Packs **v0.3.0** release tarballs, `built-in` and its six dependencies, with sha256 in `packs-v0.3.0.sha256`.
- **Platform:** Temurin 25.0.5 on linux-x64.

**Harness changes since the rc.6 runs, both visible in `run_released_journey.sh` and `journey.py`:**
- `PACKS_DIR` selects the packs.
- `STANDALONE_DEFINITION` is a Mission Type the ungoverned project supplies with `spec-kitty mission-type add`. Since #8393, Core carries no Mission Types, so an ungoverned project needs one. This run supplied Open Packs v0.3.0's `foundation/missions/software-dev`.
- A new check, run when the contract serves `requirementKinds` (rc.7 and later): the frozen definition's `requirement_kinds` must equal Charter's. This run: FR gated, NFR untracked, C untracked, SC reported.

**Checks (18):**
- The governed create takes the definition from Charter, with provenance equal to the served revision and fingerprints.
- The Mission runs from the served definition: 13 steps, pack `foundation`.
- The recorded requirement kinds equal Charter's.
- `next` carries Charter's governance on discovery, specify and plan.
- Refused with nothing changed: an unknown activation, a type not in force (`qa`), and a missing client.
- The ungoverned project supplies a definition, creates a Mission, and reads its status.
- With the service stopped: `next` under `refuse` is refused and the run stays at its step; query mode and status work; under `report`, `next` goes on with the warning.

**Earlier, not evidence:** a dry run at `a8a03551` also passed 18/18, before the index listed rc7. The client was installed from a local copy of the verified release wheel via `PIP_FIND_LINKS`, so it is not counted.

**Scope:**
- Qualified pairing: client **0.2.0rc7** + **`service-v0.1.0-rc.7`**, with Open Packs v0.3.0, on **linux-x64 only**. No compatibility with later Charter releases is implied.
- Core records the declared requirement kinds but does not yet act on them. #8389 consumes them.

The rc.6 runs above used the harness as it was then, kept as `journey-rc6.py` and `run_released_journey-rc6.sh` (git history has each earlier version).

### Re-run on merged main `b77c2d8e` (#8406 landed as `c0f726d5`), 2026-12-22 06:03 UTC: 18/18. **Technical evidence for rc.7 only.**

The Operator decided on 21 Dec (#8410) that the qualifying Charter release is the RC that carries spec-kitty-charter#773, paired with Open Packs v0.3.0, and that packs placed under the configuration root do not count as the registration journey. **This run does not qualify Core 4.0.0.** It shows that the merged code behaves on rc.7 as the run at `aaf17e6f` did.

**Why re-run:** the landing pass changed `src`. An empty `requirement_kinds` is now left out of the record, and the key sits after the steps, so the provenance digest of the recorded software-dev definition differs from the earlier run.

**Setup:** the same as the run at `aaf17e6f`:
- Core: a wheel built from `b77c2d8e`, installed with client 0.2.0rc7 from the release index.
- Service: the released `service-v0.1.0-rc.7` jar.
- Packs: Open Packs v0.3.0, **copied** into the configuration root.
- The ungoverned project supplied a Mission Type with `mission-type add`.
- Temurin 25.0.5, linux-x64.

Log: `journey-run-20261222T060303Z-main-b77c2d8e-client-rc7-service-rc7.log`.

### Charter interim rc.8, Core `c059c4df` (claude/charter-rc8-adoption), 2026-12-22 23:12 UTC: 18/18. **Interim evidence, not final qualification.**

Per the Operator's 22 Dec clarification of #8410, the interim Charter RC is exercised so that integration problems surface early. Charter S2 brings further breaking changes, and the journey must be run again after it.

**Composition:**
- **Charter service:** `service-v0.1.0-rc.8`, the released jar.
  - sha256 `9c4456f83424e15477ae585ec84b15dcf0896d38cfa8657ac5752113477132e4`.
  - Build attestation: `.github/workflows/service-release.yml@refs/tags/service-v0.1.0-rc.8`.
  - It serves contract `0.2.0-rc.8` and packs contract `0.1.0-rc.4`.
- **Client:** `openkitty-charter-client` 0.2.0rc8, from the release index.
  - sha256 `85ecf527870a39fd21999a02f9ec708cfedafff213240ef199e9ddd66869379d`.
  - It matches the contract release's `.sha256`. Its only attestation is a GitHub release attestation (in-toto release/v0.2).
- **Core:** a wheel built from `c059c4df` (sha256 in `core-wheel-c059c4df.sha256`).
- **Open Packs:** v0.3.0 release archives, sha256-verified (`packs-v0.3.0-archives.sha256`).
- **Platform:** Eclipse Temurin 25.0.5+8, linux-x64. No other platform was run.

**Packs were REGISTERED through the service, not placed.**
- The service started on an empty configuration root with `--charter.registration.enabled=true`.
- Each archive was sent with `PUT /packs/{packId}` (`Content-Type: application/gzip`, `If-None-Match: *`), and `/pack-registrations/{id}` was polled until it settled. This is Charter's documented journey: `docs/guides/compose-packs.md`, "Register a pack".
- The seven packs were registered dependencies first: foundation, writing, testing, refactoring, architecture, planning-analysis, built-in. Each one answered `202`, then `succeeded` with outcome `created` and `registrationState: registered`. The statuses are in `rc8-registrations/`.
- The offering then listed all seven as `registered`.

**Then:** activation `sg3-rel` over built-in, preset `minimal`, and the 18 governed and ungoverned checks. The rc.8 journey added no new checks; `journey.py` is unchanged. `run_released_journey.sh` now registers instead of copying; the copying version is kept as `run_released_journey-rc7.sh`.

**Unverified:**
- arm64, macOS and Windows.
- Charter's `verifyAll`.
- Core's CI on the adoption branch, which is still to run.

Log: `journey-run-20261222T231258Z-c059c4df-client-rc8-service-rc8-registered.log`.

### Re-run on #8478 merged with main `7d949cf7` (#8446 landed), Core `f47e43bd`, 2026-12-23 01:11 UTC: 18/18. **Interim evidence.**
**Why re-run:** #8446 (requirement kinds; setup-plan refusals) landed on main under the adoption branch, and `f47e43bd` is its merge.
**Setup:** the same composition as the run at `c059c4df`, except Core: a wheel built from `f47e43bd`, sha256 in `core-wheel-f47e43bd.sha256`. Packs were registered through the service again, all seven `created` and `registered`.
Log: `journey-run-20261223T011157Z-f47e43bd-client-rc8-service-rc8-registered.log`.
