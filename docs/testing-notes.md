# Notes from testing (30 Nov 2026)

Raw material for the "Limitations and next steps" section of the README. Not edited for readers.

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
