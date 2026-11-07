import io

from docx import Document

from intake import engine
from intake.export import export_dict
from intake.parser import parse_docx
from intake.report import build_report, render_docx, render_markdown
from intake.rules import gaps


def test_report_offline(schema, samples):
    p = next(p for p in samples if "Exemplar_3" in p.name)
    st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
    engine.handle(st, schema, "Massachusetts", use_llm=False)  # answers the first question
    engine.handle(st, schema, "Should we use Delaware for tax reasons?", use_llm=False)
    engine.handle(st, schema, "not decided yet", use_llm=False)
    r = build_report(export_dict(st, schema))
    md = render_markdown(r)
    assert "Halcyon" in md and "## 2. Items for attorney review" in md
    assert "Delaware for tax reasons" in md or "tax reasons" in md
    assert all("Massachusetts" in c["new"] for c in r["changes"] if c["label"] == "State of formation")
    data = render_docx(r)
    assert data[:2] == b"PK" and len(data) > 10000
    assert "sk-" not in md


def _flat(s):
    return " ".join(str(s).split())


def _form_pieces(parsed):
    """Every line of written text and every ticked option on the form."""
    for qid, q in parsed.items():
        for line in (q.get("answer") or "").splitlines():
            if line.strip():
                yield qid, line
        for option in q.get("checked") or []:
            yield qid, option


def _assert_nothing_lost(parsed, st, schema, name):
    r = build_report(export_dict(st, schema))
    md = render_markdown(r).replace("\\|", "|")
    facts = _flat(md.split("## 3. Facts collected")[1].split("## 4. Changes made")[0])
    doc = Document(io.BytesIO(render_docx(r)))
    cells = _flat(" ".join(c.text for t in doc.tables for row in t.rows for c in row.cells))
    for qid, piece in _form_pieces(parsed):
        assert _flat(piece) in facts, f"{name} {qid} missing from Markdown facts: {piece}"
        assert _flat(piece) in cells, f"{name} {qid} missing from Word tables: {piece}"


def test_no_form_content_lost_right_after_import(schema, samples):
    for p in samples:
        parsed = parse_docx(p)
        st, _ = engine.start(parsed, p.name, schema, use_llm=False)
        _assert_nothing_lost(parsed, st, schema, p.name)


def test_no_form_content_lost_after_full_conversation(schema, samples):
    for reply in ("Confirmed by the client.", "It's in the form", "Yes", "not decided yet", "leave it for the attorney"):
        for p in samples:
            parsed = parse_docx(p)
            st, _ = engine.start(parsed, p.name, schema, use_llm=False)
            for _ in range(80):
                if st.done:
                    break
                engine.handle(st, schema, reply, use_llm=False)
            _assert_nothing_lost(parsed, st, schema, f"{p.name} / {reply}")


def test_conditional_answer_on_form_is_not_called_not_applicable(schema, samples):
    p = next(p for p in samples if "Exemplar_3" in p.name)
    st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
    r = build_report(export_dict(st, schema))
    rows = {x["label"]: x for s in r["sections"] for x in s["rows"]}
    assert "Should this be a loan or more equity?" in rows["Capital call terms"]["value"]
    assert rows["Capital call terms"]["status"] == "On form, not followed up"
    assert "To be discussed" in rows["Capital call terms"]["note"]
    assert "Capital call terms" not in [n["label"] for n in r["not_applicable"]]


def test_session_saved_before_new_fields_still_gets_a_full_report(schema, samples):
    from intake.rules import add_missing_fields
    p = next(p for p in samples if "Exemplar_3" in p.name)
    parsed = parse_docx(p)
    st, _ = engine.start(parsed, p.name, schema, use_llm=False)
    engine.handle(st, schema, "Let's go with Massachusetts.", use_llm=False)
    gaps_before, items_before = [f.id for f in gaps(st, schema)], list(st.attorney_items)
    for f in schema.fields:
        if f.tier == "record":
            del st.fields[f.id]
    add_missing_fields(st, schema)
    assert [f.id for f in gaps(st, schema)] == gaps_before and st.attorney_items == items_before
    assert st.fields["formation_state"].source.startswith("chat:")   # existing answers untouched
    _assert_nothing_lost(parsed, st, schema, p.name)


def test_record_fields_never_change_the_chat(schema, samples):
    for p in samples:
        st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
        record = [f.id for f in schema.fields if f.tier == "record"]
        assert record and not set(record) & {f.id for f in gaps(st, schema)}
