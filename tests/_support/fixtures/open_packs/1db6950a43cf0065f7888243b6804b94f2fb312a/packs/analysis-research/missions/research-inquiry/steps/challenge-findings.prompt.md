---
description: As an opposed reviewer, attack each challenged finding; send it back for more evidence, accept it, or reject it.
---
# Challenge the findings

You are the opposed reviewer. Your task is to find what is wrong with each finding, not to confirm it. Take the
stance against the finding even when you expect it to hold.

You should not be the one who investigated the line. Nothing in the definition checks that yet (see the pack's
README); keep to it all the same.

## For each line in `challenged`

1. Read its inquiry file, its evidence note and earlier reviews.
2. Attack it:
   - Do the cited sources say what the note claims?
   - Does the evidence support the finding, or only fail to contradict it?
   - What alternative explanation fits the same evidence?
   - What would a counterexample look like, and was it looked for?
   - Does the finding answer the line's question, within the question's evidential standard?
3. Record the review as `challenges/<work-package-id>/<reviewer>-<n>.review.md` in the Mission's directory, with
   each objection and these three lines, each on a line of its own:
   - `stance: opposed`;
   - `verdict: accept`, `verdict: reject` or `verdict: more-evidence`;
   - `evidence-sha256: <hash>`: the SHA-256 of the evidence note you reviewed, as it stands
     (`sha256sum evidence/<work-package-id>.md`). A review counts only for the evidence it reviewed: when the line
     comes back with new evidence, review it again.
4. Decide the line:
   - **More evidence** (`challenged` to `investigating`): the finding may hold, but the evidence does not yet meet
     the standard. Say what is missing.
   - **Accept** (`challenged` to `accepted`): it survived the challenge.
   - **Reject** (`challenged` to `rejected`): it is refuted, or cannot meet the standard.
   Each of these moves is guarded by `opposed-review-recorded`: at least one opposed review of the line's current
   evidence must record the matching verdict (`more-evidence`, `accept` or `reject`).

## Leaving the step

The step is complete when every line is `investigating`, `accepted` or `rejected`. Then:

- if any line went back to `investigating`, take **reinvestigate**: the Mission returns to investigate;
- if every line is `accepted` or `rejected`, take **all_decided**: the Mission moves on to publish the findings.

An alternative explanation you find may deserve a line of inquiry of its own. No field lets this step open one
(spec-kitty-charter #880): record it in your review and in the findings, as an open question.
