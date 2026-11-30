import io

from conftest import run_all
from docx import Document

from intake import engine
from intake.export import export_dict
from intake.report import build_report, render_docx, render_markdown


def _flat(s):
    return " ".join(str(s).split())


def test_report_sections(schema):
    st = engine.start(schema)
    engine.handle(st, schema, "Halcyon Peptide Therapeutics", use_llm=False)
    engine.handle(st, schema, "Should we list two contacts?", use_llm=False)
    r = build_report(export_dict(st, schema))
    md = render_markdown(r)
    assert "Halcyon" in md and "## 2. Items for attorney review" in md
    assert "- (Primary contact): Should we list two contacts?" in md and "No — the chat was not finished" in md
    data = render_docx(r)
    assert data[:2] == b"PK" and len(data) > 10000
    assert "sk-" not in md


def test_nothing_the_client_gave_is_lost(schema):
    """Every typed answer, button, detail box, row cell, ticked item and note appears in the facts table."""
    for overrides in ({}, {"management_structure": {"option": "Board-managed", "note": "note-board"},
                           "already_formed": {"option": "No"}}):
        st, asked = run_all(schema, overrides)
        export = export_dict(st, schema)
        r = build_report(export)
        md = render_markdown(r).replace("\\|", "|").replace("<br>", " ")
        facts = _flat(md.split("## 3. Facts collected")[1].split("## 4. Changes made")[0])
        doc = Document(io.BytesIO(render_docx(r)))
        cells = _flat(" ".join(c.text for t in doc.tables for row in t.rows for c in row.cells))
        for f in export["fields"]:
            if f["id"] not in asked:
                continue
            pieces = [f["detail"], f["client_note"]] + (f["value_text"] or "").splitlines()
            assert any(pieces), f["id"]
            for piece in filter(None, pieces):
                assert _flat(piece) in facts, f"{f['id']} missing from Markdown facts: {piece}"
                assert _flat(piece) in cells, f"{f['id']} missing from Word tables: {piece}"


def test_api_round_trip(schema, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import main
    monkeypatch.setattr(main, "SESSIONS_DIR", tmp_path)
    c = TestClient(main.app)
    s = c.post("/api/sessions").json()
    assert s["current"]["id"] == "company_org_name" and s["progress"]["done"] == 0
    s = c.post(f"/api/sessions/{s['id']}/reply", json={"text": "Acme Robotics", "use_llm": False}).json()
    assert s["current"]["id"] == "primary_contact"
    bad = c.post(f"/api/sessions/{s['id']}/reply", json={"answer": {"option": "Yes"}})
    assert bad.status_code == 400                               # a text question does not take a button answer
    assert c.get(f"/api/sessions/{s['id']}/report.md").status_code == 200
