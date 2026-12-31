---
description: Frame the research question, the evidential standard an answer must meet, and the lines of inquiry to open, one Work Package each.
---
# Frame the question

You open a research inquiry. The question you frame here is what every later step answers to.

## What this step produces

- **`question.md`** in the Mission's directory, stating:
  - the question, in one or two sentences;
  - why it is asked, and what decision or work the answer serves;
  - the **evidential standard**: what kind of evidence would answer it, and what would count against an answer;
  - what is out of scope;
  - the **budget** for the inquiry (time or effort), and the **exit criteria**: what record to make if the
    standard cannot be met within the budget. The definition has no early end (spec-kitty-charter #883): to end
    early, reject the open lines with that record.
- **One file per line of inquiry**, `inquiries/<work-package-id>.md`, each stating the hypothesis or sub-question
  the line pursues and what evidence would settle it.

Each line of inquiry is one Work Package on the `research-inquiry` lifecycle, starting in `proposed`. Name the
file after the Work Package's id: the guards of later steps find a line's files by that id.

## How to frame it

- State the objective and the standard, and leave the route and the conclusion open: a framing that presumes its
  answer leaves nothing to investigate.
- Make each line answerable on its own, so that it can be accepted or rejected without the others.
- Prefer a few sharp lines to many vague ones. A line that turns out to be out of scope is rejected in the
  investigate step, with the reason.

Open at least one line. A question with no sub-questions is framed as a single line, which pursues the question
itself. The step is complete when `question.md` exists, with an inquiry file for each line opened.
