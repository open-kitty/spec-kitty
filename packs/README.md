# packs/ (no longer used)

Spec Kitty Core 4.0.0 no longer pins, fetches or ships a pack. The `built-in.source.yaml` pin
and `make sync-packs` are gone, and a `built-in/` tree left here by an older checkout is not read
and can be deleted.

Mission Type definitions come from Open Packs (`open-kitty/open-packs`) or a project's Charter
provider; see
[`docs/guides/how-to/installation/upgrade-to-4-0.md`](../docs/guides/how-to/installation/upgrade-to-4-0.md)
and [`docs/development/how-to/sync-packs.md`](../docs/development/how-to/sync-packs.md).
