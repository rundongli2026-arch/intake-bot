# LLC intake assistant

The assistant takes a new client through the firm's LLC intake and hands the result to the attorney. It does three things:

1. **Chat.** It asks the questions on the firm's *General Corporate Client Intake Form*, plus the questions the attorneys added, one at a time. Choice questions are answered with buttons, lists of people row by row, and the rest by typing.
2. **Handoff report.** Every answer, what is still undecided, and the questions the client asked.
3. **Draft documents.** The firm's LLC Agreement and Initial Consent templates with the blanks filled in from the answers.

> Demo only, not legal advice. Use synthetic or anonymized data only. Question rules are provisional until the attorney team confirms them.

This README is the technical documentation for whoever takes the code over. The last section is still to be written and is marked **TO WRITE**.

## Running it

You need [Python 3.10+](https://www.python.org/downloads/), [Node.js 20.9+](https://nodejs.org/) and your own OpenAI API key.

```bash
git clone https://github.com/rundongli2026-arch/intake-bot.git
```

```bash
cd intake-bot
```

```bash
python start.py
```

On macOS or Linux, use `python3 start.py`.

Paste your API key when asked (the input stays hidden). The script checks Python and Node.js, saves the key to the git-ignored `api.txt`, installs everything, starts both servers and opens the app. Click **Start a new intake** to begin; press `Ctrl+C` to stop. The first run takes a few minutes, later runs start in seconds.

`python start.py --reset-key` replaces the saved key. `--no-browser` skips opening a browser tab. If port 8000 or 3000 is busy, the next free port is used.

For development with auto-reload, run the two servers yourself: `python -m uvicorn backend.main:app --reload --port 8000` in the project folder and `npm run dev` in `frontend/`.

## How it works

```mermaid
flowchart TD
    A[Question list<br/>config/field_schema.yaml] --> D{Any question left?}
    D -- yes --> E[Ask the next question<br/>fixed wording]
    E --> F{How did the client answer?}
    F -- buttons, rows, checklist --> H[Rules record the answer as given]
    F -- typed --> G[Model labels the reply<br/>the only model call]
    G --> H
    H --> D
    D -- no --> I[Handoff report<br/>Word / Markdown / JSON]
    D -- no --> J[Draft documents<br/>blanks filled by rules from<br/>config/form_map.yaml]
```

Everything is done by fixed rules except one step:

| Step | Done by | Details |
|---|---|---|
| Pick the next question | Rules | The order of the question list, which follows the firm's form. One per turn. A question with a condition is asked only when an earlier answer triggers it. |
| Word the question | Rules | The fixed text in the question list. |
| Record a button, row or checklist answer | Rules | Stored exactly as selected, with the optional note. The model is not involved. |
| Understand a typed reply | **Model** | Returns one label only: answered, undecided, legal question, off topic, or no content. It never writes text for the client and never fills in or changes an answer. Without an API key, rules do this step less accurately. |
| Go back, skip, "same as above" | Rules | Recognised by fixed patterns before the model is asked. |
| Record a typed reply | Rules | The client's words are stored as written (the email and phone questions keep just the address or number). Legal questions are not answered; they go on the attorney list, as do questions and requests for advice written inside an answer or a note. |
| Decide what is still open | Rules | An undecided answer to a required question is asked once more; still open after two asks, or left to the attorney by the client, it is marked *For attorney*. |
| Build the report | Rules | Every answer, detail and note the client gave appears in the report. |
| Fill the document templates | Rules | A blank is filled only from a definite answer. See *Draft documents*. |

The model call is in `intake/llm.py`: the instruction text and its examples (`REPLY_SYSTEM`), the list of labels, and the settings (temperature 0, structured output so the reply can only be one of the labels, one retry). If there is no key or the call fails, the reply is labelled by the fixed rules instead and the page shows a warning; the chat never stops because of the model.

## The question list

All questions are in `config/field_schema.yaml`, in the order they are asked. Each has a tier, which decides how persistent the assistant is, and a kind, which decides how the client answers.

| Tier | Behaviour | Example |
|---|---|---|
| `required` | Must end with a definite answer or go to the attorney; asked up to twice | State of formation |
| `conditional` | Same as required, but only when its condition holds | Capital call terms, only if capital calls = Yes |
| `once` | Asked once; "to be discussed", "not sure yet" or no answer is accepted | Fiscal year |
| `record` / `derived` | Never asked; worked out by rules | Number of members |

| Kind | What the client sees | Example |
|---|---|---|
| `text` / `longtext` | A text box. Some offer "Same as above" or name buttons taken from earlier answers | Company address |
| `choice` | Buttons, an optional note, and for some options a detail box | Has anyone lent money to the company? |
| `rows` | A table with one row per person or item | Initial members |
| `checklist` | Tick boxes, each with an optional note | Background documents |

The settings a question can have:

| Setting | Meaning |
|---|---|
| `id` | Internal name. Other questions, the document map and the tests refer to it, so do not rename it casually. |
| `label` | Short name shown in the report and sent to the model as the topic. |
| `question` | The exact text shown to the client. |
| `section` | Which section of the list it belongs to. A section can have a condition of its own, which then applies to all its questions. |
| `tier`, `kind` | As in the two tables above. |
| `options` | The buttons of a `choice` question. |
| `detail_if`, `detail_label` | The options that open an extra text box, and the label of that box. |
| `columns` | The columns of a `rows` question; `required: true` on a column means the row is asked again if that box is empty. |
| `items` | The tick boxes of a `checklist` question. |
| `applies_if` | Ask only if an earlier answer matches: `{field, in: [...]}` for one of several answers, `{field, gte: n}` for a number at least `n`. |
| `prefill_from` | Earlier questions whose answer is offered as a "Same as above" starting point. |
| `pick_from` | Earlier `rows` questions whose names are offered as buttons. |
| `placeholder` | Grey hint text in the text box. |
| `source` | The number of the matching question on the firm's form, shown in the report. |
| `origin` | `attorney` for a question added at the attorneys' request; left out for a question from the form. |

`max_attempts` at the top of the file is how many times a required question is asked before it goes to the attorney.

Every question has a "Not sure yet" button; required and conditional questions also have "Leave it for the attorney". Questions marked `origin: attorney` were added at the attorneys' request; the rest cover every question on the firm's form.

## Handoff report

Built by `intake/report.py` from the saved chat, as Word or Markdown. Its parts, in order:

1. **Summary** — the key facts at a glance.
2. **Items for attorney review** — questions the client asked, items left for the attorney, and things the rules flagged (for example ownership that does not add up to 100%).
3. **Facts collected** — every question by section: status, answer, how it was given (button or typed), and the client's note.
4. **Changes made during the chat** — answers the client went back and changed.
5. **Open items** — questions with no definite answer.
6. **Not applicable** — questions skipped because their condition was not met.
7. **Draft documents** — every blank of every template: the value, where it came from, and a note for the attorney.
8. **Appendix** — the full chat transcript.

## Draft documents

After (or during) the chat, the assistant fills the blanks of the firm's Word templates from the answers: the LLC Agreement and the Initial Consent to start. It follows the team's content map, kept in `config/form_map.yaml`: each `[PLACEHOLDER]` is tied to one intake question or to a small named rule in `intake/forms.py` (for example "first manager listed"). No model is involved.

- A blank is filled only when the intake has a definite answer. Otherwise it stays in the draft exactly as it was (for example `[DATE]`).
- The handoff report has a section listing every blank: the value, the question it came from, and a note for the attorney (why it was left blank, or what to check).
- The templates in `templates/` are used unchanged; the assistant fills a copy.

## Backend API

The page talks to the backend through these calls (`backend/main.py`). They are also what another front end or system would use.

| Call | What it does |
|---|---|
| `GET /api/health` | Whether an API key was found, and which model is set. |
| `POST /api/sessions` | Start a chat. Returns the chat's id and the first question. |
| `GET /api/sessions/{id}` | The chat so far: messages, the open question and how to draw it, progress, attorney items. |
| `POST /api/sessions/{id}/reply` | Send one reply: `text` for a typed reply, or `answer` for buttons, rows or a checklist. `use_llm: false` labels typed replies by rules only. |
| `GET /api/sessions/{id}/report.md`, `report.docx` | The handoff report. |
| `GET /api/sessions/{id}/export.json` | Everything in one JSON file (see below). |
| `GET /api/sessions/{id}/documents` | For each template, what goes into each blank and why the rest stay empty. |
| `GET /api/sessions/{id}/documents/{form}.docx` | One filled draft; `{form}` is the form's `id` in `config/form_map.yaml`. |

The shapes of `answer` are listed at the top of `tools/chat_cli.py` and in `record_answer` in `intake/rules.py`. With the backend running, `http://localhost:8000/docs` shows every call and lets you try it.

## Saved data and export

Each chat is one file, `sessions/<id>.json`, rewritten after every reply; its structure is defined in `intake/state.py`. For each question it keeps the answer (`value`, plus `detail` and `client_note` where given), a `status`, where the answer came from (`source`: typed, button or worked out by a rule), the client's own words for a typed answer (`evidence`), how many times it was asked, and earlier answers that were changed (`history`). Beside the questions it keeps the messages and the list of attorney items.

`export.json` is the file meant for other systems. It is built from the session file on request and contains:

| Key | Content |
|---|---|
| `complete` | Whether the chat reached the end. |
| `fields` | One entry per question: its settings from the question list, whether it applied, the saved answer, and `value_text`, the answer as one readable string. |
| `open_items` | Ids of the questions still without a definite answer. |
| `attorney_items` | The list for the attorney, as text. |
| `documents` | The same content as the `documents` call above. |
| `transcript` | Every message of the chat. |

The reports are built from this same structure, so anything in a report is also in the export.

## Changing it

Most changes need no code:

| To change | Edit |
|---|---|
| A question's wording, order, tier, kind, options or condition; add or remove a question | `config/field_schema.yaml` |
| Phrases that mark a typed answer as undecided or as asking for advice | `undecided_phrases` and `advice_phrases` at the top of the same file |
| Which answer goes into which blank of a document | `config/form_map.yaml` |
| The documents themselves, or add a document | A Word template in `templates/`, plus its entry in `config/form_map.yaml` |
| Model | `gpt-4o-mini` by default. Set the `INTAKE_MODEL` environment variable to use another. |
| API key | `api.txt` in the project folder (or one folder up), created by `start.py`. It is never shown in the UI, logs, session files or reports. Everyone uses their own key. |
| Backend URL for the frontend | `NEXT_PUBLIC_API_URL`, set by `start.py`; defaults to `http://localhost:8000` |

Code is needed only for a new kind of answer control (`frontend/src/components/AnswerBox.tsx`, `intake/rules.py`) or a new rule for working out a document value (`intake/forms.py`).

## Project layout

```
start.py                   One-command setup and launcher
backend/main.py            FastAPI: sessions, replies, reports, draft documents (sessions saved to sessions/*.json)
intake/rules.py            Rule engine: next question, conditions, recording answers, attorney referral
intake/llm.py              The one model call: label a typed reply
intake/engine.py           Conversation flow
intake/forms.py            Draft documents: fills the blanks of the firm's templates from the answers
intake/report.py           Handoff report (Markdown and Word)
intake/export.py           Export JSON
config/field_schema.yaml   Question list and phrase lists
config/form_map.yaml       Which answer goes into which blank of each template
templates/                 The firm's Word templates, used unchanged
frontend/                  Next.js single page: start, draft documents and exports on the left, chat with answer controls on the right
tools/chat_cli.py          The same chat from the command line, one turn per call
samples/                   Filled-in copies of the firm's form (.docx), kept for reference; the app does not read them
docs/testing-notes.md      Raw notes from testing
tests/                     Unit tests, no API calls
```

## Tests

```bash
python -m pytest -q
```

The tests cover the question order, conditions, button and typed answers, attorney referral, "go back", the API, report generation and filling template blanks. Some of them guard the main promises: nothing the client gave is left out of the report, and every blank in the firm's templates is listed in the document map. They run without an API key.

To try a chat without the page, one turn per command:

```bash
python tools/chat_cli.py start demo.json
python tools/chat_cli.py say demo.json "Tidewater Kelp LLC"
python tools/chat_cli.py answer demo.json '{"option": "Yes"}'
python tools/chat_cli.py report demo.json report.md
```

`show` prints the open question again. Add `--llm` to label typed replies with the model; without it, rules only. The top of the file lists every answer shape.

## Data and security

This is a prototype that runs on one computer, with no sign-in. It has not been reviewed for use with real client data; use synthetic or anonymized data only.

| Data | Where |
|---|---|
| Each chat (questions, answers, notes, attorney items) | `sessions/<id>.json` on the computer running the backend, as plain text. Excluded from git; kept until deleted by hand. |
| Reports and draft documents | Not stored; built from the chat file each time they are downloaded. |
| The OpenAI API key | `api.txt`, plain text, excluded from git. |

One thing leaves the computer: when a client types a reply, the question, its short label and that one reply are sent to OpenAI, which returns a single label. Earlier answers and the rest of the chat are not sent. Answers given with buttons, tables or the checklist are not sent anywhere, and reports and drafts are built locally.

The templates in `templates/` belong to the firm. Keep the repository private while it holds them.

## Limitations and next steps — TO WRITE

Known so far:

- LLCs only, and the question list mirrors one version of the firm's form.
- Tiers, the two-ask limit and the conditions (member count, already formed) are provisional until the attorneys confirm them.
- A full intake is long, and every question is asked one at a time.
- Clients can change only their previous answer ("go back"); there is no review screen at the end.
- Typed answers are stored and inserted into drafts word for word. A typed reply that settles one part and leaves another open is recorded as answered.
- Both templates fit one company shape only (the LLC Agreement a single member who is also the manager, in Delaware; the Initial Consent two managers and two members, in Massachusetts). Other shapes are filled as far as the document map goes and flagged for the attorney.
- Documents the client has are only listed, never uploaded.
- No sign-in, no encryption, runs on one computer: not ready for real client data.
