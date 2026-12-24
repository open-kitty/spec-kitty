# rc9 install route walk (2026-12-24, linux, Python 3.13, empty caches, UV_NO_CONFIG=1)
- uv tool install --prerelease=if-necessary-or-explicit --index <idx> --index-strategy unsafe-best-match <index's rc9 wheel, sha256 a5e040a7... = index #sha256>
  -> spec-kitty-cli 4.0.0rc9, spec-kitty-events 11.5.0, spec-kitty-tracker 0.5.2, httpx 0.29.0; spec-kitty --version 4.0.0rc9
  (uv's own download of Core's release asset gets 401 through this sandbox's proxy; pip fetched the same URL fine)
- uvx with the same options -> 4.0.0rc9
- pipx 1.22.0 install --backend pip --pip-args="--pre --extra-index-url <idx>" spec-kitty-cli (uv not on PATH) -> 4.0.0rc9, events 11.5.0, httpx 0.29.0
- pipx run --backend pip ... --spec spec-kitty-cli spec-kitty --version -> 4.0.0rc9
- pip --pre --extra-index-url, unpinned dry run -> 4.0.0rc9 (PyPI 4.1.5 and 4.2.0a1, pre-fork line, are yanked); without --pre -> 3.2.7
- uv pip compile with the README's old command (first-index) -> unsatisfiable: rc9 needs spec-kitty-events<12, index has 12.0.0 only
