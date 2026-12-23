"""Start-up seams for the ``specify_cli`` entry points.

See :mod:`specify_cli.bootstrap.env_file` for the ``.kitty.env`` two-tier loader
(FR-004/FR-004a/FR-005; ``contracts/kitty-env-loader.md``). The entry points call
it when the CLI starts; importing the package does not (#8197).
"""

from __future__ import annotations

from specify_cli.bootstrap.env_file import load_operator_env_file

__all__ = ["load_operator_env_file"]
