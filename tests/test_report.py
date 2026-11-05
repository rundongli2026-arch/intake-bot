from intake import engine
from intake.export import export_dict
from intake.parser import parse_docx
from intake.report import build_report, render_docx, render_markdown


def test_report_offline(schema, samples):
    p = next(p for p in samples if "Exemplar_3" in p.name)
    st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
    engine.handle(st, schema, "Massachusetts", use_llm=False)  # 记到第一问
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
