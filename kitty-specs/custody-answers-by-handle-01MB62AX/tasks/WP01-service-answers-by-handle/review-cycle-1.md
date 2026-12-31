---
affected_files: []
cycle_number: 1
mission_slug: custody-answers-by-handle-01MB62AX
reproduction_command:
reviewed_at: '2026-12-31T13:14:49Z'
reviewer_agent: claude-reviewer
wp_id: WP01
---

# WP01 review, cycle 1: changes requested

Reviewer: `claude-reviewer`. Reviewed commit `757d9d16a5` (range `7ba5d33c9c16..9bf285524b70`) by reading it against
Core's `_resolve_from_index` and its helpers, building it (`./gradlew build`: successful, 183 tests, 0 failed), and
planting faults in a scratch copy. Three findings block approval; the notes after them do not.

## Finding 1: the ladder is asked over the recorded slug, Core's over the directory name (undeclared difference)

Core's index row is `mission_slug=entry.name` (`mission_resolver._index_entry`): levels 3, 4 and 5 read the
**directory name**. The service feeds `HandleLadder` `UndertakingRecord.handle`, which `MissionLayout.identified` takes
from `meta.json` `mission_slug`, then `slug`, and only then the directory name (`Custody.Snapshot.names`).
Where the two differ, the service does not answer to a handle Core resolves.

Measured on this repository's checkout: 9 of 872 identified Missions differ (for example directory
`012-documentation-mission`, recorded `documentation-mission`; also 013, 055, 057, 058, 059, 060, 061, 062).

| handle | Core (rc10 `_resolve_from_index`) | `HandleLadder.ask` over the recorded handle |
|---|---|---|
| `012-documentation-mission` | resolves `01KN2371WPA42WS6W1G5XZHZJ8` (level 3) | nothing |
| `012` | resolves the same Mission (level 5) | nothing |
| `documentation-mission` | resolves (level 4) | answers, but as `handle`, not `plain-handle` |

The plan's "Decisions taken in planning" declare the prefix length and the every-state rule, not this. The contract
changelog says "The levels are Core's" and `HandleLadder`'s Javadoc says the levels "are those of Core's resolver".
The directory name is what Core prints and what a person types after `--mission`.

Wanted: either the undertaking also answers to the name of the directory that holds it (it is in `Located.path`
already, so no Git object is read for it, NFR-001), or the difference is a stated decision in the contract
(`MatchLevel`, `CHANGELOG.md`) with a case that pins it. The first keeps the claim the contract makes.

## Finding 2: no test detects a handle that is not encoded in the page's links

Planted fault: `Hrefs.undertakings` writing `"&handle=" + given` instead of `encoded(given)`. `:custody-api:test`
stayed green (72 tests). Every handle the journeys send is made of unreserved characters, so `self` and `next` are
never followed for a handle that needs encoding (a space, `&`, `+`, `%`, non-ASCII). With the fault a handle such as
`a&pageSize=1` rewrites the link's own query. Wanted: one journey that asks for such a handle and follows `self`
(and gets the same page, with `given` unchanged).

## Finding 3: no test pins that the number is exactly three digits

Planted fault: `NUMBERED` as `^(\d+)-(.+)$`. `:custody-core:test` stayed green (111 tests). With the fault `0830`
names `0830-not-three-digits` by `number`, and `not-three-digits` names it by `plain-handle`; Core strips and matches
exactly `^\d{3}-` (`strip_numeric_prefix`: "Do not strip 2-digit, 4-digit, or longer prefixes"). The existing case
only shows that `083` does not name `0830-...`, which holds with or without the fault. Wanted: cases that a two-digit
or four-digit lead is neither a number nor stripped.

## Not blocking (for the comparison in WP02 or the record)

- Plan decision, as intended: 9 to 25 characters of `0-9A-Z` are an identity prefix. Its cost is not nil as the plan
  says: a Mission whose name is 9 to 25 such characters (`RELEASE2026`, `2026123100`) is found by Core at level 3
  and never by the service. The Javadoc's "as Core does" holds for 8 and 26 characters only.
- Core's `_PREFIX_RE` is `^(\d{3})-` with no remainder: a name `083-` answers to `083` in Core, not here.
- Python's `str.isdigit()` and `\d` accept non-ASCII digits; Java's `\d` does not. No practical handle is affected.
- `parameters/Handle.yaml` does not say that control characters are refused; only the changelog does.
- `MatchLevel`'s "`number`: ... a handle starts with that number" reads wider than the rule (three digits, then `-`).

## What held

Wire values equal the contract's enum; a request without `handle` answers with `handle: null` and is otherwise
unchanged; `next` and `self` keep the handle; empty, 129-character and control-character handles are
`400 parameter_invalid`; names come from the snapshot already held (no new Git read); nothing writes or runs git; no
Python file changed. Planted faults that the tests did catch: prefix of exactly 8 only, any eight-character tail
stripped, control-character check removed, `self` without the handle.
