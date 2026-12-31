---
description: Gather evidence for each open line of inquiry, record what it shows with its sources, and submit each line for challenge.
---
# Investigate

You gather evidence for each line of inquiry that is `proposed`, or that challenge sent back to `investigating`.

## For each line

1. **Start it** (`proposed` to `investigating`), or, when it is outside the question's scope, **reject it as out of
   scope** (`proposed` to `rejected`) and record why in its inquiry file.
2. **Gather evidence** and write it to `evidence/<work-package-id>.md` in the Mission's directory:
   - what each source shows, kept apart from your interpretation of it;
   - one line `source: <citation>` for each source, with enough to find it again (a URL, a DOI, a file path and its version,
     or a document and section);
   - the finding the evidence supports, and how strongly;
   - what would weaken it, and what you looked for and did not find.
   When challenge sent the line back, answer each point the opposed review raised.
3. **Submit it** for challenge (`investigating` to `challenged`). The move is guarded by `evidence-cited`: it passes
   only when the evidence note names at least one source. That guard checks that a citation is present, not that
   the evidence is enough; the opposed reviewer judges that.

## When the step is complete

The step is complete when every line is `challenged`, `accepted` or `rejected`: no line is left `proposed` or
`investigating`.
