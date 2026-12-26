---
title: 'Executive Debrief House Style'
description: 'House style for Spec Kitty executive debriefs (what-happened reports): the long-form and one-pager layouts, readers and voice, and print treatment.'
doc_status: active
kind: Reference
updated: '2026-12-26T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
related:
- development/how-to/pr-landing
- changelog
---
# Debrief house style — executive debriefs ("what happened")

**Status:** the house style, shipped as the internal doctrine styleguide
[`packs/spec-kitty-internal/styleguides/executive-debrief.styleguide.yaml`](https://github.com/open-kitty/open-packs/blob/main/packs/spec-kitty-internal/styleguides/executive-debrief.styleguide.yaml).
This page is that artifact's detailed layout reference.
Core does not fetch the internal pack: the `packs/spec-kitty-internal/...` paths below are
paths in an `open-kitty/open-packs` checkout.
**Applies to:** the reports produced by the `kitty-report-debrief` pack skill — the
time-window "what landed since <T>" debrief and the milestone/label open-issue
snapshot.

## Two layouts

| | One-pager | Long-form debrief |
|---|---|---|
| Use when | counts and a few labelled clusters answer the question | readers need a mechanism explained, a trend shown, or a decision prepared |
| Length | 1 to 2 pages | about 5 to 12 pages |
| Source | a slot object (JSON) | one Markdown file |
| Renderer | `packs/spec-kitty-internal/assets/debrief/render-debrief.py` + `debrief-template.html`, printed with a headless browser | `packs/spec-kitty-internal/assets/open-kitty-branded-pdf.py` (pandoc + WeasyPrint) |
| Status shown by | pills and tiles | words and tables |
| Reference check | the renderer fails closed on a `#ref` outside `valid_refs` | the writer checks every `#ref` against the collector output and the saved supplemental files |

Both follow the same rules for facts, readers and voice (see "Voice & content
conventions" below). The Palette, Typography, One-pager layout grammar and Pill
vocabulary sections describe the one-pager template. The long form takes its
colours and type from the branded generator and needs no styling of its own.

## Long-form debrief

A long-form debrief is one Markdown file rendered by the branded PDF generator.
Do not build a cover, a footer or a stylesheet by hand: the generator draws
them from the design tokens. Its look is documented in
[`branded-document-generation.guide.md`](https://github.com/open-kitty/open-packs/blob/main/packs/spec-kitty-internal/toolguides/branded-document-generation.guide.md).

### Order (fixed)

1. **Cover**, set through generator arguments, not Markdown:
   - eyebrow: `Spec Kitty · Executive Debrief`
   - title: `WTF happened with <X>` or `WTF happened since <T>`, two lines at most
   - subtitle: the subject and the period, one line
   - lede: two or three sentences a reader can stop after
   - three meta chips: `AS OF` (date), `SCOPE` (repository), `FOR` (the readers,
     as the requester named them, separated by ` · `)
2. **Executive summary**, one page, readable alone:
   - **Bottom line.** Three to six sentences.
   - One small table of headline counts or a before/after comparison.
   - **What happened.** A numbered list of three to five items. Each starts with
     a bold one-sentence claim, then gives the evidence.
   - **Still open.** Optional, one sentence pointing at Open risks.
   - **What we need from leadership.** Two to four decisions, each with the
     fact that forces it.
3. **Parts** (`Part A. …`, `Part B. …`) with subsections. Four to six themes in
   total across the parts. Tables for before/after and for lists of four or
   more comparable items; prose for mechanisms.
4. **Open risks.** One table: Risk, Why it matters, Issue, Owner. Write the risk
   as the consequence for a user or a release. Issue is the ref with its
   priority, or "none filed". Owner is the GitHub assignee at collection time,
   "unassigned", or the role that must decide.
5. **Appendix: method, sources and caveats.** The Method line, scope and as-of,
   a definition for any measure that could be read two ways, the data files,
   and the caveats as a list.

### Headings

The generator draws a first-level heading (`#`) as a part title with a yellow
underline and a second-level heading (`##`) as a left-ruled subsection. The body
passed to the generator therefore starts at `# Executive summary`, with
`# Part A. …`, `# Open risks` and `# Appendix: …` at the same level. The document
title lives on the cover and is not repeated as a heading.

### Charts

Add a chart only for a trend or a comparison the reader would otherwise rebuild
from a table. One measure and one axis per chart. Title it with the measure and
the unit, label values directly when there are few marks, and draw it from a
collected file. Save it as SVG beside the Markdown and include it as an image.
A white chart card on the page is fine.

### Render

```bash
python packs/spec-kitty-internal/assets/open-kitty-branded-pdf.py \
  --input body.md --output debrief.pdf \
  --eyebrow "Spec Kitty · Executive Debrief" \
  --title "WTF happened<br>since 4.0.0rc5" \
  --subtitle "Four days on main after the fifth release candidate" \
  --lede "Two or three sentences." \
  --footer-center "SINCE 4.0.0RC5 · 2026-10-06" \
  --meta "AS OF=2026-10-06" --meta "SCOPE=open-kitty/spec-kitty" \
  --meta "FOR=CTO · CEO · CPO · Head of QA · maintainers"
```

Then open the PDF and look at every page: a table header alone at a page
bottom, a chart label that collides with its title, or a cover chip that wraps
badly is fixed in the Markdown or the arguments, not left in.

### Supplemental facts

The collector returns merged PRs, closed issues and headline counts. A long-form
debrief often needs more: open P0s, milestone counts, nightly runs, git
statistics, file sizes. Read each with `gh` or `git` into a file under `raw/`
beside the collector output, and list those files in the appendix. Every number
and every `#ref` in the report must be in the collector output or one of those
files. A fact that was not saved does not go in.

## Look — taken from Open Kitty Design

The colours, typefaces and mark of both layouts come from
[Open Kitty Design](https://github.com/open-kitty/open-kitty-design) (its `--ok-*`
tokens, DINish and JetBrains Mono, and the Open Kitty shield), through the
generator and the one-pager template in the `spec-kitty-internal` pack. This page
no longer restates a palette or a type scale: when you need a value, read it from
the tokens. The one-pager template's move to those tokens is open-packs#520; until
it lands, the template in the pack is the reference for its look.

Two print rules hold whatever the tokens are:

1. **Never split a top-level block across a page** (`break-inside: avoid` on the
   tile row, the highlights, each section card and each table; `break-after: avoid`
   on `h2`), so every continuation page begins with a whole block.
2. **Status colour carries status only**: good and attention, never the brand
   accent.

## One-pager slot contract

The one-pager's synthesis step produces exactly one JSON object, the slots the
renderer fills into the template, and nothing else. Every `#NNNN` in any slot
must appear in the collector's `valid_refs`; the renderer fails closed on any
other. Meta-line values come from the collector's `meta`, tile numbers from its
`metrics`, and `method` is copied from `meta.method` (extend it only with true
caveats).

```jsonc
{
  "eyebrow": "SPEC KITTY · EXECUTIVE OVERVIEW",
  "title": "What landed since Friday morning",
  "meta_line": "Window: … · main at <sha> · Repos: …",   // built from meta
  "lede": "1–3 sentence synthesis of the window or scope.",
  "tiles": [{"n": "47", "label": "pull requests merged", "class": ""},
            {"n": "18", "label": "P0 issues still open", "class": "alert"}],
  "highlights_heading": "The bottom line",                // or "Key takeaways"
  "highlights": [{"pill": "SHIPPED", "pill_class": "shipped", "text": "…"},
                 {"pill": "WATCH",   "pill_class": "watch",   "text": "…"}],
  "body_heading": "What shipped, by theme",               // or "By cluster"
  "sections": [{"title": "1. Protecting user work", "count": "8 PRs · 9 P0s",
                "intro": "…", "items": [{"pill": "P0", "text": "…", "refs": "#5050"}]}],
  "decisions_heading": "What's next and needs a decision", // window mode only
  "decisions": [{"item": "…", "status": "PR OPEN", "owner": "the maintainer"}],
  "authors_line": "One maintainer authored 40 of 46 engine PRs; …",
  "method": "<copy meta.method verbatim>"
}
```

The collector's JSON carries `meta` (mode, filters, `main_shas`, the generated
`method` line), `metrics`, `authors`, `pull_requests`, `closed_issues`,
`open_issues` and `valid_refs`. The template dialect is `{{ SLOT }}` for a
scalar, `<!-- @each NAME -->` to repeat a block and `<!-- @if NAME -->` to keep
one when the value is non-empty.

## One-pager layout grammar (fixed order)

0. **Brand mark** — the logo the template ships
   (`packs/spec-kitty-internal/assets/debrief/logo.png`), top-left, ~52px.
1. **Eyebrow** — mono, uppercase, tracked: `SPEC KITTY · EXECUTIVE OVERVIEW`.
2. **Title** — the question answered: *What landed since Friday morning* /
   *Milestone 19 — "M3 Missions land honestly": open issues*.
3. **Meta line** — mono, generated from `meta`: window (both timezones), `main`
   SHA, repos / snapshot date. Never hand-typed.
4. **Lede** — 1–3 sentences of synthesis.
5. **Tiles** — one bordered card row of the headline metrics; the
   attention number (open P0s) uses `.n.alert` (red).
6. **Highlights** — "The bottom line" (window) / "Key takeaways" (scope), each
   line led by a pill.
7. **Body sections** — "What shipped, by theme" (window) / "By cluster" (scope),
   each a card with a mono title, a right-aligned count, an intro, and a
   ref-bearing bullet list. 4–6 sections; never more.
8. **Decision table** (window only) — Item / Status / Owner.
9. **Footer** — "Who shipped it" (author attribution) + the generated **Method**
   line.

## Pill vocabulary

| Pill | Status colour | Meaning |
|------|---------------|---------|
| `SHIPPED` | good | landed in this window |
| `WATCH` | attention | open risk / still catching up |
| `P0` | attention | release-blocking item |

Status uses `STATUS`-style words in the decision table
(`ON MAIN, UNTAGGED`, `PR OPEN`, `AWAITING CALL`, `FILED`), mono, muted.

## Voice & content conventions

These apply to both layouts. General report voice (plain words, few em-dashes,
no puffery, every number attributed) comes from the `report-writing` styleguide
and is not repeated here.

- **Name the readers.** A debrief goes to leadership (for example CTO, CEO,
  CPO, Head of QA) and to the maintainers in one document. Ask who it is for if
  the request does not say, and put them on the cover (`FOR`) or in the meta
  line.
- **Write the top for the least technical named reader.** The executive summary
  (or the lede and highlights) must work for someone who knows the product but
  not the code. Module names, gate names, error codes and lane mechanics belong
  in the parts and the appendix. Explain an internal term in one clause the
  first time it appears: "`consolidate`, the command that lands finished work".
- **BLUF, consumer-first.** Lead each bullet with the impact a user/operator
  saw, then the mechanism. Plain language, active voice, concrete before→after.
- **End the summary with the ask.** Close with what the readers must decide,
  each decision next to the fact that forces it. If nothing needs deciding, say
  so in one line.
- **Name the failure class when it fits.** The recurring "silent and exit 0"
  framing (a command that destroys/hides/mis-lands work while reporting success)
  is the house way to describe the most damaging defects. Use it where the
  collected defects are of that kind. Do not force it onto a debrief about
  something else, such as CI runtime.
- **Say what the data does not show.** "A correlation, not a proven cause."
  "Three days and 119 runs: an early signal, not a settled trend." When a claim
  rests on an earlier debrief rather than on this collection, say so in the
  sentence.
- **State uncomfortable facts plainly and once.** A release shipped under a
  waiver, one author on most PRs, more issues opened than closed: give the
  count, put it in Open risks, and do not soften or repeat it.
- **Consumer-impact lens for release scopes.** Foreground consumer-facing,
  silent-false-success defects; hold internal/loud/unreachable ones off the top.
- **Method-footer honesty (non-negotiable):**
  - Every number is queried, stated as such — never estimated.
  - "closed as fixed" (GitHub's reason) ≠ "verified fixed" (a linked PR); say
    *closed* for anything not verified (the #4891 caveat).
  - Impact tags in scope mode are a preliminary read until code-verified — say so.
  - Author attribution comes from the PR author field.

## Promotion (done)

This house style is now shipped as an activatable styleguide artifact in the
internal Charter Pack: `packs/spec-kitty-internal/styleguides/executive-debrief.styleguide.yaml`
(it *refines* `report-writing` and is *suggested* by the
`executive-debrief-generation` procedure, which is in `org-charter.yaml`'s
`required_procedures`). Internal doctrine never ships to consumers, it governs how
*we* report. That YAML is the durable, activatable doctrine; this page is the
detailed layout reference it links to. Both renderers take their brand assets
from Open Kitty Design (see "Look" above).
