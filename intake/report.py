"""Handoff report for the attorney, built by rules from the export JSON. No model involved.

build_report(export) -> dict (the report's data)
render_markdown(report) -> str
render_docx(report) -> bytes
"""
from __future__ import annotations

import io
from datetime import datetime

STATUS_TEXT = {
    "filled": "Complete", "vague": "Needs clarification", "undecided": "Undecided",
    "missing": "Missing", "na": "Not applicable", "attorney": "For attorney review", "skipped": "No answer given",
}
DISCLAIMER = ("Demo output — not legal advice. All values were provided by the client through a synthetic-data demo "
              "and have NOT been verified by an attorney. Field rules (required tiers, follow-up limits, "
              "conditional logic) are provisional and pending attorney confirmation.")


def _val(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        return ", ".join(map(str, v))
    return str(v)


def _one_line(s: str, n: int = 160) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _source_text(src: str | None) -> str:
    if not src:
        return ""
    if src.startswith("form:"):
        return f"Questionnaire {src[5:]}"
    if src.startswith("chat:turn"):
        return f"Chat, turn {src[9:]}"
    if src == "llm-review":
        return "Questionnaire (assessed by model)"
    if src == "rule-heuristic":
        return "Inferred by rules"
    return src


def _flat(s) -> str:
    return " ".join(str(s or "").split())


def _form_answer(q: dict) -> str:
    """A question's full answer on the form: ticked options plus any written text."""
    checked = ", ".join(q.get("checked") or [])
    return " — ".join(x for x in (checked, (q.get("answer") or "").strip()) if x)


def _details(f: dict, answers: dict) -> str:
    """The row's evidence, plus any form answer not already visible in the row. Never truncated."""
    value = _flat(_val(f["value"]))
    evidence = (f.get("evidence") or "").strip()
    parts = [evidence] if evidence and _flat(evidence) not in value else []
    shown = value + " " + " ".join(_flat(p) for p in parts)
    for qid in f.get("form_sources") or []:
        text = _form_answer(answers.get(qid) or {})
        if text and _flat(text) not in shown:
            parts.append(f"Form {qid}: {text}")
    return "\n".join(parts)


def _na_note(f: dict, by_id: dict) -> str:
    cond = f.get("applies_if")
    parent = by_id.get(cond["field"]) if cond else None
    if parent:
        return f"Filled on the form although “{parent['label']}” is “{_val(parent['value'])}”. Not followed up in chat."
    return "Filled on the form although this section was skipped by rules. Not followed up in chat."


def build_report(export: dict) -> dict:
    by_id = {f["id"]: f for f in export["fields"]}
    answers = export.get("questionnaire_answers") or {}
    fields = [f for f in export["fields"] if f["tier"] != "derived"
              and (f["tier"] != "record" or f["value"] not in (None, "", []))]

    def has_content(f):
        return f["value"] not in (None, "", []) or any(_form_answer(answers.get(q) or {}) for q in f.get("form_sources") or [])

    def v(fid):
        return _val(by_id.get(fid, {}).get("value"))

    sections: dict[str, list] = {}
    for f in fields:
        sections.setdefault(f["section"], []).append(f)

    attorney_fields = [f for f in fields if f["status"] == "attorney"]
    client_questions = [x[len("Client question: "):] for x in export["attorney_items"] if x.startswith("Client question: ")]
    attorney_reasons = {x.split(":", 1)[0]: x.split(":", 1)[1].strip()
                        for x in export["attorney_items"] if not x.startswith("Client question: ") and ":" in x}

    changes = []
    for f in fields:
        for h in f.get("history", []):
            if h.get("value") not in (None, "", []) and h.get("value") != f["value"] and f["value"] not in (None, "", []):
                changes.append({"label": f["label"], "old": _val(h["value"]), "new": _val(f["value"]),
                                "old_source": _source_text(h.get("source")), "new_source": _source_text(f["source"])})

    open_items = [f for f in fields if f["status"] in ("missing", "vague", "undecided", "skipped")]
    na = [f for f in fields if f["status"] == "na" and not has_content(f)]
    turns = sum(1 for m in export["transcript"] if m["role"] == "user")

    return {
        "title": f"Intake handoff report — {v('company_name') or 'Unnamed LLC'}",
        "generated_at": export.get("generated_at") or datetime.now().isoformat(timespec="seconds"),
        "disclaimer": export.get("disclaimer", DISCLAIMER),
        "summary": [
            ("Proposed LLC name", v("company_name")),
            ("State of formation", v("formation_state")),
            ("Management structure", v("management_structure")),
            ("Number of members", v("member_count")),
            ("Already formed", v("already_formed")),
            ("Primary contact", " · ".join(x for x in (v("primary_contact"), v("contact_email"), v("contact_phone")) if x)),
            ("Questionnaire file", export.get("form_name", "")),
            ("Intake complete", "Yes" if export.get("complete") else "No — follow-up was not finished"),
            ("Client replies in chat", str(turns)),
        ],
        "attorney_fields": [{"label": f["label"], "section": f["section"], "value": _val(f["value"]),
                             "reason": attorney_reasons.get(f["label"], "")} for f in attorney_fields],
        "client_questions": client_questions,
        "sections": [{"title": title, "rows": [{
            "label": f["label"], "tier": f["tier"],
            "status": "On form, not followed up" if f["status"] == "na" else STATUS_TEXT[f["status"]],
            "value": _val(f["value"]),
            "source": _source_text(f["source"]), "evidence": _details(f, answers),
            "note": _na_note(f, by_id) if f["status"] == "na" else _one_line(f.get("note") or "", 120),
        } for f in rows if f["status"] != "na" or has_content(f)]} for title, rows in sections.items()],
        "changes": changes,
        "open_items": [{"label": f["label"], "section": f["section"], "status": STATUS_TEXT[f["status"]],
                        "value": _val(f["value"])} for f in open_items],
        "not_applicable": [{"label": f["label"], "section": f["section"]} for f in na],
        "transcript": export["transcript"],
    }


# ---------------- Markdown ----------------

def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def render_markdown(r: dict) -> str:
    L = [f"# {r['title']}", "", f"_Generated {r['generated_at']}_", "", f"> {r['disclaimer']}", ""]
    L += ["## 1. Summary", "", _md_table(["Item", "Value"], [[k, v] for k, v in r["summary"]]), ""]
    L += ["## 2. Items for attorney review", ""]
    if r["attorney_fields"]:
        L += [_md_table(["Field", "Section", "Client's current answer", "Why flagged"],
                        [[a["label"], a["section"], a["value"], a["reason"]] for a in r["attorney_fields"]]), ""]
    else:
        L += ["No fields were escalated.", ""]
    L += ["**Questions the client asked (not answered by the assistant):**", ""]
    L += [f"- {q}" for q in r["client_questions"]] or ["- None"]
    L += ["", "## 3. Facts collected", ""]
    for s in r["sections"]:
        if not s["rows"]:
            continue
        L += [f"### {s['title']}", "", _md_table(["Field", "Status", "Value", "Source", "Evidence / note"],
             [[x["label"], x["status"], x["value"], x["source"], x["evidence"] or x["note"]] for x in s["rows"]]), ""]
    L += ["## 4. Changes made during the chat", ""]
    L += [_md_table(["Field", "Previous value", "New value", "Previous source", "New source"],
                    [[c["label"], c["old"], c["new"], c["old_source"], c["new_source"]] for c in r["changes"]]), ""] \
        if r["changes"] else ["No questionnaire answers were changed in the chat.", ""]
    L += ["## 5. Open items (not yet answered)", ""]
    L += [_md_table(["Field", "Section", "Status", "Current value"],
                    [[o["label"], o["section"], o["status"], o["value"]] for o in r["open_items"]]), ""] \
        if r["open_items"] else ["None.", ""]
    L += ["## 6. Not applicable (skipped by rules)", ""]
    L += [", ".join(f"{n['label']} ({n['section']})" for n in r["not_applicable"]) or "None.", ""]
    L += ["## Appendix: chat transcript", ""]
    L += [f"**{m['role'].capitalize()}:** {m['content']}\n" for m in r["transcript"]]
    return "\n".join(L)


# ---------------- Word ----------------

def render_docx(r: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10)

    def table(headers, rows):
        t = doc.add_table(rows=1, cols=len(headers))
        t.style = "Light Grid Accent 1"
        for i, h in enumerate(headers):
            t.rows[0].cells[i].text = h
        for row in rows:
            cells = t.add_row().cells
            for i, c in enumerate(row):
                cells[i].text = str(c)
        doc.add_paragraph()

    doc.add_heading(r["title"], 0)
    doc.add_paragraph(f"Generated {r['generated_at']}").italic = True
    doc.add_paragraph(r["disclaimer"]).runs[0].italic = True
    doc.add_heading("1. Summary", 1)
    table(["Item", "Value"], [[k, v] for k, v in r["summary"]])
    doc.add_heading("2. Items for attorney review", 1)
    if r["attorney_fields"]:
        table(["Field", "Section", "Client's current answer", "Why flagged"],
              [[a["label"], a["section"], a["value"], a["reason"]] for a in r["attorney_fields"]])
    else:
        doc.add_paragraph("No fields were escalated.")
    doc.add_paragraph("Questions the client asked (not answered by the assistant):")
    for q in r["client_questions"] or ["None"]:
        doc.add_paragraph(q, style="List Bullet")
    doc.add_heading("3. Facts collected", 1)
    for s in r["sections"]:
        if not s["rows"]:
            continue
        doc.add_heading(s["title"], 2)
        table(["Field", "Status", "Value", "Source", "Evidence / note"],
              [[x["label"], x["status"], x["value"], x["source"], x["evidence"] or x["note"]] for x in s["rows"]])
    doc.add_heading("4. Changes made during the chat", 1)
    if r["changes"]:
        table(["Field", "Previous value", "New value", "Previous source", "New source"],
              [[c["label"], c["old"], c["new"], c["old_source"], c["new_source"]] for c in r["changes"]])
    else:
        doc.add_paragraph("No questionnaire answers were changed in the chat.")
    doc.add_heading("5. Open items (not yet answered)", 1)
    if r["open_items"]:
        table(["Field", "Section", "Status", "Current value"],
              [[o["label"], o["section"], o["status"], o["value"]] for o in r["open_items"]])
    else:
        doc.add_paragraph("None.")
    doc.add_heading("6. Not applicable (skipped by rules)", 1)
    doc.add_paragraph(", ".join(f"{n['label']} ({n['section']})" for n in r["not_applicable"]) or "None.")
    doc.add_heading("Appendix: chat transcript", 1)
    for m in r["transcript"]:
        p = doc.add_paragraph()
        p.add_run(f"{m['role'].capitalize()}: ").bold = True
        p.add_run(m["content"])
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
