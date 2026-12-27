"""Shared, canonical stdlib-``ast`` analysis primitives.

Small, pure helpers for reasoning about Python modules at the AST level
(import bindings and ``__all__`` membership), used by the post-merge
stale-assertion analyzer. The package declares no ``__all__``; import the
functions by name from ``specify_cli.ast_analysis.imports``.
"""
