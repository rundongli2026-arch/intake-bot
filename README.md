# LLC intake assistant

The assistant takes a new client through the firm's LLC intake in a chat, then prepares two things for the attorney:

1. **Chat.** It asks the questions on the firm's *General Corporate Client Intake Form*, plus the questions the attorneys added, one at a time. Choice questions are answered with buttons, lists of people row by row, and the rest by typing.
2. **Handoff report.** Every answer, what is still undecided, and the questions the client asked.
3. **Draft documents.** The firm's LLC Agreement and Initial Consent templates with the blanks filled in from the answers.

> Demo only, not legal advice. Use synthetic or anonymized data only. Question rules are provisional until the attorney team confirms them.

This README is the technical documentation for whoever takes the code over. Two sections are still to be written and are marked **TO WRITE**.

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

Every question has a "Not sure yet" button; required and conditional questions also have "Leave it for the attorney". Questions marked `origin: attorney` were added at the attorneys' request; the rest cover every question on the firm's form.

## Draft documents

After (or during) the chat, the assistant fills the blanks of the firm's Word templates from the answers: the LLC Agreement and the Initial Consent to start. It follows the team's content map, kept in `config/form_map.yaml`: each `[PLACEHOLDER]` is tied to one intake question or to a small named rule in `intake/forms.py` (for example "first manager listed"). No model is involved.

- A blank is filled only when the intake has a definite answer. Otherwise it stays in the draft exactly as it was (for example `[DATE]`).
- The handoff report has a section listing every blank: the value, the question it came from, and a note for the attorney (why it was left blank, or what to check).
- The templates in `templates/` are used unchanged; the assistant fills a copy.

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

### Step by step — TO WRITE

Owner: _________

Short, numbered steps for each task below, written by someone who has just done the task by following their own steps.

- [ ] Change the wording of a question
- [ ] Add a question (which keys are required, why its position in the file matters, how to make it depend on an earlier answer)
- [ ] Add or change the options of a button question, and make an option open a detail box
- [ ] Add a phrase that should count as "not decided yet" or as "asking for advice"
- [ ] Add a blank to an existing document
- [ ] Add a new document template
- [ ] Check the change: run the tests, then try it in the page or with `python tools/chat_cli.py`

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

The tests cover the question order, conditions, button and typed answers, attorney referral, "go back", the API, report generation and filling template blanks. Two of them guard the main promises: nothing the client gave is left out of the report, and every blank in the firm's templates is listed in the document map. They run without an API key.

## Data and security

This is a prototype that runs on one computer. It has not been reviewed for use with real client data, and the points below are the reasons.

### What is stored, and where

| Data | Where | Form |
|---|---|---|
| Each chat: every question, every answer, notes, the items flagged for the attorney | `sessions/<id>.json` on the computer running the backend | Plain JSON text, not encrypted |
| Reports and draft documents | Not stored. Built from the session file each time they are downloaded | |
| The firm's document templates | `templates/` in the repository | Word files, unchanged |
| The question list and the document map | `config/` in the repository | YAML text |
| The OpenAI API key | `api.txt` in the project folder (or one folder above) | Plain text; excluded from git by `.gitignore` |

`sessions/` is also excluded from git. Nothing deletes session files; they stay until someone removes them by hand.

### What leaves the computer

One thing only: when a client **types** a reply, the backend sends OpenAI (model `gpt-4o-mini` by default, set with `INTAKE_MODEL`) these three items:

1. the question that was asked,
2. the short label of that question (for example "State of formation"),
3. the client's typed reply, in full.

The model returns one word (answered, undecided, legal question, off topic, no content). It is not sent earlier answers, the client's name, or the rest of the chat. Whatever the client types in that one reply is sent as it is, including anything sensitive they choose to type.

Answers given with buttons, row-by-row tables or the checklist are not sent anywhere. Building the report and filling the document templates happens on the computer with no model call.

If there is no key, or the call fails, the reply is labelled by fixed rules instead and the page shows a warning. The chat keeps working.

### Who can reach it

- There is **no sign-in and no access control**. Anyone who can open the page can start a chat.
- A chat is identified by a random 12-character id in the page address (`?s=...`). Anyone who has that address and can reach the backend can read the whole chat and download its report and draft documents.
- As started by `python start.py`, the backend listens on `localhost:8000` only and the page calls it at that address, so in practice it is usable only from the computer it runs on.
- The backend accepts requests from any web origin (CORS is open). This is harmless while it listens on localhost only and must be restricted before it is put on a network.
- There is no HTTPS. Traffic between the page and the backend is unencrypted, which again only matters once it leaves one computer.

### Sensitive information

- The assistant never asks for a Social Security number. The EIN question asks for a name only.
- Nothing stops a client from typing an SSN, a bank detail or anything else into a text box. It would be stored in the session file and, if typed as a reply, sent to OpenAI.
- The repository contains five filled-in sample intake forms in `samples/` and the firm's two templates in `templates/`. The samples are fictional. The repository is private; keep it private while it holds the firm's templates.

### Before any use with real clients

In rough order of importance:

1. Put it behind sign-in, and tie each chat to the client and matter it belongs to.
2. Decide where session data lives, encrypt it, and set a retention and deletion rule.
3. Agree with the firm whether client text may be sent to an outside model provider at all, under what terms, and whether a model hosted under the firm's own agreement is required.
4. Detect and block SSNs and similar identifiers in typed text before it is stored or sent.
5. Restrict CORS to the real page address and serve everything over HTTPS.
6. Keep a record of who viewed or downloaded a report.

## Limitations and next steps — TO WRITE

Owner: _________

Known so far:

- LLCs only, and the question list mirrors one version of the firm's form.
- Tiers, the two-ask limit and the conditions (member count, already formed) are provisional until the attorneys confirm them.
- A full intake is 55 to 60 questions, asked one at a time.
- Clients can change only their previous answer ("go back"); there is no review screen at the end.
- Typed answers are stored and inserted into drafts word for word. A typed reply that settles one part and leaves another open is recorded as answered.
- Both templates fit one company shape only (the LLC Agreement a single member who is also the manager, in Delaware; the Initial Consent two managers and two members, in Massachusetts). Other shapes are filled as far as the document map goes and flagged for the attorney.
- Documents the client has are only listed, never uploaded.

This section should be rewritten for a reader in plain language, in priority order. [docs/testing-notes.md](docs/testing-notes.md) has the detail: how it was tested, what simulated clients ran into, what an attorney would notice, a trial of letting the model tidy typed answers, and the open questions for the firm. Suggested outline:

- [ ] What was tested, and how far the results can be trusted
- [ ] Limitations a client would notice
- [ ] Limitations an attorney would notice in the report and the draft documents
- [ ] Recommended next steps, in order
- [ ] Questions that only the firm can answer
