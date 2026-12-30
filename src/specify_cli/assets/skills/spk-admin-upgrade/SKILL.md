---
name: spk-admin-upgrade
description: "Upgrade Spec Kitty installations and refresh generated commands, skills and agent files."
---

# spk-admin-upgrade

Use this skill when the user asks to upgrade Spec Kitty or repair stale
generated assets after a version change.

## Flow

1. Identify installed version and project version.
2. Run the supported upgrade command.
3. Review the output: the lines it changed, the files it kept because they were
   edited, its warnings, and the commit it made.
4. Re-run setup/doctor checks with `spk-admin-setup-doctor`.
5. Do not edit generated installed skills directly; update source skills or
   command templates.

## Rule

`spec-kitty upgrade` runs no migration chain: it brings the project's files to
this release in one step and commits what it changed. Treat its output as the
list of what changed and what was kept. Fix the underlying source only when the
output reveals a real product defect.
