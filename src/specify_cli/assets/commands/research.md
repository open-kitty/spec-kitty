---
description: Capture discovery findings before specification
---
# /spec-kitty.research - Capture discovery findings before specification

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
2. Scaffold the research artifacts the Mission's definition supplies (it says so when the definition supplies none):

   ```bash
   spec-kitty research --mission <handle>
   ```

3. See where the Mission stands, and ask for its next step when the previous step's work is complete:

   ```bash
   spec-kitty next --agent <agent> --mission <handle>
   spec-kitty next --agent <agent> --mission <handle> --result success
   ```

4. Read the prompt file Spec Kitty names and follow it.
