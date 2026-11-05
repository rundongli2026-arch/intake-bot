# LLC intake follow-up assistant (MVP)

The client first fills in the firm's *General Corporate Client Intake Form* (Word). This app reads the form, follows up only on what is missing or unclear, and produces a handoff report for the attorney.

> Demo only, not legal advice. Use synthetic or anonymized data only. The fields and follow-up rules are provisional until the attorney team confirms them.

## Quick start

You need [Python 3.10+](https://www.python.org/downloads/), [Node.js 20.9+](https://nodejs.org/) and an OpenAI API key of your own.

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

Paste your API key when asked. The input stays hidden while you paste, which is normal. The script then opens the app in your browser. Click any form under **Samples** to start a conversation, and press `Ctrl+C` in the terminal to stop.

The first run takes a few minutes. Later runs reuse the saved key and installed packages, so they start quickly with the same command.

`start.py` does the following:

- Checks your Python and Node.js versions, and tells you what to install if one is missing or too old.
- Saves your key to `api.txt` and checks it with OpenAI. If OpenAI rejects the key, it asks again.
- Creates a virtual environment in `.venv` and installs the Python packages.
- Installs the frontend packages.
- Starts the backend and frontend. If port 8000 or 3000 is taken, it uses the next free port.

| Command | Purpose |
|---|---|
| `python start.py --reset-key` | Replace the saved API key |
| `python start.py --no-browser` | Start without opening a browser tab |

If you leave the key blank, the app still runs: a yellow notice appears in the chat and replies are classified by rules instead of the model.

## API keys and what stays out of the repo

The repo contains no real keys. These are listed in `.gitignore` and are never committed:

| File or folder | Contents | Notes |
|---|---|---|
| `api.txt` | OpenAI API key | Created by `start.py`. The app looks in the project root, then one folder up. |
| `frontend/.env.local` | Backend URL | Optional. `start.py` sets the URL itself. |
| `sessions/` | Conversation records (JSON) | Created at runtime. |
| `.venv/`, `frontend/node_modules/`, `frontend/.next/` | Dependencies and build output | Created by `start.py`. |

Everyone should use their own key. Don't put a key in code, the README or screenshots. The key is read only from `api.txt` and never appears in the UI, logs, session files or reports. If a key is ever committed, revoke it in the OpenAI dashboard right away and create a new one.

**Model:** `gpt-4o` is preferred. If the key's OpenAI project doesn't have access to it, the app falls back to `gpt-4o-mini` (the home page shows the current model). Set the `INTAKE_MODEL` environment variable to choose another one.

## Manual setup

Only needed if you want to run the two servers yourself, for example to use auto-reload while developing. Use two terminals.

**Backend**

```powershell
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```

On macOS or Linux, activate with `source .venv/bin/activate`.

**Frontend**

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The frontend finds the backend through `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`), which you can override in `frontend/.env.local` (see `frontend/.env.example`). Create `api.txt` by hand using `api.example.txt` as the template.

## Project structure

```
start.py                   One-command setup and launcher
backend/main.py            FastAPI: sessions, follow-ups, export, reports (sessions saved to sessions/*.json)
intake/parser.py           Rule-based Word form parser (52 questions, checkboxes, blanks)
intake/rules.py            Rule engine: applicability, gap ordering, follow-up limits, attorney referral, merge checks
intake/llm.py              GPT calls: one quality check on import + one extraction per turn (structured outputs)
intake/engine.py           Conversation orchestration
intake/report.py           Handoff report: Markdown / Word built by rules from the exported JSON (no LLM)
config/field_schema.yaml   Fields, tiers, triggers, form question numbers, follow-up templates (most requirement changes go here)
frontend/                  Next.js frontend: single page (import / samples / export on the left, chat on the right)
samples/                   5 synthetic sample forms (.docx), used by the Samples list and the automated tests
tests/                     Unit tests (no API calls)
docs/                      Architecture overview (architecture-en.html / architecture-zh.html)
```

## How it works

1. **Read the form (rules only, no model).** The 52 questions are split by their question text and mapped to the field table. Every field goes through the same general rules:
   - Blank: missing
   - "To be discussed" or "Unknown" checked: undecided
   - Several options checked, or text written with nothing checked: needs clarification
   - Text contains an undecided or advice-seeking phrase (`undecided_phrases` / `advice_phrases` in `field_schema.yaml`, such as TBD, not sure, no preference, should we, recommend): undecided, and any question the client wrote goes on the attorney list
   - Anything else: filled
2. **Find the gaps.** The order is required, then conditionally required, then ask-once, with one field per turn. Ask-once fields are only asked when blank.
3. **Follow up with general templates.** `In the question "<full form question>", you wrote: "<original text>". It sounds like this is still open. Would you like to decide it now, or leave it for the attorney?` (for blank questions: `The question "<question>" was left blank. <follow-up>`). "If yes, ..." questions also include the main question they depend on.
4. **Handle the client's reply.** The model does one thing: it classifies the reply (answered / undecided / legal_question / off_topic) and names the field it answers (an enum, with few-shot examples). The code records the original reply text directly. Without an API key, rules do the classification.
5. **Wrap up.** A required or conditional field still unanswered after 2 attempts, or one the client hands off, is marked For attorney. Legal questions are not answered; they go on the attorney list. Once everything is satisfied the conversation ends and the report can be downloaded.

Questions added from Molly's email (with no matching question on the form) cover regulation, day-to-day control, outside financing, promised equity, loans, IP origin, founders' existing agreements and vesting. They are ask-once fields that are always asked, with "If you already covered this in your form, just say so." added to the question. When the client says it's already on the form, the field is noted as covered in the form and the attorney reads the original text. "Documents already filed" is asked only if the company is already formed. "Open items" is the closing question.

Known trade-off: the general rules don't understand meaning, so they can't catch ownership that doesn't add up to 100%, incomplete addresses, or two states listed without "no preference". All of that stays in the handoff report's original text for the attorney to judge. To adjust the sensitivity, edit the phrase lists.

## Interface

A single page. The left column has **Import** (upload a .docx), **Samples** (5 synthetic forms) and **Export** (report as Word / Markdown, data as JSON). The right side is the chat. Clicking a sample or uploading a file starts a new conversation. The session id is in the URL, so refreshing keeps the conversation. After a conversation ends, typing "go back" returns to the previous question.

## Manual test checklist

| # | Action | Expected |
|---|---|---|
| 1 | Click Biotech Halcyon | The first question is state of formation (the form says no preference), quoting the original text and asking directly |
| 2 | Reply `Let's go with Massachusetts.` | Confirmation `Got it — noted under State of formation: "…"` |
| 3 | Reply `Should we pick Delaware for tax reasons?` | Says it can't give legal or tax advice, notes the question for the attorney, asks the original question again |
| 4 | Reply `decide it now` | Replies `Sure — go ahead.` with the specific question, records nothing |
| 5 | Reply `leave it for the attorney` | The field goes to the attorney |
| 6 | Reply `go back` or `i want to answer the last question` | Returns to the previous question and undoes the last record |
| 7 | Reply `what do you mean?` | Asks again in plain language |
| 8 | Reply `It's in the form` to an added question | Noted as covered in the form |
| 9 | Click Fintech Brightledger | No gaps in required fields, goes straight to the added questions |
| 10 | Click the three Export buttons | Downloads the Word and Markdown reports and the JSON; the JSON contains no `sk-` |
| 11 | Refresh the page | The conversation is still there |
| 12 | Rename `api.txt`, restart the backend and chat | A yellow notice appears in the chat, the conversation continues by rules, nothing crashes |
| 13 | Upload an unrelated .docx | Red message saying only the firm's form template is supported |

## Automated tests

Run these with the virtual environment active (see Manual setup):

```bash
python -m pytest -q
```

34 tests, no API calls: parsing, checkboxes, blanks, conditional applicability, skipping sections 4/5 for single-member LLCs, already-formed triggers, ordering, attorney referral, allow-list checks, offline conversations finishing for all 5 samples, report generation, and a check that every answer on the form appears in the report.

## Known limitations and open items for the attorney team

- Supports only this version of the firm's Word form, and only LLCs. If a client mentions a corporation, it is only recorded.
- Required tiers, the follow-up limit and the three inferred dependencies (member count, already formed, IP in contributions) are all provisional.
- Clients can't yet change a completed field in chat. If the chat contradicts the form, the chat value overwrites it (the history is kept in the JSON's `history`).
- Sensitive data such as SSNs isn't blocked (only the prompt tells the model not to record it). File upload in chat isn't supported.
- Ownership is collected as percentages only. Address completeness isn't defined.
