"""Conversation flow: ask the questions in order -> record each answer (rules; the model only labels typed replies) -> done."""
from __future__ import annotations

from . import llm
from .rules import (REFERS_BACK, classify_reply_meta, classify_reply_rules, next_targets, question_for, record_answer,
                    record_reply, refresh, suggestion_for, value_text)
from .schema import Schema
from .state import FieldState, IntakeState, Message

INTRO = ("Hello — I'm the intake assistant. I'll ask about your company one question at a time. "
         "If something is still undecided, just say so. To change your previous answer, say \"go back\". "
         "(I can't give legal advice, but I'll pass any questions to the attorney.)")
LEGAL_NOTICE = "I can't give legal or tax advice, but I've noted your question for the attorney."
OFF_TOPIC_NOTICE = "Sorry — I didn't get an answer from that."
NO_CONTENT_NOTICE = "Sure — go ahead."


def _plain_reask(st: IntakeState, schema: Schema, fid: str) -> str:
    """No answer came through: ask again. Free once per question."""
    f = schema.by_id[fid]
    st.fields[fid].reasked = True
    st.asked = [fid]
    tail = (' If you are not sure what this means or would rather move on, say "not sure" or "skip".' if f.tier == "once"
            else ' If you are not sure what this means, say "leave it for the attorney".')
    return f.question + tail


def _ask_next(st: IntakeState, schema: Schema) -> str:
    targets = next_targets(st, schema)
    if not targets:
        st.done, st.asked = True, []
        tail = ""
        if st.attorney_items:
            tail = ("\n\nThe attorney will follow up on:\n" + "\n".join(f"- {x}" for x in st.attorney_items) + "\n\n")
        return "That's everything I need for now — thank you!" + (tail or " ") + "You can download the report."
    t = targets[0]
    st.asked = [t.id]
    st.fields[t.id].attempts += 1
    head = ""
    if t.section != st.last_section:
        head = f"**{schema.section_by_id[t.section]['title']}**\n\n"
        st.last_section = t.section
    return head + question_for(t, st.fields[t.id])


def start(schema: Schema) -> IntakeState:
    st = IntakeState(fields={f.id: FieldState(id=f.id) for f in schema.fields})
    refresh(st, schema)
    st.messages.append(Message(role="assistant", content=INTRO + "\n\n" + _ask_next(st, schema)))
    return st


def _go_back(st: IntakeState, schema: Schema, current_id: str | None) -> str:
    """Go back: restore the previous question to its state before the last reply and ask it again."""
    u = st.undo
    if not u:
        return "There's no earlier question to go back to."
    fid = u["field_id"]
    f, undone = schema.by_id[fid], st.fields[fid]
    st.fields[fid] = FieldState.model_validate(u["field_state"])
    if undone.status == "filled":                     # so the report can show what was changed
        text = " — ".join(x for x in (value_text(f, undone), undone.detail or "") if x)
        st.fields[fid].history.append({"value": undone.value, "value_text": text, "status": "filled", "source": undone.source})
    st.fields[fid].attempts = 1
    st.attorney_items = list(u["attorney_items"])
    if current_id and current_id != fid and st.fields[current_id].attempts > 0:
        st.fields[current_id].attempts -= 1           # the current question was never really asked
    st.undo = None
    st.done = False
    refresh(st, schema)
    st.asked = [fid]
    st.last_section = f.section
    return f"Of course — back to **{f.label}**.\n\n" + f.question


def _snapshot(st: IntakeState, asked_id: str) -> None:
    st.undo = {"field_id": asked_id, "field_state": st.fields[asked_id].model_dump(),
               "attorney_items": list(st.attorney_items)}


def _after(st: IntakeState, schema: Schema, asked_id: str) -> list[str]:
    """What the assistant says about the answer just recorded, before the next question."""
    f, fs = schema.by_id[asked_id], st.fields[asked_id]
    if fs.status == "attorney":
        return [f"Understood — I'll leave **{f.label}** for the attorney."]
    if fs.status == "undecided" and f.tier == "once":
        return [f"No problem — I'll note **{f.label}** as still open."]
    if fs.status == "skipped":
        return ["No problem — skipped."]
    return []


def _noted(st: IntakeState, before: list[str]) -> list[str]:
    """Tell the client when something they wrote was passed to the attorney."""
    new = [x for x in st.attorney_items if x not in before and x.startswith(("Client question", "Client note", "Client asks"))]
    return ["I've noted your question for the attorney."] if new else []


def handle(st: IntakeState, schema: Schema, user_text: str = "", use_llm: bool = True,
           answer: dict | None = None) -> list[str]:
    """One client turn. `answer` is set when the client used the on-screen controls; otherwise `user_text` was typed."""
    warnings: list[str] = []
    st.turn += 1
    asked_id = st.asked[0] if st.asked else None

    # A) buttons, rows and checklists: recorded as given, no model
    if answer is not None:
        if not asked_id:
            raise ValueError("No question is open")
        before = st.fields[asked_id].model_dump()
        items = list(st.attorney_items)
        shown = record_answer(st, schema, asked_id, answer)
        st.undo = {"field_id": asked_id, "field_state": before, "attorney_items": items}
        st.messages.append(Message(role="user", content=shown))
        refresh(st, schema)
        parts = _after(st, schema, asked_id) + _noted(st, items)
        st.messages.append(Message(role="assistant", content="\n\n".join(parts + [_ask_next(st, schema)])))
        return warnings

    # B) typed reply: rules decide navigation; the model (or the rules, without it) labels the rest
    st.messages.append(Message(role="user", content=user_text))
    kind = classify_reply_meta(user_text)
    if kind is None:
        kind = classify_reply_rules(user_text, schema)
        if use_llm and asked_id:
            f = schema.by_id[asked_id]
            try:
                kind = llm.classify_reply(f.question, user_text, f.label)
                if kind == "go_back":                 # going back is decided by the rules above only
                    kind = "off_topic"
            except llm.LLMError as e:
                warnings.append(f"Model unavailable this turn: {e} Your reply was labelled by rules.")

    if kind == "go_back":
        st.messages.append(Message(role="assistant", content=_go_back(st, schema, asked_id)))
        return warnings
    if not asked_id:
        st.messages.append(Message(role="assistant", content="The intake is complete. Say \"go back\" to change your last answer."))
        return warnings
    f = schema.by_id[asked_id]
    if kind == "answered" and REFERS_BACK.search(user_text) and len(user_text) < 80 and not suggestion_for(f, st, schema):
        kind = "off_topic"                            # "I already told you" with nothing to copy is not an answer
    if kind in ("no_content", "off_topic"):           # nothing to record: the first re-ask is free, then it counts
        if REFERS_BACK.search(user_text) and suggestion_for(f, st, schema):
            kind = "answered"                         # "I already told you" where an earlier answer is on offer
        elif not st.fields[asked_id].reasked:
            notice = NO_CONTENT_NOTICE if kind == "no_content" else OFF_TOPIC_NOTICE
            st.messages.append(Message(role="assistant", content=f"{notice} {_plain_reask(st, schema, asked_id)}"))
            return warnings
        else:
            kind = "skip"
    if kind == "legal_question" and asked_id == "open_items":
        kind = "answered"                             # this question exists to collect questions for the attorney

    _snapshot(st, asked_id)
    items = list(st.attorney_items)
    record_reply(st, schema, asked_id, user_text, kind)
    parts = []
    if kind == "legal_question":
        st.fields[asked_id].attempts -= 1             # asking for advice does not use up an ask
        parts.append(LEGAL_NOTICE)
    refresh(st, schema)
    if kind != "legal_question":
        parts += _after(st, schema, asked_id) + _noted(st, items)
    parts.append(_ask_next(st, schema))
    st.messages.append(Message(role="assistant", content="\n\n".join(parts)))
    return warnings
