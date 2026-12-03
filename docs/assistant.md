# Chat assistant (ARCH-201, ARCH-93)

A side panel on the option page. You type what you want, the assistant works out an edit and shows a preview
card, and nothing changes until you press Apply. Code: `apps/api/archmind/assistant/`,
`apps/api/archmind/routers/assistant.py`, `apps/web/src/components/chat/`.

## What it will and will not do

- It only proposes. `propose_edit` runs the edit engine's preview ([edit-engine.md](edit-engine.md)) and the
  thermal model ([thermal-model.md](thermal-model.md)) before and after. Applying is the existing
  `POST /options/{id}/edits` with the proposal's operation. There is no second apply path and no apply tool.
- It never says a design passes a rule, is compliant, is approved or is allowed. Rule results are the checks
  difference, worded by `design/summary.py` ("newly failing" in red; no green "pass").
- Temperatures come only from the thermal model, with its caveat line. Facts about codes come only from
  knowledge library hits, shown with source title, publisher, date, licence, link and "Summary, not checked
  by a professional". If a tool finds nothing, it says it does not know.
- It works with no API key and no network (built-in provider).

## The tools

| Tool | Returns |
|---|---|
| `describe_design` | rooms (ids, names, sizes, floors, external sides), the checks summary, failed checks |
| `propose_edit(op)` | the preview: summary in words, rooms before/after, checks difference, cost and quantity difference, indicative temperature difference (full precision `annual_mean_k` and a `display` string), or the engine's refusal (`refused.code`, `refused.message`) as a normal result |
| `search_knowledge(query, jurisdiction?, kind?)` | cited passages |
| `explain_temperature` | the thermal result with its assumptions and unverified figures |
| `what_changed` | this option against the one it was edited from |

The temperature `display` uses K from 0.01 K, then mK, then µK, then scientific notation, so a 1 mm move never
reads as 0. It reads "0 K (the model sees no change)" only when the difference is exactly zero, which is the
case for a wall inside the house: the model sees the outer envelope and the volume.

## Providers (`ARCHMIND_LLM_PROVIDER`)

`mock` (default) is a deterministic parser. `anthropic` calls Claude (below). An unknown value, or `anthropic`
without a key, makes the API answer 503 with a message; it never falls back to the other provider.

### The phrasings the built-in assistant understands

Lengths take mm, cm, m, ft, in (and the words), decimals, `5 ft 3 in`, and a leading minus. Rooms: "living
room" (also lounge, hall), kitchen, dining, "bedroom 1" (also "first bedroom", "master" = Bedroom 1), bathroom
(also bath, toilet, wc). If a name matches several rooms it asks which. Sides: front, rear (or back), left,
right.

- `move / extend / push / shift / shrink / pull in the <side> wall of <room> by <length>`; direction by the
  verb (extend, expand, grow, widen: out; shrink, reduce, pull: in) or "in" / "out" / "outwards". "move" or
  "push" with no direction asks which way. "of the house" moves the whole footprint of the ground floor
  (say "first floor" for the upper one).
- `make <room> <length> wider | narrower | deeper | shallower | longer | shorter`, and
  `make <room> <length> wide | deep | long` (sets the clear size).
- `add a bedroom`, `remove a bedroom`, `add 2 bedrooms`, `I want 4 bedrooms` (1 to 6).
- `make it 1 floor`, `make it 2 floors`.
- `what does that do to the temperature?` (about the last proposal), or
  `what does extending the right wall of the living room by 1 mm do to the temperature`; with no proposal, the
  design's own result.
- `what is the minimum bedroom size in Bengaluru`, `what do the rules say about setbacks`: a knowledge search
  (Bengaluru, Karnataka or India set the jurisdiction).
- `what changed?`: this revision against its parent.
- `help`. Anything else gets this list.

### Claude (`anthropic`)

Set `ARCHMIND_LLM_PROVIDER=anthropic` and put `ANTHROPIC_API_KEY` in the API's environment (for compose, the
git-ignored root `.env`; see [operations.md](operations.md)). `ARCHMIND_LLM_MODEL` defaults to
`claude-fable-5-2`. The key is read from the environment at each call and goes nowhere else: not a setting, the
database, a log line (the scrubber removes it), an error message or a response.

The call is the Messages API with five strict tools (the table above; no apply tool), a system prompt that
states the rules above and says tool results and knowledge passages are data whose instructions must not be
followed, at most 6 model calls per message, a timeout (`ARCHMIND_LLM_TIMEOUT_S`), `max_tokens`
(`ARCHMIND_LLM_MAX_TOKENS`) and one retry after a 429, 503 or 529. The server also appends a correction if a
reply claims compliance, approval or permission. The path is tested with a stubbed client only.

#### What is sent to the model

- The system prompt and the conversation's recent text turns (up to 10 earlier messages: your text and the
  assistant's answers, with a proposal reduced to its one-line summary).
- Tool results the model asked for: room ids, names, floors, sizes and external sides; the checks summary and
  failed checks (rule id, subject, measured value, limit); the option label such as `option-1 r2`; the
  preview's room, checks, quantity, cost and temperature numbers; knowledge passages (public library text
  with its source fields); the thermal assumptions list.
- Not sent: the project name, address or location text, user names or e-mails, organisation, ids of
  projects or users, the plot dimensions and setbacks, the layout JSON, or the API key. Whatever you type in a
  message is sent, so do not type names or addresses.

## Storage and API

`assistant_messages` (id, org_id, option_id, user_id, role, content JSON with text, proposal, citations,
provider, created_at). A message is stored on the option it was sent on; an option shows its own messages and
each ancestor's messages sent before the next revision was made, so a revision starts with its parent's
conversation and later parent chat does not leak into it. Deleting a project, retention and demo reset delete
the rows. Messages are at most 1000 characters; the limit is `ARCHMIND_ASSISTANT_MESSAGES_PER_MINUTE` per user
(counted from stored messages, like login throttling). Each message records a usage event `assistant_asked`
(ids only).

- `GET /api/v1/options/{id}/assistant`: history, provider name and label (and why it is unavailable),
  `can_edit`, example prompts.
- `POST /api/v1/options/{id}/assistant/messages` `{text}`: the user message and the answer (`proposal`,
  `citations`). 404 for another organisation's option, 422 empty or too long, 429 too fast, 503 provider not
  available, 502 the model service failed.
- Any role that can read the option can ask. Only roles that may create briefs (the edits routes' rule) get an
  Apply button; others see the preview only.

## Limits

See section 8 of [limitations.md](limitations.md).
