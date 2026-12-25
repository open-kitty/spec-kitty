"""Shared hooks for the contract tests."""

from __future__ import annotations

from typing import Any


def pytest_terminal_summary(terminalreporter: Any) -> None:
    """Print the timing margin lines that the Ops timed cases record, so a passing run (also under xdist) shows its minimum and margin."""
    lines = [
        value
        for reports in terminalreporter.stats.values()
        for report in reports
        for name, value in getattr(report, "user_properties", ())
        if name == "timing_margin"
    ]
    if lines:
        terminalreporter.write_sep("-", "timing margins (minimum of the cold repeats)")
        for line in lines:
            terminalreporter.write_line(line)
