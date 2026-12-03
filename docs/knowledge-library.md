# Knowledge library (ARCH-197)

A small library of cited summaries of rules, standards, guidance and physics that bear on house design.
Each entry is a card in `knowledge/<area>/<id>.md`. Search finds the passage and shows it with its source,
publisher, date, licence and a link to the original.

## Card format

Fixed in [knowledge/README.md](../knowledge/README.md) (a copy of the spec, plus what the loader checks).
Cards use a strict subset of YAML front matter, read by our own parser (`archmind/knowledge/cards.py`)
because PyYAML is only a transitive dependency. Each `##` section becomes one passage.

## Checking and loading

- `make knowledge-validate` checks every card and exits non-zero with `file:line: message` for each problem.
  CI's api job runs it, so a bad card fails the build.
- `make knowledge-ingest` loads the cards into the database. It validates first and loads nothing if any card
  is bad. A card whose content hash is unchanged is not touched, an edited card is replaced, a card whose file
  is gone is removed. Rerunning changes nothing. It refuses an empty folder (a wrong path would otherwise
  delete the library) unless `--allow-empty` is given.
- In Compose, `./knowledge` is mounted read-only at `/knowledge` in the api container (the api image is built
  from `apps/api`, which cannot see the repo root). Edits are seen without a rebuild; run `make up` once so the
  container is recreated with the mount.
- Outside Compose: `python -m archmind.cli knowledge-ingest knowledge`.

## Search

`archmind.knowledge.search(db, query, *, jurisdiction=None, kind=None, limit=5) -> list[Hit]`.
PostgreSQL full text with the `english` configuration (stemming, so "setback" finds "setbacks"), built with
`websearch_to_tsquery`, so quotes, operators and odd characters in user text cannot cause an error. All words
must match. Topics and the card title weigh most, then the section heading, then the body. A jurisdiction of
`IN-KA` also returns `IN` and `global` cards, most specific first. No match gives an empty list.

API (any signed-in user): `GET /api/v1/knowledge/search`, `/knowledge/sources`, `/knowledge/sources/{id}`.
Every item carries its source's citation fields and `status`. The web page is `/knowledge`.

## What it is not

- It returns cited summaries. It never decides whether a design passes a rule, and the rule checks do not read it.
- Every card is `summary-unverified`: no professional has checked it, and the web page says so on every result.
- No embeddings, no vector search and no model call yet; matching is by words.
- The corpus is public and shared by all organisations.
