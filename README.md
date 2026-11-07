# LLC intake follow-up assistant

A client fills in the firm's *General Corporate Client Intake Form* (Word). This bot reads the form, asks about only the answers that are missing or undecided, one question at a time, and produces a handoff report for the attorney.

> Demo only, not legal advice. Use synthetic or anonymized data only. Field rules are provisional until the attorney team confirms them.

## How it works

```mermaid
flowchart TD
    A[Client's intake form .docx] --> B[Parse the 53 questions<br/>rules only]
    B --> C[Field table<br/>each field: filled / missing / undecided / vague]
    C --> D{Any gap left?}
    D -- yes --> E[Ask one question<br/>from a fixed template]
    E --> F[Client replies]
    F --> G[Model classifies the reply<br/>the only model call]
    G --> H[Rules record the reply<br/>verbatim]
    H --> D
    D -- no --> I[Handoff report<br/>Word / Markdown / JSON]
```

Everything is deterministic except one step:

| Step | Done by | Details |
|---|---|---|
| Read the form | Rules | Blank = missing. "To be discussed" or "Unknown" ticked = undecided. Several options ticked, or text with nothing ticked = vague. Text containing a phrase from `undecided_phrases` or `advice_phrases` (such as *TBD*, *not sure*, *should we*) = undecided, and any question the client wrote goes on the attorney list. |
| Pick the next question | Rules | Required fields first, then conditional, then ask-once. One per turn. |
| Word the question | Rules | A fixed template that quotes the client's own text: *In the question "…", you wrote: "…". This part still seems open. …* |
| Understand the reply | **Model** | Returns two labels only: the kind of reply (answered, undecided, legal question, off topic, go back, covered in the form) and which field it answers. It never writes text for the client. Without an API key, rules do this step less accurately. |
| Record the reply | Rules | The client's words are stored as written. Legal questions are not answered; they go on the attorney list. A required field still open after 2 attempts, or one the client hands off, is marked *For attorney*. |
| Build the report | Rules | Every answer on the form appears in the report, including answers the rules did not follow up on. |

Field tiers, set in `config/field_schema.yaml`:

| Tier | Count | Asked when | Example |
|---|---|---|---|
| `required` | 10 | Missing, vague or undecided, up to 2 times | State of formation |
| `conditional` | 14 | Same as required, but only when its condition holds | Capital call terms, only if capital calls = Yes |
| `once` | 36 | Blank, once; "to be discussed" counts as answered | Fiscal year |
| `record` | 4 | Never; shown in the report when the form has an answer | Entity type |
| `derived` | 2 | Never; inferred by rules and used only in conditions | Number of members |

Ten fields are questions the attorney added that are not on the form: regulation, day-to-day control, outside investment, promised equity, loans, IP origin, founder agreements, vesting, documents already filed (asked only if the company already exists) and open items for the attorney, which closes the conversation. The rest are always asked, with "If you already covered this in your form, just say so." appended.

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

Paste your API key when asked (the input stays hidden). The script checks Python and Node.js, saves the key to the git-ignored `api.txt`, installs everything, starts both servers and opens the app. Click a form under **Samples** to start a conversation; press `Ctrl+C` to stop. The first run takes a few minutes, later runs start in seconds.

`python start.py --reset-key` replaces the saved key. `--no-browser` skips opening a browser tab. If port 8000 or 3000 is busy, the next free port is used.

## Configuration

| What | Where |
|---|---|
| Fields, tiers, conditions, question wording | `config/field_schema.yaml`. Most requirement changes go here and need no code change. |
| Phrases that mark an answer as undecided | `undecided_phrases` and `advice_phrases` at the top of the same file |
| Model | `gpt-4o-mini` by default. Set the `INTAKE_MODEL` environment variable to use another. |
| API key | `api.txt` in the project folder (or one folder up), created by `start.py`. It is never shown in the UI, logs, session files or reports. Everyone uses their own key. |
| Backend URL for the frontend | `NEXT_PUBLIC_API_URL`, set by `start.py`; defaults to `http://localhost:8000` |

For development with auto-reload, run the two servers yourself: `python -m uvicorn backend.main:app --reload --port 8000` in the project folder and `npm run dev` in `frontend/`.

## Project layout

```
start.py                   One-command setup and launcher
backend/main.py            FastAPI: sessions, replies, exports (sessions saved to sessions/*.json)
intake/parser.py           Word form parser
intake/rules.py            Rule engine: field status, gaps, question templates, recording replies
intake/llm.py              The one model call: classify a reply
intake/engine.py           Conversation flow
intake/report.py           Handoff report (Markdown and Word)
intake/export.py           Export JSON
config/field_schema.yaml   Field definitions and phrase lists
frontend/                  Next.js single page: import / samples / export on the left, chat on the right
samples/                   5 synthetic sample forms (.docx)
tests/                     Unit tests, no API calls
```

## Tests

```bash
python -m pytest -q
```

35 tests covering parsing, field rules, question ordering, attorney referral, offline conversations for all 5 samples, report generation, and a check that no answer on the form is left out of the report. They run without an API key.

## Known limitations

- Supports only this version of the firm's Word form, and only LLCs.
- Required tiers, the follow-up limit and the inferred dependencies (member count, already formed) are provisional.
- A reply that answers one part and leaves another open (such as "vesting for A and B, C still undecided") is recorded as answered. The open part is in the report text but not on the attorney list.
- Clients cannot change a completed field in chat except through "go back" to the previous question.
- Sensitive data such as SSNs is not blocked; only the prompt tells the model not to record it.
