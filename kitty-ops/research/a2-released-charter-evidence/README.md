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
