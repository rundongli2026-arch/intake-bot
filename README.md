# LLC intake assistant

The assistant asks a client the questions on the firm's *General Corporate Client Intake Form*, plus the questions the attorneys added, one at a time in a chat. Choice questions are answered with buttons, lists of people row by row, and the rest by typing. At the end it produces a handoff report for the attorney.

> Demo only, not legal advice. Use synthetic or anonymized data only. Question rules are provisional until the attorney team confirms them.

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
```

Everything is deterministic except one step:

| Step | Done by | Details |
|---|---|---|
| Pick the next question | Rules | The order of the question list, which follows the firm's form. One per turn. A question with a condition is asked only when an earlier answer triggers it. |
| Word the question | Rules | The fixed text in the question list. |
| Record a button, row or checklist answer | Rules | Stored exactly as selected, with the optional note. The model is not involved. |
| Understand a typed reply | **Model** | Returns one label only: answered, undecided, legal question, off topic, go back, or no content. It never writes text for the client and never fills in an answer. Without an API key, rules do this step less accurately. |
| Record a typed reply | Rules | The client's words are stored as written. Legal questions are not answered; they go on the attorney list, as do questions and requests for advice written inside an answer or a note. |
| Decide what is still open | Rules | An undecided answer to a required question is asked once more; still open after 2 asks, or left to the attorney by the client, it is marked *For attorney*. |
| Build the report | Rules | Every answer, detail and note the client gave appears in the report. |

Question tiers, set in `config/field_schema.yaml`:

| Tier | Count | Behaviour | Example |
|---|---|---|---|
| `required` | 9 | Must end with a definite answer or go to the attorney; asked up to 2 times | State of formation |
| `conditional` | 16 | Same as required, but only when its condition holds | Capital call terms, only if capital calls = Yes |
| `once` | 42 | Asked once; "to be discussed", "not sure yet" or no answer is accepted | Fiscal year |
| `record` / `derived` | 2 | Never asked; worked out by rules | Number of members |

Question kinds: `text`, `longtext`, `choice` (buttons, with an optional detail box), `rows` (one row per person or item) and `checklist`. 11 of the questions were added at the attorneys' request (`origin: attorney`); the other 56 askable questions cover all 53 questions on the firm's form.

## Draft documents

After (or during) the chat, the assistant fills the blanks of the firm's Word templates from the answers: the LLC Agreement and the Initial Consent to start. It follows the team's content map, kept in `config/form_map.yaml`: each `[PLACEHOLDER]` is tied to one intake question or to a small named rule in `intake/forms.py` (for example "first manager listed"). No model is involved.

- A blank is filled only when the intake has a definite answer. Otherwise it stays in the draft exactly as it was (for example `[DATE]`).
- The handoff report gets a section listing every blank: the value, the question it came from, and a note for the attorney (why it was left blank, or what to check).
- The firm's templates are in `templates/` and are used unchanged. To add a document, put its template there and list its blanks in `config/form_map.yaml`; the page then shows a download link for it.

## Quick start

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

## Configuration

| What | Where |
|---|---|
| Questions, their order, kinds, tiers, conditions and wording | `config/field_schema.yaml`. Most requirement changes go here and need no code change. |
| Phrases that mark an answer as undecided | `undecided_phrases` and `advice_phrases` at the top of the same file |
| Model | `gpt-4o-mini` by default. Set the `INTAKE_MODEL` environment variable to use another. |
| API key | `api.txt` in the project folder (or one folder up), created by `start.py`. It is never shown in the UI, logs, session files or reports. Everyone uses their own key. |
| Backend URL for the frontend | `NEXT_PUBLIC_API_URL`, set by `start.py`; defaults to `http://localhost:8000` |

For development with auto-reload, run the two servers yourself: `python -m uvicorn backend.main:app --reload --port 8000` in the project folder and `npm run dev` in `frontend/`.

## Project layout

```
start.py                   One-command setup and launcher
backend/main.py            FastAPI: sessions, replies, exports (sessions saved to sessions/*.json)
intake/rules.py            Rule engine: next question, conditions, recording answers, attorney referral
intake/llm.py              The one model call: label a typed reply
intake/engine.py           Conversation flow
intake/forms.py            Draft documents: fills the blanks of the firm's templates from the answers
intake/report.py           Handoff report (Markdown and Word)
intake/export.py           Export JSON
config/field_schema.yaml   Question list and phrase lists
config/form_map.yaml       Which answer goes into which blank of each template
templates/                 The firm's Word templates, used unchanged
frontend/                  Next.js single page: start / export on the left, chat with answer controls on the right
tools/chat_cli.py          The same chat from the command line, one turn per call
samples/                   5 filled-in copies of the firm's form (.docx), kept for reference; the app no longer reads them
tests/                     Unit tests, no API calls
```

## Tests

```bash
python -m pytest -q
```

39 tests covering the question order, conditions, button and typed answers, attorney referral, "go back", the API, report generation, filling template blanks, and a check that nothing the client gave is left out of the report. They run without an API key.

## Further documentation

[docs/technical-documentation.md](docs/technical-documentation.md) covers data and security, and has open sections for "changing it without writing code" and "limitations and next steps", with raw notes from testing.

## Known limitations

- LLCs only, and the question list mirrors one version of the firm's form.
- Required tiers, the follow-up limit and the conditions (member count, already formed) are provisional.
- A full intake is about 50 questions asked one at a time; related short questions are not yet grouped on one screen.
- Clients can change only their previous answer ("go back"); there is no review-and-edit screen at the end.
- A typed reply is recorded under the question that was asked, even if it also mentions something another question covers.
- A typed reply that answers one part and leaves another open is recorded as answered. The open part is in the report text but not on the attorney list.
- Documents are only listed, never uploaded.
- Draft documents: both templates assume one fixed shape (the LLC Agreement a single member who is also the manager, in Delaware; the Initial Consent two managers and two members, in Massachusetts). Other shapes are filled as far as the content map goes and flagged for the attorney.
- Sensitive data such as SSNs is not blocked; the EIN question asks for a name only.
