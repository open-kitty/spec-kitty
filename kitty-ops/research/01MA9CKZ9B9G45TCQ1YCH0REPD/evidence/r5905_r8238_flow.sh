#!/usr/bin/env bash
# Own reproduction for #5905 on the installed spec-kitty (rc9). Arg1: dir, Arg2: extra create args.
set -u
R=$1; shift; rm -rf "$R"; mkdir -p "$R/home" "$R/repo"
export HOME=$R/home XDG_CONFIG_HOME=$R/home/.config XDG_CACHE_HOME=$R/home/.cache XDG_DATA_HOME=$R/home/.local/share SPEC_KITTY_NO_UPGRADE_CHECK=1
cd "$R/repo"; git init -q -b main; git config user.name QA; git config user.email qa@example.invalid; git config commit.gpgsign false
timeout 300 spec-kitty init --ai claude --non-interactive >../init.log 2>&1 || { echo init failed; exit 1; }
timeout 300 spec-kitty agent mission create hello --mission-type software-dev --friendly-name "Hello" --purpose-tldr "Say hello" --purpose-context "A tiny mission to exercise implement." --json "$@" > ../create.json 2>&1; echo "create exit=$?"
SLUG=$(python3 -c 'import json;t=open("../create.json").read();d=json.loads(t[t.index("{"):]);print(d.get("mission_slug") or d.get("slug"))'); echo "slug=$SLUG branch=$(git branch --show-current)"
D=kitty-specs/$SLUG
cat > $D/spec.md <<'S'
# Hello

## Purpose
Print hello.

## Functional Requirements
| ID | Title | Statement | Priority | Status |
|----|-------|-----------|----------|--------|
| FR-001 | Hello | As a user, I want `hello.py` to print hello, so that I am greeted. | High | Open |

## Success Criteria
- SC-001: running hello.py prints hello.
S
git add -A; git commit -qm "spec" 
timeout 300 spec-kitty agent mission setup-plan --mission $SLUG --json > ../plan.json 2>&1; echo "setup-plan exit=$?"
printf '# Plan\n\nWrite hello.py.\n' > $D/plan.md
printf '# Tasks\n\n## Work Package WP01: hello\n- [ ] T001 write hello.py\n' > $D/tasks.md
mkdir -p $D/tasks; printf -- '---\nwork_package_id: WP01\ntitle: hello\ndependencies: []\nsubtasks: [T001]\nrequirement_refs: [FR-001]\nowned_files: [src/hello.py]\nauthoritative_surface: src/\ncreate_intent:\n  - src/hello.py\n---\n# WP01 hello\n\n- [ ] T001 write hello.py\n' > $D/tasks/WP01-hello.md
git add -A; git commit -qm "plan and tasks"
timeout 300 spec-kitty agent mission finalize-tasks --mission $SLUG --json > ../fin.json 2>&1; echo "finalize exit=$?"; tail -c 300 ../fin.json; echo
echo "branch=$(git branch --show-current) status: $(git status --porcelain | tr '\n' ' ')"
printf '\nOPERATOR DRAFT NOTE\n' >> $D/tasks.md
HEAD0=$(git rev-parse HEAD)
timeout 300 spec-kitty implement WP01 --mission $SLUG --auto-commit > ../impl.log 2>&1; echo "implement exit=$?"; tail -8 ../impl.log
echo "--- commits since: "; git log --format='%h %s' --name-status $HEAD0..HEAD | head -20
echo "--- draft note in which refs:"; for ref in $(git for-each-ref --format='%(refname:short)' refs/heads); do git show $ref:$D/tasks.md 2>/dev/null | grep -q "OPERATOR DRAFT" && echo "  $ref"; done
echo "status after: $(git status --porcelain | tr '\n' ' ')"
