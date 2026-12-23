Op 01MAH87Y31V32CWMGJD1YGMWZJ: fix #7760 (remediation batch 3, Operation Shattered Glass II).

Change: tests/conftest.py::pytest_configure puts this checkout's src first on PYTHONPATH once (tests/_support/checkout_pythonpath.py), so a child that inherits the environment imports the tree pytest does. The two wheel tests that inherited the environment strip the variable and assert the child read the package from the venv; the session test venv's readiness probe strips it too. Four helper pins that only re-set the same value on a copy of os.environ are removed.

Controlled negative, run by me in disposable clones with the root checkout's interpreter and no PYTHONPATH, `raise SystemExit(97)` planted at the top of src/specify_cli/__main__.py: tests/specify_cli/tool_surface/integration/test_doctor_tool_surfaces_cli.py gives 13 passed on main 9afce116 (false) and 11 failed, 2 passed on this branch.
Wheel control, run by me: tests/integration/test_clean_install_next.py passes as committed; with its child made to inherit the run's PYTHONPATH it fails with "the clean venv imported specify_cli from outside itself: <checkout>/src/specify_cli/__init__.py".
From the delegated implementation, before the rebase and not repeated by me: five previously unpinned suites went from 57 passed (false) to 20 failed, 9 passed, 28 errors under the same plant; removing the export fails the new tests; removing the readiness-probe strip fails its test; the four pins were removed only after their users passed without them and failed under the plant.

Rebased tree (main 9afce116): new and affected tests 292 passed, 7 skipped; make test-fast 3063 passed, 9 skipped; ruff check and format on the 10 changed Python files clean; changelog style and spelling clean.

Sequence as it happened: baseline negative first, then the export, then a probe of every wheel and venv child, then the wheel-side edits and tests, then the pin removals; implementation delegated under a written brief; I reviewed the diff, rebased it onto main (keeping main's _clean_env in the clean-install test and the branch's origin assertion), and re-ran the two controls and the suites above.

Not verified: only a sample of the 113 files that use the terminus helper ran (10); Windows; that PYTHONPATH precedes site-packages is relied on, not asserted.
