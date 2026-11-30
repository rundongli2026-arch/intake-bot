# Technical documentation

For whoever takes this prototype over. Sections marked **TO WRITE** are still open; each one says what it should cover.

| # | Section | Status |
|---|---|---|
| 1 | What it does | See the README |
| 2 | Running it | See the README |
| 3 | What is done by rules and what by the model | See the README |
| 4 | Changing it without writing code | **TO WRITE** |
| 5 | Data and security | Written |
| 6 | Limitations and next steps | **TO WRITE** (raw notes in the appendix) |

## 1–3. What it does, running it, rules and model

These are in the [README](../README.md): the flow diagram, the step-by-step table of what the rules and the model each do, the quick start and the project layout. They are kept there so they are the first thing a new reader sees.

## 4. Changing it without writing code — TO WRITE

Owner: _________

Most changes need only the two files in `config/`. This section should give short, numbered steps for each task below, written by someone who has just done the task by following their own steps.

- [ ] Change the wording of a question
- [ ] Add a question (which keys are required, where its position in the file matters, how to make it conditional on an earlier answer)
- [ ] Add or change the options of a button question, and make an option open a detail box
- [ ] Add a phrase that should count as "not decided yet" or as "asking for advice"
- [ ] Add a blank to an existing document (`config/form_map.yaml`)
- [ ] Add a new document template (file in `templates/`, entry in `config/form_map.yaml`)
- [ ] Check the change: run `python -m pytest`, then try it in the page or with `python tools/chat_cli.py`
- [ ] What still needs code: a new kind of answer control, or a new rule for working out a document value (`intake/forms.py`)

## 5. Data and security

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

## 6. Limitations and next steps — TO WRITE

Owner: _________

This section should tell a reader, in plain language, what the prototype cannot do yet and what to do next, in priority order. The README has a short "Known limitations" list; the raw notes below have the detail from testing. Suggested outline:

- [ ] What was tested, and how far the results can be trusted
- [ ] Limitations a client would notice
- [ ] Limitations an attorney would notice in the report and the draft documents
- [ ] Recommended next steps, in order
- [ ] Questions that only the firm can answer

## Appendix: raw notes from testing (30 Nov 2026)

Material for section 6. Not edited for readers.

**How it was tested**

- Six full chats with AI-simulated clients (one owner, two owners, three owners including a company; formed and not yet formed; terse and talkative). Typed replies were labelled by `gpt-4o-mini` in five of the six.
- One full chat clicked through in a real browser, and one entered on a team member's own computer.
- The two firm templates were filled for several of these clients and opened to check the layout.
- 40 automated tests. No real client and no attorney has used it.

**What clients ran into**

- Legal terms are not explained. Asked "what do you mean?", the assistant can only repeat the question. Needs one plain-language line per hard term, written or approved by the firm.
- The same thing seems to be asked more than once: company name and address (twice each on the firm's form), who the owners are, who manages, and the lender / advisor / dispute party again under "other parties" and "adverse parties".
- About 55 questions, one per turn, with little acknowledgement of what the client says.
- The wording assumes the company is not formed yet ("What exact name would you like…"), which is odd for a company that already exists.
- A client can change only the previous answer ("go back"). There is no review screen at the end.
- When a row table is sent back because a required box is empty, the table comes back empty and everything must be typed again.

**What an attorney would notice**

- Typed answers are stored and inserted word for word, so a draft can contain a whole sentence where a name or address belongs. Such values are flagged, not cleaned.
- A typed answer that settles one part and leaves another open ("…we have not discussed death or divorce") is recorded as complete.
- A note that asks for help without a question mark ("not sure what is normal") is not put on the attorney list.
- Both templates fit one company shape only: the LLC Agreement a single member who is also the manager (Delaware), the Initial Consent two managers and two members (Massachusetts). For other shapes the draft is filled as far as the map goes and flagged, and is not usable as it is.
- `[DATE]` in the LLC Agreement stands for two different dates, so it is never filled.
- `[SUBSIDIARY NAME]` in the Initial Consent has no intake question behind it.
- For a single-member company the Economics and Operating agreement sections are skipped entirely, including what happens on the owner's death and transfers of the interest.

**A trial of letting the model tidy typed answers before they go into a draft** (not built; 60 values from the six simulated clients)

- 37 unchanged, 23 changed. Of the 23: 9 clearly better, 5 correctly left blank (for example "no clue, whoever the accountant says"), 4 turned a tentative answer into a definite one ("Probably me, Mirela, unless Petra says otherwise" became "Mirela", rated High confidence by the model), 4 wrongly kept only the first of several addresses, 1 still not usable.
- The model added no words that were not in the client's answer; every error was a deletion.
- If built: tidy typed answers only, never values from buttons or row tables; flag tentative wording by rule from the client's original words, not by the model's own confidence; show the original next to the tidied value and mark it as AI-tidied.

**Open questions for the firm**

- Are the Economics and Operating agreement sections right to appear only with two or more members? What should a single-member client still be asked?
- Should vesting be asked of a single-member company?
- Of the eleven questions added at the attorneys' request, which should be conditional and which required?
- Is a limit of two asks right before an item goes to the attorney?
- The attorneys' list asks clients to provide copies of documents; the prototype only lists them.
- Is there a different LLC Agreement template for companies with more than one member?
- May the model tidy a client's words if every tidied value is marked for review?
- Who reviews a draft, and what do they want to see first?
