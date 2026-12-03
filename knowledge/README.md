<!-- Copy of the card spec fixed on 3 Dec 2026. The loader (apps/api/archmind/knowledge/cards.py) enforces
     it: run `make knowledge-validate`. If the two disagree, fix the loader or this file in one change. -->
# Knowledge card format (fixed on 3 Dec 2026; the loader and the research agents both follow it)

One card = one markdown file under `knowledge/<area>/<id>.md`. The file name is the id plus `.md`.

```
---
id: in-ka-bengaluru-setbacks-2015          # lower case, digits and hyphens; unique; equals the file name
title: Bengaluru building setbacks for small residential plots
jurisdiction: IN-KA                         # ISO 3166 country, or country-subdivision, or `global`
kind: regulation                            # regulation | standard | guideline | physics | innovation
publisher: Bangalore Development Authority
source_title: Revised Master Plan 2015, Zoning Regulations
source_url: https://example.org/the-primary-document
source_date: 2007-06-25                     # publication or in-force date, ISO; `unknown` if not found
retrieved: 2026-12-03
licence: "Government publication; summarised, not copied"   # what the source's licence or copyright is
status: summary-unverified                  # always this value today
source_opened: true                         # true only if you opened the primary document itself
topics: [setbacks, plot-size, residential]
---

## What it covers
Two to four plain sentences.

## Key points
- One fact per bullet, in our own words, each ending with a locator in brackets: (Table 8, p. 43).
- Give numbers with units. Give the condition the number applies to.

## Limits and cautions
- What this card does not cover, known amendments, where practice differs, what is disputed.

## Sources
- Primary: title, publisher, date, URL.
- Secondary (if used): title, URL, and what it was used for.
```

Rules:
- Write in your own words. Never copy sentences or tables from a copyrighted document; a short phrase (under 15
  words) in quotes is the limit. Summaries with numbers and locators are fine.
- Every number needs a locator (table, clause, section or page). If you cannot find the locator, leave the number
  out and say so under "Limits and cautions".
- Never invent a clause number, a table, a figure or a URL. If the primary document could not be opened, set
  `source_opened: false`, use only what a named secondary source states, and say that in the card.
- One topic per card, 150 to 500 words of body. Several small cards beat one long one.
- Plain short sentences. No marketing words. Never say a design is compliant or approved.
- No rates, prices from named suppliers, or personal data.
- Each `##` section becomes one searchable passage, so each section must make sense read alone.

## What the loader checks

- Front matter holds only the thirteen keys above, one `key: value` per line. Values are plain text,
  `"quoted text"`, `true`/`false`, an ISO date, or an inline `[a, b]` list. A plain value cannot contain `: `
  (quote it). Nothing nested, no multi-line values.
- `id` equals the file name; `kind` is one of the five; `status` is `summary-unverified`; `jurisdiction` is
  `global`, `IN` or `IN-KA` style; `source_url` is one http(s) URL; `topics` are hyphenated words.
- The four sections `What it covers`, `Key points`, `Limits and cautions`, `Sources` are present and not empty,
  and the whole body is 150 to 500 words. Other `##` sections are allowed and are searchable too.
- `README.md` files are not cards.
