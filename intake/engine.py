"""Conversation flow: read the form (rules) -> loop (ask -> model classifies the reply -> rules record it) -> done."""
from __future__ import annotations

from . import llm
from .rules import (_short, build_state, classify_reply_meta, classify_reply_rules, gaps, next_targets,
                    question_for, record_reply, refresh)
from .schema import Schema
from .state import IntakeState, Message

LEGAL_NOTICE = "I can't give legal or tax advice, but I've noted your question for the attorney."
OFF_TOPIC_NOTICE = "No problem — let me put it more simply."
NO_CONTENT_NOTICE = "Sure — go ahead."


def _plain_reask(st: IntakeState, schema: Schema, fid: str) -> str:
    """The client did not understand: ask again in plain words without the quote. Free once per field."""
    f = schema.by_id[fid]
    st.fields[fid].reasked = True
    st.asked = [fid]
    tail = (" If you'd rather not answer now, just say so." if f.tier == "once"
            else " If it's still open, just say so and I'll leave it for the attorney.")
    return f.question + tail


def _ask_next(st: IntakeState, schema: Schema, same_as: str | None = None) -> str:
    targets = next_targets(st, schema)
    if not targets:
        st.done, st.asked = True, []
        n = len(st.attorney_items)
        tail = f" The attorney will follow up on {n} item(s) flagged for review." if n else ""
        return "That's everything I need for now — thank you!" + tail + " You can review the answers and download the report."
    t = targets[0]
    st.asked = [t.id]
    if t.id != same_as:                 # re-asking after a legal question does not count as an attempt
        st.fields[t.id].attempts += 1
    return question_for(t, st.fields[t.id], st)


def start(parsed: dict, form_name: str, schema: Schema, use_llm: bool) -> tuple[IntakeState, list[str]]:
    warnings: list[str] = []
    st = build_state(parsed, schema, form_name)
    refresh(st, schema)
    name = st.fields["company_name"].value or "your company"
    n_open = len(gaps(st, schema))
    if n_open == 0:
        st.done = True
        n = len(st.attorney_items)
        tail = f" I've noted {n} question(s) from your form for the attorney." if n else ""
        st.messages.append(Message(role="assistant", content=(
            f"Thanks for submitting the intake form for **{name}**. I've reviewed it and there's nothing I need "
            f"to follow up on.{tail} You can review the answers and download the report.")))
        return st, warnings
    noun = "item" if n_open == 1 else "items"
    intro = (f"Thanks for submitting the intake form for **{name}**. I've reviewed it and have "
             f"{n_open} follow-up {noun}. I'll ask one at a time. If anything is still undecided, "
             "just say so and I'll flag it for the attorney. To change your previous answer, say \"go back\". "
             "(I can't give legal advice.)\n\n")
    st.messages.append(Message(role="assistant", content=intro + _ask_next(st, schema)))
    return st, warnings


def _go_back(st: IntakeState, schema: Schema, current_id: str | None) -> str:
    """Go back: restore the previous field to its state before the last reply (including an attorney handoff) and ask again."""
    from .state import FieldState
    u = st.undo
    if not u:
        return "There's no earlier question to go back to."
    fid = u["field_id"]
    st.fields[fid] = FieldState.model_validate(u["field_state"])
    st.attorney_items = list(u["attorney_items"])
    if current_id and current_id != fid and st.fields[current_id].attempts > 0:
        st.fields[current_id].attempts -= 1           # the current question was never really asked
    st.undo = None
    st.done = False
    refresh(st, schema)
    st.asked = [fid]
    f = schema.by_id[fid]
    return f"Of course — back to **{f.label}**.\n\n" + question_for(f, st.fields[fid], st)


def handle(st: IntakeState, schema: Schema, user_text: str, use_llm: bool) -> list[str]:
    warnings: list[str] = []
    st.messages.append(Message(role="user", content=user_text))
    st.turn += 1
    asked_id = st.asked[0] if st.asked else None
    question = st.messages[-2].content if len(st.messages) >= 2 else ""

    # 1) navigation and empty replies: rules decide first, without the model
    kind, target = classify_reply_meta(user_text), asked_id
    if kind is None:
        kind = classify_reply_rules(user_text, schema)
        if use_llm and asked_id:
            candidates = {asked_id: schema.by_id[asked_id].label}
            candidates.update({f.id: f.label for f in gaps(st, schema) if f.id != asked_id})
            try:
                kind, target = llm.classify_reply(question, user_text, asked_id, candidates)
                if target == "none" or target not in candidates:
                    target = asked_id if kind in ("answered", "undecided") else None
            except llm.LLMError as e:
                warnings.append(f"Model unavailable this turn: {e} Your reply was classified by rules.")

    if kind == "go_back":
        st.messages.append(Message(role="assistant", content=_go_back(st, schema, asked_id)))
        return warnings
    if kind == "no_content" and asked_id:
        f = schema.by_id[asked_id]
        tail = " If you'd rather leave it for the attorney, just say so." if f.tier != "once" else ""
        st.messages.append(Message(role="assistant", content=f"{NO_CONTENT_NOTICE} {f.question}{tail}"))
        return warnings

    # 2) snapshot before recording, so "go back" can undo
    if asked_id:
        st.undo = {"field_id": asked_id, "field_state": st.fields[asked_id].model_dump(),
                   "attorney_items": list(st.attorney_items)}
    extra_legal = kind != "legal_question" and bool(schema.advice_re and schema.advice_re.search(user_text)) and "?" in user_text
    if kind in ("answered", "undecided") and target:
        record_reply(st, schema, target, user_text, kind)
    elif kind == "covered" and asked_id:
        record_reply(st, schema, asked_id, user_text, kind)
    elif kind == "legal_question" and asked_id:
        record_reply(st, schema, asked_id, user_text, kind)
    if extra_legal:
        item = f"Client question: {user_text.strip()}"
        if item not in st.attorney_items:
            st.attorney_items.append(item)
    refresh(st, schema)

    parts = []
    label = schema.by_id[target].label if target else ""
    echo = _short(user_text, 140).strip()
    if kind == "legal_question" or extra_legal:
        parts.append(LEGAL_NOTICE)
    if kind == "covered" and asked_id:
        parts.append(f"Thanks — I'll note that **{schema.by_id[asked_id].label}** is covered in your form; "
                     "the attorney will read it there.")
    if kind == "off_topic":
        parts.append(OFF_TOPIC_NOTICE)
    elif kind == "answered" and target:
        if target == asked_id:
            parts.append(f"Got it — noted under **{label}**: “{echo}”")
        else:
            parts.append(f"Got it — I've noted that under **{label}**: “{echo}” Back to the earlier question:")
    elif kind == "undecided" and target:
        if schema.by_id[target].tier == "once":
            parts.append(f"No problem — I'll note **{label}** as still open.")
        else:
            parts.append(f"Understood — I'll leave **{label}** for the attorney.")
    if kind == "answered" and target and "?" in user_text:
        parts.append("I've also noted your question for the attorney.")
    # off topic or not understood: the first re-ask in plain words is free, later ones count
    if kind == "off_topic" and asked_id and not st.fields[asked_id].reasked:
        parts.append(_plain_reask(st, schema, asked_id))
        st.messages.append(Message(role="assistant", content="\n\n".join(parts)))
        return warnings
    # answered another field or asked a legal question: ask the original question again without counting it
    keep = asked_id if (kind == "legal_question" or (kind == "answered" and target != asked_id)) else None
    parts.append(_ask_next(st, schema, same_as=keep))
    st.messages.append(Message(role="assistant", content="\n\n".join(parts)))
    return warnings
