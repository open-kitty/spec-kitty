"""Rendering helpers for ``spec-kitty retrospect summary``.

The command itself is ``specify_cli.cli.commands.retrospect.summary_cmd``; it
builds the cross-mission snapshot with :func:`build_summary` and renders it
through the JSON envelope and Rich panels defined here. No mutation is
performed.

Source-of-truth:
    kitty-specs/mission-retrospective-learning-loop-01KQ6YEG/contracts/cli_surfaces.md
"""

from __future__ import annotations

from rich.panel import Panel
from rich.table import Table

from kernel.clock import now_utc_iso
from specify_cli.cli.console import console as _console
from specify_cli.retrospective.summary import SummarySnapshot

# Output routes through the canonical CLI console seam (GitHub #2635):
# ``--json`` payloads bypass Rich's highlighter via ``CliConsole.print_json``,
# so a FORCE_COLOR-forcing harness never splices ANSI escapes into the JSON.


# ---------------------------------------------------------------------------
# JSON envelope helper
# ---------------------------------------------------------------------------


def _build_json_envelope(snapshot: SummarySnapshot) -> dict[str, object]:
    """Build the JSON output envelope per cli_surfaces.md."""
    return {
        "schema_version": "1",
        "command": "retrospect.summary",
        "generated_at": now_utc_iso(),
        "result": snapshot.model_dump(),
    }


# ---------------------------------------------------------------------------
# Rich renderer
# ---------------------------------------------------------------------------


def _render_rich(
    snapshot: SummarySnapshot,
    *,
    include_malformed: bool = False,
) -> None:
    """Render the SummarySnapshot as Rich output (informationally equiv to JSON)."""
    _console.print(
        Panel(
            "[bold cyan]Cross-Mission Retrospective Summary[/bold cyan]",
            expand=False,
        )
    )

    # --- Counts section ---
    counts_table = Table(title="Counts", show_header=True, header_style="bold")
    counts_table.add_column("Category")
    counts_table.add_column("Count", justify="right")
    counts_table.add_row("mission_count", str(snapshot.mission_count))
    counts_table.add_row("completed", str(snapshot.completed_count))
    counts_table.add_row("skipped", str(snapshot.skipped_count))
    counts_table.add_row("failed", str(snapshot.failed_count))
    counts_table.add_row("in_flight", str(snapshot.in_flight_count))
    counts_table.add_row("legacy_no_retro", str(snapshot.legacy_no_retro_count))
    counts_table.add_row("terminus_no_retro", str(snapshot.terminus_no_retro_count))
    counts_table.add_row("malformed", str(len(snapshot.malformed)))
    _console.print(counts_table)

    # --- Top Not-Helpful ---
    if snapshot.not_helpful_top:
        nh_table = Table(title="Top Not-Helpful Targets", show_header=True, header_style="bold yellow")
        nh_table.add_column("URN")
        nh_table.add_column("Count", justify="right")
        for tc in snapshot.not_helpful_top:
            nh_table.add_row(tc.urn, str(tc.count))
        _console.print(nh_table)

    # --- Top Missing Terms ---
    if snapshot.missing_terms_top:
        mt_table = Table(title="Top Missing Glossary Terms", show_header=True, header_style="bold magenta")
        mt_table.add_column("Term URN")
        mt_table.add_column("Count", justify="right")
        for term_c in snapshot.missing_terms_top:
            mt_table.add_row(term_c.key, str(term_c.count))
        _console.print(mt_table)

    # --- Top Missing Edges ---
    if snapshot.missing_edges_top:
        me_table = Table(title="Top Missing DRG Edges", show_header=True, header_style="bold magenta")
        me_table.add_column("Edge URN")
        me_table.add_column("Count", justify="right")
        for ec in snapshot.missing_edges_top:
            me_table.add_row(ec.urn, str(ec.count))
        _console.print(me_table)

    # --- Top Over-Inclusion ---
    if snapshot.over_inclusion_top:
        oi_table = Table(title="Top Over-Inclusion Targets", show_header=True, header_style="bold red")
        oi_table.add_column("URN")
        oi_table.add_column("Count", justify="right")
        for tc in snapshot.over_inclusion_top:
            oi_table.add_row(tc.urn, str(tc.count))
        _console.print(oi_table)

    # --- Top Under-Inclusion ---
    if snapshot.under_inclusion_top:
        ui_table = Table(title="Top Under-Inclusion Targets", show_header=True, header_style="bold blue")
        ui_table.add_column("URN")
        ui_table.add_column("Count", justify="right")
        for tc in snapshot.under_inclusion_top:
            ui_table.add_row(tc.urn, str(tc.count))
        _console.print(ui_table)

    # --- Proposal Acceptance Metrics ---
    pa = snapshot.proposal_acceptance
    pa_table = Table(title="Proposal Acceptance Metrics", show_header=True, header_style="bold green")
    pa_table.add_column("Metric")
    pa_table.add_column("Count", justify="right")
    pa_table.add_row("total", str(pa.total))
    pa_table.add_row("accepted", str(pa.accepted))
    pa_table.add_row("rejected", str(pa.rejected))
    pa_table.add_row("applied", str(pa.applied))
    pa_table.add_row("pending", str(pa.pending))
    pa_table.add_row("superseded", str(pa.superseded))
    _console.print(pa_table)

    # --- Top Skip Reasons ---
    if snapshot.skip_reasons_top:
        sr_table = Table(title="Top Skip Reasons", show_header=True, header_style="bold")
        sr_table.add_column("Reason")
        sr_table.add_column("Count", justify="right")
        for rc in snapshot.skip_reasons_top:
            sr_table.add_row(rc.reason, str(rc.count))
        _console.print(sr_table)

    # --- Malformed ---
    if snapshot.malformed:
        _console.print(f"\n[bold red]Malformed records:[/bold red] {len(snapshot.malformed)}")
        if include_malformed:
            mf_table = Table(title="Malformed Detail", show_header=True, header_style="bold red")
            mf_table.add_column("mission_id")
            mf_table.add_column("path")
            mf_table.add_column("reason")
            for entry in snapshot.malformed:
                mf_table.add_row(
                    entry.mission_id or "(unknown)",
                    entry.path,
                    entry.reason,
                )
            _console.print(mf_table)
