#!/usr/bin/env bash
# Regenerate the released-version upgrade fixtures for test_retirement_upgrade.py (WP04 T019).
#
# Each archive is a project set up by a RELEASED spec-kitty, never by the code under test:
#   project-3.2.7.tgz     spec-kitty-cli==3.2.7     (PyPI)
#   project-4.0.0rc8.tgz  spec-kitty-cli==4.0.0rc8  (PyPI)
#   project-4.0.0rc9.tgz  spec-kitty-cli 4.0.0rc9   (the released instrument on PATH: rc9 is served
#                                                   from the release index, not PyPI)
# Steps per version: `init . --ai claude --non-interactive`, `charter interview --defaults`,
# `charter generate`, then a few hand-authored files under the incumbent governance paths
# (a project-pack directive and a glossary; for 3.2.7 also the pre-cutover .kittify/doctrine/).
# The archive holds the working tree without .git; the test commits it itself.
#
# global-commands-3.2.7/ holds the user-level command files that 3.2.7 init wrote for the three
# commands 4.0 retired (merge, charter, dashboard), byte for byte: the Markdown render from
# ~/.claude/commands and the TOML render from ~/.gemini/commands (3.2.7 wrote every agent's
# directory, whichever agents the project configured). Their sha256 is the removal proof in
# src/specify_cli/runtime/agent_commands.py (#8818). .gitattributes keeps them byte-exact.
#
# Usage: generate.sh <output-dir>   (needs network for uv to fetch the released wheels)
set -euo pipefail
out="$(cd "${1:?output dir}" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

for version in 3.2.7 4.0.0rc8 4.0.0rc9; do
  project="$work/$version"
  mkdir -p "$project"
  export HOME="$work/home-$version" XDG_CONFIG_HOME="$work/xdg-config-$version" XDG_DATA_HOME="$work/xdg-data-$version"
  mkdir -p "$HOME"
  if spec-kitty --version 2>/dev/null | grep -qx "spec-kitty-cli version $version"; then
    sk=(spec-kitty)
  else
    sk=(uv tool run --from "spec-kitty-cli==$version" spec-kitty)
  fi
  (
    cd "$project"
    git init -q -b main
    git config user.email fixture@example.com
    git config user.name Fixture
    echo "seed" > README.md
    git add -A && git commit -qm seed
    "${sk[@]}" init . --ai claude --non-interactive
    "${sk[@]}" charter interview --defaults --json
    "${sk[@]}" charter generate --json
    mkdir -p .kittify/charter-packs/directives .kittify/glossaries
    printf 'id: team-review\ntitle: Team review\nintent: Every change is reviewed by a second person.\n' > .kittify/charter-packs/directives/team-review.directive.yaml
    printf 'terms:\n  - term: lane\n    definition: A team-authored definition.\n' > .kittify/glossaries/team.glossary.yaml
    if [ "$version" = "3.2.7" ]; then
      mkdir -p .kittify/doctrine/directives
      printf 'id: legacy-team\ntitle: Legacy team directive\n' > .kittify/doctrine/directives/legacy-team.directive.yaml
    fi
  )
  tar --exclude=.git -czf "$out/project-$version.tgz" -C "$project" .
  if [ "$version" = "3.2.7" ]; then
    mkdir -p "$out/global-commands-3.2.7"
    for command in merge charter dashboard; do
      cp "$HOME/.claude/commands/spec-kitty.$command.md" "$HOME/.gemini/commands/spec-kitty.$command.toml" "$out/global-commands-3.2.7/"
    done
  fi
done
