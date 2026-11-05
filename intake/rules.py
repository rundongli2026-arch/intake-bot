"""规则引擎：全部是确定性代码，不调用 LLM。

判定只有一套通用规则，所有字段共用：
  空白 -> missing
  勾了 To be discussed / Unknown -> undecided
  勾了多个选项、或没勾只写字 -> vague
  文字里有"未定/求建议"短语（config 中 undecided_phrases / advice_phrases）-> undecided
  其他 -> filled
"""
from __future__ import annotations

import re

from .parser import QUESTIONS, UNDECIDED_OPTIONS, parse_member_rows
from .schema import TIER_ORDER, FieldDef, Schema
from .state import FieldState, IntakeState

DONE_ALWAYS = {"filled", "na", "attorney", "skipped"}
DONE_ONCE = DONE_ALWAYS | {"vague", "undecided"}
SHORT_LABEL = {q[0]: q[2].rstrip(":") for q in QUESTIONS}
PARENT_Q = {q[0]: q[4][0] for q in QUESTIONS if q[4]}        # "If yes, …" 类题 -> 它所跟的主问题
NAME_LIKE = re.compile(r"\bL\.?L\.?C\.?\b|limited liability company", re.I)


# ---------------- 初始字段表 ----------------

def _first_answered(parsed: dict, sources: list[str], prefer_name: bool = False):
    if prefer_name:
        for qid in sources:
            q = parsed.get(qid)
            if q and q["answer"] and NAME_LIKE.search(q["answer"].splitlines()[0]):
                return qid, q
    for qid in sources:
        q = parsed.get(qid)
        if q and (q["answer"] or q["checked"]):
            return qid, q
    return (sources[0], parsed.get(sources[0])) if sources else (None, None)


def _ownership_from_rows(answer: str) -> str:
    out = []
    for r in parse_member_rows(answer):
        if "_unparsed" in r:
            continue
        if "%" in r["ownership"] or re.search(r"\bunits?\b", r["ownership"], re.I):
            out.append(f"{r['name']}: {r['ownership']}")
    return "\n".join(out)


def _member_count(answer: str) -> int | None:
    n = 0
    for r in parse_member_rows(answer):
        if "_unparsed" in r or re.search(r"pool|reserved|unallocated|proposed", r["name"], re.I):
            continue
        if "%" in r["ownership"] or re.search(r"\d", r["ownership"]):
            n += 1
    return n or None


def _client_questions(text: str) -> list[str]:
    """从问卷原文里取出客户自己提的问句。"""
    parts = re.split(r"(?<=[.?!])\s+", " ".join(text.split()))
    return [p for p in parts if p.endswith("?") and len(p) > 6]


def apply_open_wording(st: IntakeState, schema: Schema, f: FieldDef, fs: FieldState, form_label: str) -> None:
    """通用规则：已填的文字里出现"未定/求建议"短语 -> undecided；客户的问句记进交律师清单。"""
    if fs.status != "filled" or f.tier in ("off", "record"):
        return
    text = str(fs.evidence or fs.value or "")
    m = (schema.undecided_re and schema.undecided_re.search(text)) or (schema.advice_re and schema.advice_re.search(text))
    if not m:
        return
    fs.status, fs.note = "undecided", f"open wording: “{m.group(0)}”"
    for q in _client_questions(text):
        item = f"Client question in the form ({form_label}): {q}"
        if item not in st.attorney_items:
            st.attorney_items.append(item)


def build_state(parsed: dict, schema: Schema, form_name: str = "") -> IntakeState:
    st = IntakeState(form_name=form_name, form_answers=parsed)
    for f in schema.fields:
        fs = FieldState(id=f.id)
        if f.source:
            qid, q = _first_answered(parsed, f.source, prefer_name=(f.id == "company_name"))
            if q is not None:
                fs.source = f"form:{qid}"
                if f.id == "ownership":
                    val = _ownership_from_rows(q["answer"])
                    if val:
                        fs.value, fs.status, fs.evidence = val, "filled", q["answer"]
                elif f.type == "choice":
                    if q["checked"]:
                        fs.value = q["checked"]
                        fs.evidence = " / ".join(q["checked"]) + (f" — {q['answer']}" if q["answer"] else "")
                        if len(q["checked"]) > 1:
                            fs.status, fs.note = "vague", "multiple_options"
                        elif q["checked"][0].lower().startswith(UNDECIDED_OPTIONS):
                            fs.status, fs.note = "undecided", "ticked_undecided"
                        else:
                            fs.status = "filled"
                    elif q["answer"]:
                        fs.value, fs.evidence, fs.status, fs.note = q["answer"], q["answer"], "vague", "none_selected"
                elif q["answer"]:
                    fs.value, fs.evidence, fs.status = q["answer"], q["answer"], "filled"
                apply_open_wording(st, schema, f, fs, form_label(st, fs) or f.label)
        st.fields[f.id] = fs
    _derive_heuristics(st, parsed)
    return st


def add_missing_fields(st: IntakeState, schema: Schema) -> None:
    """A session saved before a field was added to the schema gets that field from its stored form answers."""
    if all(f.id in st.fields for f in schema.fields):
        return
    fresh = build_state(st.form_answers, schema, st.form_name)
    for fid, fs in fresh.fields.items():
        st.fields.setdefault(fid, fs)


def _derive_heuristics(st: IntakeState, parsed: dict) -> None:
    def setd(fid, val):
        if fid in st.fields and val is not None:
            fs = st.fields[fid]
            fs.value, fs.status, fs.source, fs.note = val, "filled", "rule-heuristic", "inferred by rules"
    setd("member_count", _member_count(parsed.get("D01", {}).get("answer", "")))
    a09 = parsed.get("A09", {}).get("answer", "") + " " + parsed.get("A01", {}).get("answer", "")
    if re.search(r"not (yet )?formed|to be formed|target", a09, re.I):
        setd("already_formed", False)
    elif re.search(r"\bfiled\b|\bformed (in|on)\b|\bregistered\b|\b(19|20)\d\d\b", a09, re.I):
        setd("already_formed", True)
    else:
        setd("already_formed", False)


# ---------------- 适用性与缺口 ----------------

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
    if "eq" in cond:
        return v == cond["eq"]
    if "gte" in cond:
        try:
            return int(v) >= int(cond["gte"])
        except (TypeError, ValueError):
            return None
    return None


def applies(f: FieldDef, st: IntakeState, schema: Schema) -> bool:
    if f.tier == "off":
        return False
    sec = schema.section_by_id.get(f.section, {})
    if _cond(sec.get("applies_if"), st) is False:
        return False
    if f.applies_if:
        return _cond(f.applies_if, st) is True
    return True


def _short(v, n=160) -> str:
    s = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    s = " | ".join(" ".join(line.split()) for line in s.splitlines() if line.strip())
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0] + " …"


def refresh(st: IntakeState, schema: Schema) -> None:
    for f in schema.askable:
        fs = st.fields[f.id]
        if not applies(f, st, schema):
            if fs.status != "na":
                fs.prev_status = fs.status
                fs.status = "na"
            continue
        if fs.status == "na":
            fs.status = fs.prev_status or ("filled" if fs.value not in (None, "", []) else "missing")
            fs.prev_status = None
        if f.tier in ("required", "conditional"):
            reason = None
            if fs.status == "undecided" and (fs.source or "").startswith("chat"):
                reason = "client chose to leave it for the attorney"
            elif fs.status in ("missing", "vague", "undecided") and fs.attempts >= schema.max_attempts:
                reason = f"still {'not answered' if fs.status == 'missing' else 'open'} after {fs.attempts} follow-ups"
            if reason:
                fs.status = "attorney"
                item = f"{f.label}: {reason}" + (f" (current answer: {_short(fs.value)})" if fs.value else "")
                if item not in st.attorney_items:
                    st.attorney_items.append(item)
        elif fs.status == "missing" and fs.attempts >= 1:
            fs.status = "skipped"


def is_done(f: FieldDef, fs: FieldState) -> bool:
    return fs.status in (DONE_ONCE if f.tier == "once" else DONE_ALWAYS)


def gaps(st: IntakeState, schema: Schema) -> list[FieldDef]:
    order = {f.id: i for i, f in enumerate(schema.fields)}
    out = [f for f in schema.askable if not is_done(f, st.fields[f.id])]
    return sorted(out, key=lambda f: (TIER_ORDER[f.tier], f.section, order[f.id]))


def next_targets(st: IntakeState, schema: Schema) -> list[FieldDef]:
    """每轮只问一个字段。"""
    return gaps(st, schema)[:1]


def progress(st: IntakeState, schema: Schema) -> dict:
    req = [f for f in schema.askable if f.tier in ("required", "conditional") and st.fields[f.id].status != "na"]
    return {
        "required_total": len(req),
        "required_done": sum(st.fields[f.id].status in ("filled", "attorney") for f in req),
        "open_gaps": len(gaps(st, schema)),
        "attorney": sum(st.fields[f.id].status == "attorney" for f in schema.askable),
    }


# ---------------- 追问模板（通用） ----------------

def form_label(st: IntakeState, fs: FieldState) -> str | None:
    """字段对应的问卷原题（全文）。"""
    srcs = [fs.source] + [h.get("source") for h in reversed(fs.history)]
    for s in srcs:
        if s and str(s).startswith("form:"):
            qid = s[5:]
            q = st.form_answers.get(qid, {})
            label = q.get("full_label") or SHORT_LABEL.get(qid)
            pid = PARENT_Q.get(qid)
            if pid:                                   # 带上主问题，否则 "If yes, please describe" 看不出指什么
                pq = st.form_answers.get(pid, {})
                plabel = pq.get("full_label") or SHORT_LABEL.get(pid)
                label = f"{plabel} — {label}"
            return label
    return None


def _quote_around_trigger(text: str, fs: FieldState, n: int = 360) -> str:
    """引文以触发短语所在的句子为中心，保证客户能看到"没定"的那一句。"""
    flat = " ".join(str(text).split())
    m = re.search(r"open wording: “(.+)”", fs.note or "")
    if not m or len(flat) <= n:
        return _short(text, n)
    pos = flat.lower().find(m.group(1).lower())
    if pos < 0:
        return _short(text, n)
    start = max(flat.rfind(". ", 0, pos), flat.rfind("? ", 0, pos), flat.rfind("; ", 0, pos))
    start = 0 if start < 0 else start + 2
    piece = flat[start:start + n]
    if start + n < len(flat):
        piece = piece.rsplit(" ", 1)[0] + " …"
    return ("… " if start > 0 else "") + piece


def question_for(f: FieldDef, fs: FieldState, st: IntakeState) -> str:
    q = f.question
    label = form_label(st, fs)
    quoted = _quote_around_trigger(fs.evidence or fs.value or "", fs).strip('"“” ')
    end = "" if quoted.endswith(("?", "!", "…", ".")) else "."
    from_form = bool(label) and (fs.source or "").startswith("form")
    leave = "If you'd rather leave it for the attorney, just say so."
    if fs.status == "undecided":
        if from_form and fs.note == "ticked_undecided":
            return f'In the question "**{label}**", you ticked "To be discussed". {q} {leave}'
        if from_form:
            return f'In the question "**{label}**", you wrote: “{quoted}{end}” This part still seems open. {q} {leave}'
        return f"{q} {leave}"
    if fs.status == "vague":
        what = "more than one option is ticked" if fs.note == "multiple_options" else "no option is ticked"
        if from_form:
            return f'In the question "**{label}**", {what}: “{quoted}{end}” {q}'
        return f"I couldn't match that to one of the options. {q}"
    if fs.status == "missing" and from_form:
        return f'The question "**{label}**" was left blank. {q}'
    if f.covered_hint:
        return f"{q} If you already covered this in your form, just say so."
    return q


# ---------------- 客户回复 ----------------

GO_BACK = re.compile(r"\b(last|previous|earlier|prior) (question|one)\b|\bgo back\b|\bback to\b|"
                     r"change (my|the) (last |previous )?answer|undo", re.I)
NO_CONTENT = re.compile(r"^\W*(yes|yeah|yep|ok|okay|sure|fine|alright|decide( it)? now|i('ll| will)? decide( it)?( now)?|"
                        r"let me (decide|answer)( it)?( now)?|i (want|would like|'d like) to (answer|decide)( it| now| it now)?|"
                        r"i can answer( it| that)?( now)?)\W*$", re.I)


COVERED = re.compile(
    r"\balready\b.{0,30}\b(covered|answered|mentioned|wrote|written|included|said|in)\b|"
    r"\b(in|on) (my|the) (form|questionnaire)\b|"
    r"\b(answered|covered|mentioned|wrote|written)\b.{0,15}\b(above|earlier|elsewhere|before|under)\b|"
    r"\bsee (my |the )?(form|questionnaire|above)\b", re.I)


# Reply to the closing question that adds nothing ("No, thanks"); anything else is a request to the attorney.
NOTHING_TO_ADD = re.compile(r"^\W*(no|nope|none|nothing|n/?a|not really|that's (it|all)|all good)\b"
                            r"(?!.*\b(but|except|however|whether|how|what|should)\b).{0,40}$", re.I)


def classify_reply_meta(text: str) -> str | None:
    """导航/无内容/"表里写过"：规则优先判定，不交给模型。"""
    if GO_BACK.search(text):
        return "go_back"
    if COVERED.search(text) and len(text) < 120:
        return "covered"
    if NO_CONTENT.search(text.strip()):
        return "no_content"
    return None


def classify_reply_rules(text: str, schema: Schema) -> str:
    t = text.strip()
    meta = classify_reply_meta(t)
    if meta:
        return meta
    if schema.advice_re and schema.advice_re.search(t) and "?" in t:
        return "legal_question"
    if (schema.undecided_re and schema.undecided_re.search(t)) or re.search(
            r"leave it (open|pending|to|for)|attorney (decide|choose)|up to (the|you|your)", t, re.I):
        return "undecided"
    return "answered"


def record_reply(st: IntakeState, schema: Schema, field_id: str, text: str, kind: str) -> None:
    if kind == "legal_question":
        item = f"Client question: {text.strip()}"
        if item not in st.attorney_items:
            st.attorney_items.append(item)
        return
    fs = st.fields[field_id]
    f = schema.by_id[field_id]
    src = f"chat:turn{st.turn}"
    if field_id == "open_items" and kind in ("answered", "undecided") and not NOTHING_TO_ADD.search(text.strip()):
        item = f"Client question: {text.strip()}"
        if item not in st.attorney_items:
            st.attorney_items.append(item)
    for q in _client_questions(text):                       # 回答里顺带的问句（"Is that right?"）记给律师
        item = f"Client question ({f.label}): {q}"
        if item not in st.attorney_items:
            st.attorney_items.append(item)
    if kind == "answered":
        fs.history.append({"value": fs.value, "status": fs.status, "source": fs.source})
        value: object = text.strip()
        if f.type != "choice" and (fs.source or "").startswith("form:") and fs.value not in (None, "", []):
            value = f"{_short(fs.value, 10_000)}\n[Update in chat] {text.strip()}"   # 补充，不覆盖问卷原文
        if f.type == "choice":
            low = text.lower()
            hits = [o for o in f.options if re.search(r"\b" + re.escape(o.lower().split(" /")[0]) + r"\b", low)]
            if len(hits) != 1:
                fs.status, fs.note, fs.source, fs.value, fs.evidence = "vague", "unmatched_option", src, text.strip(), text.strip()
                return
            value = [hits[0]]
        fs.value, fs.evidence, fs.status, fs.source, fs.note = value, text.strip(), "filled", src, None
        fs.history[-1]["form_value_kept"] = isinstance(value, str) and "[Update in chat]" in value
    elif kind == "undecided":
        fs.history.append({"value": fs.value, "status": fs.status, "source": fs.source})
        fs.status, fs.source, fs.note, fs.evidence = "undecided", src, None, text.strip()
    elif kind == "covered":
        fs.history.append({"value": fs.value, "status": fs.status, "source": fs.source})
        fs.value = "Client says this is already covered elsewhere in the questionnaire."
        fs.status, fs.source, fs.note, fs.evidence = "filled", src, "covered_elsewhere", text.strip()
