#!/usr/bin/env python3
"""Compare the custody service's answer by handle with Core's resolver, for one repository.

For every Mission Core's resolver finds in a checkout, the handles a person could give for it are asked of both:
Core's resolver (`specify_cli.context.mission_resolver`, of the interpreter this runs in) and a running custody
service (`GET /undertakings?handle=`). The two answers are compared as sets of identities.

The tool starts and stops nothing. Start the service for the repository first (`custody start`, or
`java -jar undertaking-custody-api-*.jar serve --root <repo> --state-dir <dir>`), then:

    PYTHONPATH=<checkout>/src python handle-parity.py --repo <checkout> --endpoint <state-dir>/endpoint.json [--json report.json]

The interpreter needs Core's dependencies (any environment Spec Kitty is installed in); `PYTHONPATH` makes it the
resolver of the checkout compared and not the installed one. Handles asked per Mission: its identity, the first 8 and
the first 12 characters of it, its directory name, that name without its number, without number and own identity
part, and its number. Seven handles nobody holds are asked too.

It reads the endpoint file only to call the service and never prints the token. Exit 0 when every difference has a
known cause, 1 when one has none, 2 on a usage or connection error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

NEVER_HELD = ["no-such-undertaking", "999", "0", "ZZZZZZZZ", "7ZZZZZZZZZZZZZZZZZZZZZZZZZ", "01KQ", "Ledger Repair"]
NUMBERED = re.compile(r"^(\d{3})-(.+)$")


def core_answers(repo: Path, handles: list[str]) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Core's answer per handle (identities, sorted) and Core's slug per identity."""
    from specify_cli.context.mission_resolver import AmbiguousHandleError, WalkOnceMissionResolver, MissionNotFoundError

    resolver = WalkOnceMissionResolver(repo)
    answers: dict[str, list[str]] = {}
    for handle in handles:
        try:
            answers[handle] = [resolver.resolve(handle).mission_id]
        except AmbiguousHandleError as error:
            answers[handle] = sorted(candidate.mission_id for candidate in error.candidates)
        except MissionNotFoundError:
            answers[handle] = []
    return answers, {mission.mission_id: mission.mission_slug for mission in resolver.all_missions()}


def handles_of(repo: Path) -> list[str]:
    """Every handle form of every Mission Core's resolver indexes in the checkout, and some nobody holds."""
    from specify_cli.context.mission_resolver import WalkOnceMissionResolver
    from specify_cli.lanes.branch_naming import human_slug_for_own_mid8, strip_numeric_prefix

    handles: dict[str, None] = {}
    for mission in WalkOnceMissionResolver(repo).all_missions():
        slug = mission.mission_slug
        forms = [mission.mission_id, mission.mid8, mission.mission_id[:12], slug, strip_numeric_prefix(slug), human_slug_for_own_mid8(slug, mission.mid8)]
        numbered = NUMBERED.match(slug)
        if numbered:
            forms.append(numbered.group(1))
        for form in forms:
            if form:
                handles.setdefault(form)
    for handle in NEVER_HELD:
        handles.setdefault(handle)
    return list(handles)


class Service:
    def __init__(self, endpoint_file: Path) -> None:
        endpoint = json.loads(endpoint_file.read_text(encoding="utf-8"))
        self._origin = f"http://127.0.0.1:{int(endpoint['port'])}"
        self._token = str(endpoint["token"])

    def get(self, href: str) -> dict[str, object]:
        request = urllib.request.Request(self._origin + href, headers={"Authorization": f"Bearer {self._token}"})  # noqa: S310 - loopback only
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - loopback only
            return json.loads(response.read().decode("utf-8"))

    def root(self) -> dict[str, object]:
        return self.get("/api/v1")

    def everyone(self, first_href: str) -> tuple[list[dict[str, object]], dict[str, object]]:
        """Every item of a listing, following `next`, and the first page."""
        first = page = self.get(first_href)
        items = list(page["items"])
        while "next" in page["_links"]:
            page = self.get(page["_links"]["next"]["href"])
            items.extend(page["items"])
        return items, first


def expand(template: str, handle: str) -> str:
    """RFC 6570 form-style query expansion of the one variable the relation has."""
    if not template.endswith("{?handle}"):
        raise SystemExit(f"the service's undertakings-by-handle relation is not the template this tool knows: {template}")
    return template[: -len("{?handle}")] + "?handle=" + urllib.parse.quote(handle, safe="") + "&pageSize=200"


def cause(handle: str, core: list[str], service: list[str], core_slugs: dict[str, str], held: dict[str, str]) -> str:
    """Why two answers differ, when a known reason explains it; else `unexplained`."""
    extra = [identity for identity in service if identity not in core]
    missing = [identity for identity in core if identity not in service]
    if re.fullmatch(r"[0-9A-Z]{9,25}", handle) and not core:
        # Explained only when the service names exactly the Missions of the checkout whose identity starts so.
        starting = sorted(identity for identity in core_slugs if identity.startswith(handle))
        return "longer-identity-start" if [identity for identity in service if identity in core_slugs] == starting else "unexplained"
    if not missing and extra and all(identity not in core_slugs for identity in extra):
        return "service-sees-more-branches"
    if not missing and extra:
        return "name-of-another-state"
    if missing and all(identity not in held for identity in missing):
        return "not-committed-anywhere"
    if missing and all(held.get(identity) != core_slugs.get(identity) for identity in missing):
        return "directory-name-differs-from-recorded-handle"
    return "unexplained"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", type=Path, required=True, help="the checkout Core's resolver reads")
    parser.add_argument("--endpoint", type=Path, required=True, help="the running service's endpoint.json")
    parser.add_argument("--json", type=Path, help="write the full report here")
    args = parser.parse_args()

    repo = args.repo.resolve()
    try:
        service = Service(args.endpoint)
        root = service.root()
        listing, _ = service.everyone(root["_links"]["undertakings"]["href"] + "?pageSize=200")
    except (OSError, urllib.error.URLError, KeyError, ValueError) as error:
        print(f"cannot reach the service through {args.endpoint}: {type(error).__name__}", file=sys.stderr)
        return 2
    held = {item["undertakingId"]: item["handle"] for item in listing}
    template = root["_links"]["undertakings-by-handle"]["href"]

    handles = handles_of(repo)
    core, core_slugs = core_answers(repo, handles)
    rows, levels, causes = [], Counter(), Counter()
    for handle in handles:
        items, first = service.everyone(expand(template, handle))
        answer = sorted(item["undertakingId"] for item in items)
        level = first["handle"]["matchedBy"]
        levels[level or "nobody"] += 1
        row = {"handle": handle, "core": core[handle], "service": answer, "matchedBy": level, "equal": answer == core[handle]}
        if not row["equal"]:
            row["cause"] = cause(handle, core[handle], answer, core_slugs, held)
            causes[row["cause"]] += 1
        rows.append(row)

    equal = sum(1 for row in rows if row["equal"])
    report = {
        "repo": str(repo),
        "service_build": root["build"],
        "core_missions": len(core_slugs),
        "service_undertakings": len(held),
        "handles_asked": len(rows),
        "equal": equal,
        "different": len(rows) - equal,
        "causes": dict(causes),
        "levels": dict(levels),
        "differences": [row for row in rows if not row["equal"]],
    }
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "differences"}, indent=2))
    for row in report["differences"]:
        if row["cause"] == "unexplained":
            print(f"UNEXPLAINED {row['handle']!r}: core {row['core']} service {row['service']} ({row['matchedBy']})")
    return 1 if causes.get("unexplained") else 0


if __name__ == "__main__":
    sys.exit(main())
