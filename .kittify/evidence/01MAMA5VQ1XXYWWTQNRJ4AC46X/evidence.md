# Install route walk (2026-12-24, linux-x64, Temurin 25.0.5+8), each with an empty UV_CACHE_DIR and UV_NO_CONFIG=1
- uv tool install --prerelease=if-necessary-or-explicit --index https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli[charter] @ git+https://github.com/open-kitty/spec-kitty@a48e250b3e9122348cc156e5ed8178b15c0ff638"
  -> spec-kitty-cli 4.0.0rc10 (git), openkitty-charter-client 0.2.0rc10 (index), spec-kitty-events 12.0.0, httpx 0.29.0
- the same with uv pip install into a fresh uv venv -> same versions
- journey on the tool install against service-v0.1.0-rc.10 with Open Packs v0.4.0 foundation packs: init, charter-service.json,
  agent mission create (provenance source: charter, pack: foundation), next --result success (prompt: Governance: Charter activation my-project)
- --prerelease=allow (the old route) resolved httpx 1.0.dev6, which has no socks extra
- git clone at 66e2777e + uv sync --frozen --no-dev --extra charter also works cold (the lock records the client's release URL and hash)
- release index: openkitty-charter-client 0.2.0rc10 absent from the 13:01 UTC build (run 51590367411, no warning), present after the 14:28 build;
  the index rebuilds only on docs pushes to main or a dispatch. spec-kitty-cli: latest 4.0.0rc9, which declares no charter extra.
