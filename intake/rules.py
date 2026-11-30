"""Rule engine: deterministic code only, no model calls.

Decides which question is next, whether a question applies, how an answer is recorded and
when an item goes to the attorney.

  clicked "not sure yet", ticked "To be discussed"/"Unknown",
  or typed an undecided / advice-seeking phrase               -> undecided
  typed text that matches no button, or a required box blank  -> vague
  asked to leave it for the attorney                          -> attorney
  anything else                                               -> filled
"""
from __future__ import annotations

import re

from .schema import UNDECIDED_OPTIONS, FieldDef, Schema
from .state import FieldState, IntakeState

DONE_ALWAYS = {"filled", "na", "attorney", "skipped"}
DONE_ONCE = DONE_ALWAYS | {"vague", "undecided"}
NOT_MEMBER = re.compile(r"pool|reserved|unallocated|proposed", re.I)
EMPTY = (None, "", [])


# ---------------- showing an answer as text ----------------

def _row_text(row: dict, f: FieldDef) -> str:
    return " / ".join(str(row.get(c["key"]) or "—").strip() for c in f.columns)


def value_text(f: FieldDef, fs: FieldState) -> str:
    """The answer as plain text: used in the transcript, in "same as above" and in the report."""
    v = fs.value
    if v in EMPTY:
        return ""
    if not isinstance(v, list):
        return str(v)
    if f.kind == "rows":
        return "\n".join(_row_text(r, f) for r in v)
    if f.kind == "checklist":
        return "\n".join(x["item"] + (f" — {x['note']}" if x.get("note") else "") for x in v)
    return ", ".join(map(str, v))


def _short(v, n=160) -> str:
    s = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    s = " | ".join(" ".join(line.split()) for line in s.splitlines() if line.strip())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


# ---------------- values worked out by rules ----------------

def _member_rows(fs: FieldState) -> list[dict] | None:
    if isinstance(fs.value, list):
        return [r for r in fs.value if not NOT_MEMBER.search(str(r.get("name") or ""))]
    return None


def derive(st: IntakeState, schema: Schema) -> None:
    """Number of members and the ownership split, from the member rows."""
    members = st.fields["members"]
    rows = _member_rows(members)
    count, ownership, note = None, None, None
    if rows is not None:
        count = len(rows) or None
        ownership = "\n".join(f"{r.get('name')}: {r.get('ownership')}" for r in members.value if r.get("ownership")) or None
        pcts = [re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", str(r.get("ownership") or "")) for r in members.value]
        if pcts and all(pcts):
            total = sum(float(m.group(1)) for m in pcts)
            if abs(total - 100) > 0.01:
                note = f"percentages add up to {total:g}%, not 100%"
        elif any(pcts):
            note = "some shares are given as percentages and some are not"
    elif isinstance(members.value, str) and members.value.strip():      # typed instead of filled in row by row
        lines = [x for x in members.value.splitlines() if x.strip()]
        count = len(re.findall(r"\d\s*%", members.value)) or len(lines)
        ownership = members.value
    for fid, val in (("member_count", count), ("ownership", ownership)):
        fs = st.fields[fid]
        fs.value, fs.source = val, "rule" if val is not None else None
        fs.status = "filled" if val is not None else "missing"
    st.fields["ownership"].note = note
    stale = [x for x in st.attorney_items if x.startswith("Ownership percentages:")]
    for x in stale:
        st.attorney_items.remove(x)
    if note:
        st.attorney_items.append(f"Ownership percentages: {note}")


# ---------------- applicability and what is still open ----------------

def _cond(cond: dict | None, st: IntakeState) -> bool | None:
    if not cond:
        return True
    fs = st.fields.get(cond["field"])
    if fs is None or fs.value is None or fs.status in ("missing", "na"):
        return None
    v = fs.value
    if "in" in cond:
        vals = v if isinstance(v, list) else [v]
        return any(str(x).lower() == str(o).lower() for x in vals for o in cond["in"])
    if "gte" in cond:
        try:
            return int(v) >= int(cond["gte"])
        except (TypeError, ValueError):
            return None
    return None


def applies(f: FieldDef, st: IntakeState, schema: Schema) -> bool:
    sec = schema.section_by_id.get(f.section, {})
    if _cond(sec.get("applies_if"), st) is False:
        return False
    if f.applies_if:
        return _cond(f.applies_if, st) is True
    return True


def refresh(st: IntakeState, schema: Schema) -> None:
    derive(st, schema)
    for f in schema.askable:
        fs = st.fields[f.id]
        if not applies(f, st, schema):
            if fs.status != "na":
                fs.prev_status = fs.status
                fs.status = "na"
            continue
        if fs.status == "na":
            fs.status = fs.prev_status or ("filled" if fs.value not in EMPTY else "missing")
            fs.prev_status = None
        if fs.status == "filled":
            st.attorney_items[:] = [x for x in st.attorney_items if not x.startswith(f"{f.label}: ")]
        if f.tier in ("required", "conditional"):
            reason = None
            if fs.status == "undecided" and fs.note == "left_for_attorney":
                reason = "client chose to leave it for the attorney"
            elif fs.status in ("missing", "vague", "undecided") and fs.attempts >= schema.max_attempts:
                reason = f"still {'not answered' if fs.status == 'missing' else 'open'} after {fs.attempts} asks"
            if reason:
                fs.status = "attorney"
                current = value_text(f, fs)
                item = f"{f.label}: {reason}" + (f" (current answer: {_short(current)})" if current else "")
                if item not in st.attorney_items:
                    st.attorney_items.append(item)
        elif fs.status == "missing" and fs.attempts >= 1:
            fs.status = "skipped"


def is_done(f: FieldDef, fs: FieldState, max_attempts: int = 2) -> bool:
    if f.tier == "once" and fs.status == "vague":
        return fs.attempts >= max_attempts          # an incomplete answer is asked once more, then accepted as it is
    return fs.status in (DONE_ONCE if f.tier == "once" else DONE_ALWAYS)


def gaps(st: IntakeState, schema: Schema) -> list[FieldDef]:
    """Questions still to ask, in the order of the question list (the firm's form order)."""
    return [f for f in schema.askable if not is_done(f, st.fields[f.id], schema.max_attempts)]


def next_targets(st: IntakeState, schema: Schema) -> list[FieldDef]:
    """One question per turn."""
    return gaps(st, schema)[:1]


def progress(st: IntakeState, schema: Schema) -> dict:
    live = [f for f in schema.askable if st.fields[f.id].status != "na"]
    return {
        "total": len(live),
        "done": sum(is_done(f, st.fields[f.id], schema.max_attempts) for f in live),
        "attorney": sum(st.fields[f.id].status == "attorney" for f in live),
    }


# ---------------- the question shown to the client ----------------

def question_for(f: FieldDef, fs: FieldState) -> str:
    q = f.question
    if fs.status == "undecided":
        kept = "That's fine — I've kept what you said." if fs.evidence else "That's fine."
        return f"{kept} If you can settle it now: {q} Otherwise you can leave it for the attorney."
    if fs.status == "vague":
        if fs.note == "unmatched_option":
            return (f"Please choose one of the options: {' / '.join(f.options)}. "
                    f"I've kept what you wrote as a note. {q}")
        return f"I still need this: {fs.note}. {q}"
    if fs.status == "missing" and fs.attempts > 1:
        return f"I still need an answer here. {q}"
    return q


def suggestion_for(f: FieldDef, st: IntakeState, schema: Schema) -> str:
    """"Same as above": the earlier answer(s) this question may repeat."""
    parts = [value_text(schema.by_id[i], st.fields[i]) for i in f.prefill_from if st.fields[i].status == "filled"]
    return "\n".join(p for p in parts if p)


def pick_options(f: FieldDef, st: IntakeState) -> list[str]:
    """Names entered in earlier row questions, offered as buttons."""
    names: list[str] = []
    for i in f.pick_from:
        fs = st.fields[i]
        if fs.status == "filled" and isinstance(fs.value, list):
            names += [str(r["name"]) for r in fs.value if r.get("name") and str(r["name"]) not in names]
    return names


def current_view(st: IntakeState, schema: Schema) -> dict | None:
    """Everything a screen needs to draw the current question."""
    if st.done or not st.asked:
        return None
    f = schema.by_id[st.asked[0]]
    return {
        "id": f.id, "label": f.label, "kind": f.kind, "tier": f.tier, "question": f.question,
        "section": schema.section_by_id[f.section]["title"],
        "options": f.options, "detail_if": f.detail_if, "detail_label": f.detail_label,
        "columns": f.columns, "items": f.items, "placeholder": f.placeholder,
        "suggestion": suggestion_for(f, st, schema), "pick": pick_options(f, st),
        "can_leave_for_attorney": f.tier != "once",
    }


# ---------------- reading a typed reply ----------------

# Only a message that is itself a request to go back ("go back", "can we go back to the last question?"),
# not a sentence that happens to contain the words.
GO_BACK = re.compile(r"^\W*(ok |sorry |wait |actually |please |oops )*(can (we|i|you) |could (we|i|you) |i (want|need|would like|'d like) to |let'?s |let me )?"
                     r"(go back|undo|back to (the |my )?(last|previous|earlier|prior)|change (my|the) (last |previous )?answer|"
                     r"(the )?(last|previous) (question|one))\b.{0,40}$", re.I)
NO_CONTENT = re.compile(r"^\W*(ok|okay|sure|fine|alright|decide( it)? now|i('ll| will)? decide( it)?( now)?|"
                        r"let me (decide|answer)( it)?( now)?|i (want|would like|'d like) to (answer|decide)( it| now| it now)?|"
                        r"i can answer( it| that)?( now)?)\W*$", re.I)
LEAVE = re.compile(r"leave (it|this|that) (open|pending|to|for|with)|(attorney|lawyer|firm) (can |should |to )?(decide|choose|advise)|"
                   r"up to (the|you|your)", re.I)
SAME = re.compile(r"^\W*(the )?same( as (above|before|that|the (company|other) (address|name|one)))?\W*$", re.I)
REFERS_BACK = re.compile(r"\bsame as (above|before|earlier)\b|\balready (told|gave|said|answered|listed|covered|mentioned)\b|"
                         r"\b(like|as) i said\b", re.I)
# Reply to the closing questions that adds nothing ("No, thanks"); anything else is a request to the attorney.
NOTHING_TO_ADD = re.compile(r"^\W*(no|nope|none|nothing|n/?a|not really|that's (it|all)|all good)\b"
                            r"(?!.*\b(but|except|however|whether|how|what|should)\b).{0,40}$", re.I)


# The client did not understand the question.
CONFUSED = re.compile(r"what do you mean|what does (that|this|it) mean|(don'?t|do not) understand|"
                      r"\b(no idea|not sure|don'?t know) what\b.{0,60}\b(is|are|means?)\b|what('s| is| are) (a|an|the|that|this)\b", re.I)


SKIP = re.compile(r"^\W*(skip|pass|next)( (it|this|that)( one)?)?( please)?\W*$", re.I)
NONE = re.compile(r"^\W*(n/?a|none|nothing|no|nope|not applicable)\W*$", re.I)


def classify_reply_meta(text: str) -> str | None:
    """Navigation and empty replies are decided by rules before the model is asked."""
    t = text.strip()
    if GO_BACK.search(t):
        return "go_back"
    if SKIP.search(t):
        return "skip"
    if NONE.search(t) or SAME.search(t):
        return "answered"                           # "none" and "same as above" are answers
    if NO_CONTENT.search(t):
        return "no_content"
    return None


def classify_reply_rules(text: str, schema: Schema) -> str:
    t = text.strip()
    meta = classify_reply_meta(t)
    if meta:
        return meta
    if CONFUSED.search(t) and len(t) < 120:
        return "off_topic"
    if schema.advice_re and schema.advice_re.search(t) and "?" in t:
        return "legal_question"
    if (schema.undecided_re and schema.undecided_re.search(t)) or LEAVE.search(t):
        return "undecided"
    return "answered"


# ---------------- recording an answer ----------------

QUESTION = re.compile(r"(^|[,;:—–-]\s*|\b(and|but|so|or|also|then)\s+)(can|could|should|shall|do|does|did|is|are|was|will|would|"
                      r"may|must|what|which|how|when|where|who|why)\b[^?]*\?$", re.I)


def _client_questions(text: str) -> list[str]:
    """Sentences that contain a worded question ("..., should we ...?"), not trailing doubts ("CEO, I guess?")."""
    parts = re.split(r"(?<=[.?!])\s+", " ".join(text.split()))
    return [p for p in parts if p.endswith("?") and QUESTION.search(p) and not CONFUSED.search(p) and not LEAVE.search(p)]


def _flag(st: IntakeState, item: str) -> None:
    if item not in st.attorney_items:
        st.attorney_items.append(item)


def _flag_from_text(st: IntakeState, schema: Schema, f: FieldDef, text: str, what: str = "question") -> None:
    """Questions, and requests for advice, inside something the client wrote go to the attorney."""
    qs = _client_questions(text)
    for q in qs:
        _flag(st, f"Client question ({f.label}): {q}")
    if not qs and what == "note" and schema.advice_re and schema.advice_re.search(text):
        _flag(st, f"Client note ({f.label}): {text.strip()}")


def _keep_history(f: FieldDef, fs: FieldState) -> None:
    if fs.status == "filled":
        text = " — ".join(x for x in (value_text(f, fs), fs.detail or "") if x)
        fs.history.append({"value": fs.value, "value_text": text, "status": fs.status, "source": fs.source})


def _match_option(f: FieldDef, text: str) -> str | None:
    low = text.lower()
    exact = [o for o in f.options if o.lower() == low.strip()]
    if exact:
        return exact[0]
    lead = re.match(r"\W*(yes|yep|yeah|no|nope)\b(?!\s+(idea|clue|sure|one|problem)\b)", low)
    if lead:
        word = "yes" if lead.group(1).startswith("y") else "no"
        return next((o for o in f.options if o.lower() == word), None)
    hits = [o for o in f.options if o.lower() not in ("yes", "no")
            and re.search(r"\b" + re.escape(o.lower().split(" /")[0]) + r"\b", low)]
    if not hits:                                    # "the firm can arrange it" -> "Please have the firm arrange one"
        words = set(re.findall(r"[a-z]{4,}", low))
        scored = [(len(words & set(re.findall(r"[a-z]{4,}", o.lower()))), o) for o in f.options]
        best = max(s for s, _ in scored)
        hits = [o for s, o in scored if s == best and s >= 2]
    return hits[0] if len(hits) == 1 else None


def _set_choice(f: FieldDef, fs: FieldState, option: str, detail: str) -> None:
    fs.value, fs.detail = [option], detail or None
    if option.lower().startswith(UNDECIDED_OPTIONS):
        fs.status, fs.note = "undecided", "chose_undecided_option"
    elif option in f.detail_if and not detail:
        fs.status, fs.note = "vague", f"“{f.detail_label}” was left blank"
    else:
        fs.status, fs.note = "filled", None


EXTRACT = {"contact_email": re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"),
           "contact_phone": re.compile(r"\+?\(?\d[\d\s().-]{6,}\d")}


def record_reply(st: IntakeState, schema: Schema, field_id: str, text: str, kind: str) -> None:
    """Record a typed reply. kind comes from the model or, without it, from classify_reply_rules."""
    f, fs = schema.by_id[field_id], st.fields[field_id]
    text = text.strip()
    if kind == "legal_question":
        _flag(st, f"Client question ({f.label}): {text}")
        return
    src = f"chat:turn{st.turn}"
    if kind == "skip":
        fs.source, fs.evidence = src, None
        fs.status, fs.note = ("skipped", None) if f.tier == "once" else ("undecided", None)
        return
    if field_id == "open_items":
        if kind != "undecided" and not NOTHING_TO_ADD.search(text):
            _flag(st, f"Client asks for advice: {text}")
    else:
        _flag_from_text(st, schema, f, text)
    offered = suggestion_for(f, st, schema)
    if offered and SAME.search(text):
        text, kind = offered, "answered"
    elif offered and REFERS_BACK.search(text):          # "same as above, plus ..." / "I already told you that"
        text, kind = f"{offered}\n(Client: {text})", "answered"
    _keep_history(f, fs)
    earlier = fs.value if fs.status == "undecided" and isinstance(fs.value, str) else ""
    fs.evidence, fs.source = text, src
    if f.kind == "choice":                               # typed on a button question
        option = None if kind == "undecided" else _match_option(f, text)
        if option is None and kind == "undecided" and LEAVE.search(text):
            fs.status, fs.note = "undecided", "left_for_attorney"
        elif option is None:
            fs.value, fs.detail, fs.status, fs.note, fs.client_note = None, None, "vague", "unmatched_option", text
        else:
            rest = text if text.lower() != option.lower() else ""
            _set_choice(f, fs, option, rest if option in f.detail_if else "")
            fs.client_note = rest if rest and option not in f.detail_if else None
        return
    if kind == "undecided":
        fs.status = "undecided"
        fs.note = "left_for_attorney" if LEAVE.search(text) else None
        fs.value, fs.detail = (f"{earlier}\n{text}" if earlier else text), None   # keep what was said; the status marks it as open
        return
    found = EXTRACT[field_id].search(text) if field_id in EXTRACT else None
    fs.value, fs.detail, fs.status, fs.note = (found.group(0) if found else text), None, "filled", None
    if found:                                            # "email is x, phone is y" in one reply: keep the other one too
        for other, pattern in EXTRACT.items():
            m, ofs = pattern.search(text.replace(found.group(0), " ")), st.fields[other]
            if other != field_id and m and ofs.status == "missing":
                ofs.value, ofs.status, ofs.source, ofs.evidence = m.group(0), "filled", src, text


def record_answer(st: IntakeState, schema: Schema, field_id: str, answer: dict) -> str:
    """Record an answer given with the on-screen controls (no model). Returns the text shown in the chat.

    answer: {"undecided": true} | {"attorney": true} | {"option", "detail"?} | {"rows": [...]} | {"checked": [...]}
            plus an optional "note".
    """
    f, fs = schema.by_id[field_id], st.fields[field_id]
    note = str(answer.get("note") or "").strip()
    src = f"button:turn{st.turn}"
    _keep_history(f, fs)
    typed = fs.client_note if fs.note == "unmatched_option" else None      # what the client typed before choosing
    fs.evidence, fs.source = None, src
    fs.client_note = " | ".join(x for x in (typed, note) if x) or None
    if answer.get("attorney") or answer.get("undecided"):
        leave = bool(answer.get("attorney")) and f.tier != "once"
        fs.status, fs.note = "undecided", "left_for_attorney" if leave else None
        shown = "[Leave it for the attorney]" if leave else "[Not sure yet]"
    elif f.kind == "choice":
        option, detail = str(answer.get("option") or ""), str(answer.get("detail") or "").strip()
        if option not in f.options:
            raise ValueError(f"{option!r} is not one of the options for {f.id}")
        _set_choice(f, fs, option, detail if option in f.detail_if else "")
        shown = option + (f" — {detail}" if fs.detail else "")
        if fs.detail:
            _flag_from_text(st, schema, f, fs.detail)
    elif f.kind == "rows":
        keys = [c["key"] for c in f.columns]
        rows = [{k: str(r.get(k) or "").strip() for k in keys} for r in answer.get("rows") or []]
        rows = [r for r in rows if any(r.values())]
        fs.value, fs.detail = rows, None
        first = f.columns[0]["key"]
        missing = [f"{c['label'].lower()} for {r[first] or f'row {i}'}" for i, r in enumerate(rows, 1)
                   for c in f.columns if c.get("required") and not r[c["key"]]]
        if not rows and f.tier == "once":
            fs.value, fs.status, fs.note = "None", "filled", None
        elif not rows:
            fs.value, fs.status, fs.note = None, "missing", None
        elif missing:
            fs.status, fs.note = "vague", "; ".join(missing)
        else:
            fs.status, fs.note = "filled", None
        shown = value_text(f, fs) or "(nothing entered)"
    elif f.kind == "checklist":
        checked = [{"item": str(x.get("item")), "note": str(x.get("note") or "").strip()}
                   for x in answer.get("checked") or [] if x.get("item") in f.items]
        fs.value, fs.detail, fs.status, fs.note = checked or "None of these", None, "filled", None
        shown = value_text(f, fs)
    else:
        raise ValueError(f"{f.id} takes a typed answer")
    if note:
        _flag_from_text(st, schema, f, note, what="note")
        shown += f"\nNote: {note}"
    return shown
