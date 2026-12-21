---
description: Cross-artifact consistency and quality analysis
---
# /spec-kitty.analyze - Cross-artifact consistency and quality analysis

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

1. Take the Mission handle from the user input. If there is none, ask the user which Mission to work on.
2. See where the Mission stands, without changing anything:

   ```bash
   spec-kitty next --agent <agent> --mission <handle>
   ```

3. When the previous step's work is complete, ask Spec Kitty for the next step:

   ```bash
   spec-kitty next --agent <agent> --mission <handle> --result success
   ```

   It issues the step the Mission's definition orders next and names its prompt file. If it reports `blocked`, its reason says what is missing.
4. Read the prompt file it names and follow it. If Spec Kitty issues a step other than `analyze`, the Mission's definition orders its steps differently: follow the step it issued.
5. When that step's work is done, run the command of step 3 again.

Persist the analysis report the step produces with:

```bash
spec-kitty agent mission record-analysis --mission <handle> --agent <agent> --input-file <report.md>
```
