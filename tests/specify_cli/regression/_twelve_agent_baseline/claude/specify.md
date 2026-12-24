---
description: Create a mission specification
---
<!-- spec-kitty-command-version: 3.1.2a3 -->

## Startup Upgrade Check

Run this at most once per active agent session before the first Spec Kitty command workflow.
If you already ran `spec-kitty upgrade --agent-check --json` in this session, reuse that result and skip this block.
Do not run or announce an upgrade check again for later Spec Kitty commands in the same session.
Otherwise, before continuing, run:

```bash
spec-kitty upgrade --agent-check --json
```

If JSON `action` is `none`, continue.
If `action` is `auto_upgrade`, run `upgrade_command` before continuing. If it fails, tell the user and continue with the current Spec Kitty version.
If `action` is `guidance`, show `upgrade_note` briefly, then continue.
If `action` is `prompt`, ask the user with the host-native question UI when available:

`Spec Kitty {latest_version} is available. You are on {installed_version}. Upgrade now?`

Use these choices:

1. Upgrade now (recommended) - record `upgrade_now`, run `upgrade_command`, then continue.
2. Always keep me up to date - record `always`, run `upgrade_command`, then continue.
3. Not now - record `not_now`, then continue.
4. Never ask again - record `never_ask`, then continue.

Record the selected choice before continuing:

```bash
spec-kitty upgrade --agent-choice <upgrade_now|always|not_now|never_ask> --agent-latest <latest_version> --json
```

If no host-native question UI is available, present the same four choices in plain text and wait for the user.
In non-interactive hosts, choose `not_now` and continue.


# /spec-kitty.specify - Create a mission specification

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty).

## How this command works

This command is a thin shell: it says how to drive Spec Kitty and carries no step guidance of its own. The guidance for a step comes from the Mission itself: Spec Kitty reads the step prompt from the Mission Type definition recorded in the Mission when it was created, and hands it to you as a prompt file.

That step prompt is one source of guidance, not the only one. You may also consult the project's governance directly (for example its Charter; `spec-kitty charter context --action <action>` shows what Spec Kitty's governance provider answers for an action) and use your own native guidance.

In the commands below, `<agent>` is your agent key (for example `claude` or `codex`) and `<handle>` is the Mission's `mission_slug`, `mission_id` or `mid8`.

## Steps

1. If the user input names an existing Mission, use its handle and go to step 4.
2. List the Mission Types a Mission can be created from:

   ```bash
   spec-kitty mission-type list
   ```

   In a governed project these are the ones its Charter activation puts in force; otherwise the ones the project supplies. If none is listed, stop and tell the user: in a governed project, that Charter puts no Mission Type in force; otherwise, that a definition must be supplied first (`spec-kitty mission-type add <path>`). If `list` refuses, report its code and message and stop. Choose the type that fits the user input; ask the user when it is ambiguous.
3. Create the Mission, with a short kebab-case slug derived from the user input:

   ```bash
   spec-kitty agent mission create <slug> --mission-type <type> --json
   ```

   Use the `mission_slug` it returns as `<handle>`.
4. Ask Spec Kitty for the Mission's next step:

   ```bash
   spec-kitty next --agent <agent> --mission <handle> --result success
   ```

   It issues the step the Mission's definition orders next and names its prompt file. If it reports `blocked`, its reason says what is missing.
5. Read the prompt file it names and follow it. When that step's work is done, run the command of step 4 again for the step after it.
