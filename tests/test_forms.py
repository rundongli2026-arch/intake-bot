import io

from conftest import run_all
from docx import Document

from intake import engine, forms
from intake.export import export_dict
from intake.report import build_report, render_markdown

ANSWERS = {
    "management_structure": {"option": "Manager-managed"},
    "managers": {"rows": [{"name": "Noor Aldana", "title": "CEO"}, {"name": "Felix Brandt", "title": "Cafe lead"}]},
    "members": {"rows": [{"name": "Noor Aldana", "address": "1 Wharf St, Salem MA", "ownership": "60%"},
                         {"name": "Felix Brandt", "address": "2 Wharf St, Salem MA", "ownership": "40%"}]},
    "registered_agent": {"option": "I will name a registered agent", "detail": "Roe Agents, Inc., 12 Main St, Dover DE 19901"},
    "company_name": "Harbor Lantern Books LLC", "principal_office": "22 Wharf Street, Salem, MA 01970",
    "partnership_representative": "Noor Aldana", "fiscal_year": "Calendar year, cash basis.",
    "already_formed": {"option": "No"},
}


def _plan(st, schema, form_id):
    form = next(f for f in forms.fill_plan(st, schema) if f["id"] == form_id)
    return form, {b["blank"]: b for b in form["blanks"]}


def test_plan_follows_the_content_map(schema):
    st, _ = run_all(schema, ANSWERS)
    form, b = _plan(st, schema, "llc_agreement")
    assert b["[COMPANY NAME]"]["value"] == "Harbor Lantern Books LLC"
    assert b["[MEMBER/MANAGER NAME]"]["value"] == "Noor Aldana; Felix Brandt"
    assert "template is written for one" in b["[MEMBER/MANAGER NAME]"]["note"]
    assert b["[REGISTERED AGENT NAME]"]["value"] == "Roe Agents, Inc."
    assert b["[REGISTERED OFFICE ADDRESS]"]["value"] == "12 Main St, Dover DE 19901"
    assert b["[PRINCIPAL OFFICE ADDRESS]"]["value"] == "22 Wharf Street, Salem, MA 01970"
    assert not b["[DATE]"]["filled"] and form["filled"] == 6
    form, b = _plan(st, schema, "initial_consent")
    assert (b["[MANAGER NAME 1]"]["value"], b["[MANAGER NAME 2]"]["value"]) == ("Noor Aldana", "Felix Brandt")
    assert b["[CHIEF EXECUTIVE OFFICER NAME]"]["value"] == "Noor Aldana"
    assert b["[FISCAL YEAR END DATE]"]["value"] == "December 31"
    assert not b["[FORMATION DATE]"]["filled"] and b["[FORMATION DATE]"]["note"] == "Does not apply to this client."
    assert not b["[SUBSIDIARY NAME]"]["filled"]


def test_nothing_is_filled_without_a_definite_answer(schema):
    st = engine.start(schema)
    for form in forms.fill_plan(st, schema):
        assert form["filled"] == 0 and all(b["note"] for b in form["blanks"])
    st, _ = run_all(schema, {**ANSWERS, "registered_agent": {"option": "Please have the firm arrange one"},
                             "partnership_representative": "Probably Noor, unless the accountant says otherwise"})
    _, b = _plan(st, schema, "llc_agreement")
    assert not b["[REGISTERED AGENT NAME]"]["filled"] and "firm arrange" in b["[REGISTERED AGENT NAME]"]["note"]
    _, b = _plan(st, schema, "initial_consent")
    assert "tentative" in b["[PARTNERSHIP REPRESENTATIVE NAME]"]["note"]


def _template():
    """A small stand-in with the things that make Word templates awkward: a blank split across runs,
    two blanks in one paragraph, a table cell and a footer."""
    doc = Document()
    p = doc.add_paragraph()
    for piece in ("AGREEMENT OF [COMP", "ANY NA", "ME] dated [DATE]"):
        p.add_run(piece)
    p.runs[0].bold = True
    doc.add_paragraph("By [MEMBER/MANAGER NAME], office at [PRINCIPAL OFFICE ADDRESS].")
    doc.add_table(rows=1, cols=1).rows[0].cells[0].text = "[MEMBER/MANAGER NAME]"
    doc.sections[0].footer.paragraphs[0].text = "[Signature Page of [COMPANY NAME]]"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_fill_docx_keeps_the_template_and_leaves_unanswered_blanks():
    data, counts = forms.fill_docx(_template(), {"[COMPANY NAME]": "Harbor Lantern Books LLC",
                                                 "[MEMBER/MANAGER NAME]": "Noor Aldana"})
    doc = Document(io.BytesIO(data))
    first = doc.paragraphs[0]
    assert first.text == "AGREEMENT OF Harbor Lantern Books LLC dated [DATE]" and first.runs[0].bold
    assert doc.paragraphs[1].text == "By Noor Aldana, office at [PRINCIPAL OFFICE ADDRESS]."
    assert doc.tables[0].rows[0].cells[0].text == "Noor Aldana"
    assert doc.sections[0].footer.paragraphs[0].text == "[Signature Page of Harbor Lantern Books LLC]"
    assert counts == {"[COMPANY NAME]": 2, "[MEMBER/MANAGER NAME]": 2}


def test_render_form_and_report_section(schema, tmp_path, monkeypatch):
    st, _ = run_all(schema, ANSWERS)
    monkeypatch.setattr(forms, "TEMPLATES", tmp_path)
    try:
        forms.render_form("llc_agreement", st, schema)
        raise AssertionError("expected TemplateMissing")
    except forms.TemplateMissing as e:
        assert "templates/README.md" in str(e)
    name = forms.load_forms()[0]["template"]
    (tmp_path / name).write_bytes(_template())
    data, filename = forms.render_form("llc_agreement", st, schema)
    assert filename == "LLC Agreement - DRAFT.docx"
    assert "Harbor Lantern Books LLC" in Document(io.BytesIO(data)).paragraphs[0].text
    md = render_markdown(build_report(export_dict(st, schema)))
    assert "## 7. Draft documents" in md and "### LLC Agreement — 6 of 7 blanks filled" in md
    assert "| [DATE] | (left blank) |" in md


def test_the_firms_templates_have_no_blank_the_map_misses():
    """Runs only where the firm's templates are present (they are not committed)."""
    import re

    import pytest
    for form in forms.load_forms():
        path = forms.TEMPLATES / form["template"]
        if not path.exists():
            pytest.skip("templates not present")
        found = set()
        for p in forms._paragraphs(Document(str(path))):
            found |= set(re.findall(r"\[[A-Z][A-Z0-9 /]*\]", "".join(r.text for r in p.runs)))
        assert found == set(form["blanks"]), form["title"]
