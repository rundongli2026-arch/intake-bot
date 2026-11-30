"""Handoff report for the attorney, built by rules from the export JSON. No model involved.

build_report(export) -> dict (the report's data)
render_markdown(report) -> str
render_docx(report) -> bytes
"""
from __future__ import annotations

import io
import re
from datetime import datetime

STATUS_TEXT = {
    "filled": "Complete", "vague": "Needs clarification", "undecided": "Undecided",
    "missing": "Missing", "na": "Not applicable", "attorney": "For attorney review", "skipped": "No answer given",
}
DISCLAIMER = ("Demo output — not legal advice. All answers were given by the client in a synthetic-data demo "
              "and have NOT been verified by an attorney. Question rules (required tiers, follow-up limits, "
              "conditional logic) are provisional and pending attorney confirmation.")


def _val(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        return ", ".join(map(str, v))
    return str(v)


def _source_text(src: str | None) -> str:
    if not src:
        return ""
    if src.startswith("chat:turn"):
        return f"Typed, turn {src[9:]}"
    if src.startswith("button:turn"):
        return f"Selected, turn {src[11:]}"
    if src == "rule":
        return "Worked out by rules"
    return src


def _answer(f: dict) -> str:
    """The answer with its detail box."""
    text = " — ".join(x for x in (f.get("value_text") or "", f.get("detail") or "") if x)
    if not text and f["status"] in ("undecided", "attorney") and (f.get("source") or "").startswith("button"):
        return "(client chose “Leave it for the attorney”)" if f.get("note") == "left_for_attorney" or f["status"] == "attorney" \
            else "(client chose “Not sure yet”)"
    return text


def _details(f: dict) -> str:
    """The client's note and anything the rules added. Never truncated."""
    parts = [f"Client note: {f['client_note']}"] if f.get("client_note") else []
    note = f.get("note")
    if note and note not in ("left_for_attorney", "chose_undecided_option"):
        parts.append("Could not be matched to an option" if note == "unmatched_option" else note[:1].upper() + note[1:])
    if f["status"] in ("undecided", "attorney") and f.get("evidence") and f["evidence"] != f.get("value_text"):
        parts.append(f"Client said: {f['evidence']}")
    return "\n".join(parts)


def build_report(export: dict) -> dict:
    by_id = {f["id"]: f for f in export["fields"]}
    fields = [f for f in export["fields"] if f["tier"] != "derived"
              and (f["tier"] != "record" or f["value"] not in (None, "", []))]

    def v(fid):
        return _val(by_id.get(fid, {}).get("value"))

    sections: dict[str, list] = {}
    for f in fields:
        sections.setdefault(f["section"], []).append(f)

    attorney_fields = [f for f in fields if f["status"] == "attorney"]
    from_client = ("Client question", "Client note", "Client asks")
    client_questions = [re.sub(r"^Client (question|note|asks for advice)\s*", "", x).lstrip(": ")
                        for x in export["attorney_items"] if x.startswith(from_client)]
    attorney_reasons = {x.split(":", 1)[0]: x.split(":", 1)[1].strip()
                        for x in export["attorney_items"] if not x.startswith(from_client) and ":" in x}
    other_flags = [x for x in export["attorney_items"]
                   if not x.startswith(from_client) and x.split(":", 1)[0] not in {f["label"] for f in attorney_fields}]

    changes = []
    for f in fields:
        for h in f.get("history", []):
            if h.get("value") not in (None, "", []) and h.get("value") != f["value"] and f["value"] not in (None, "", []):
                changes.append({"label": f["label"], "old": h.get("value_text") or _val(h["value"]), "new": _answer(f),
                                "old_source": _source_text(h.get("source")), "new_source": _source_text(f["source"])})

    open_items = [f for f in fields if f["status"] in ("missing", "vague", "undecided", "skipped")]
    na = [f for f in fields if f["status"] == "na"]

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
            ("Formation date / target", v("formation_date") or v("target_formation_date")),
            ("Primary contact", " · ".join(x for x in (v("primary_contact"), v("contact_email"), v("contact_phone")) if x)),
            ("Intake complete", "Yes" if export.get("complete") else "No — the chat was not finished"),
        ],
        "attorney_fields": [{"label": f["label"], "section": f["section"], "value": _answer(f) or f.get("evidence") or "",
                             "reason": attorney_reasons.get(f["label"], "")} for f in attorney_fields],
        "client_questions": client_questions,
        "other_flags": other_flags,
        "sections": [{"title": title, "rows": [{
            "label": f["label"], "tier": f["tier"],
            "status": STATUS_TEXT[f["status"]], "value": _answer(f),
            "source": _source_text(f["source"]), "evidence": _details(f), "note": "",
        } for f in rows if f["status"] != "na"]} for title, rows in sections.items()],
        "changes": changes,
        "open_items": [{"label": f["label"], "section": f["section"], "status": STATUS_TEXT[f["status"]],
                        "value": _answer(f) or f.get("evidence") or ""} for f in open_items],
        "not_applicable": [{"label": f["label"], "section": f["section"]} for f in na],
        "documents": export.get("documents", []),
        "transcript": export["transcript"],
    }


# ---------------- Markdown ----------------

def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", "<br>")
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
    L += ["**Questions and requests from the client (not answered by the assistant):**", ""]
    L += [f"- {q}" for q in r["client_questions"]] or ["- None"]
    if r["other_flags"]:
        L += ["", "**Flagged by the rules:**", ""] + [f"- {x}" for x in r["other_flags"]]
    L += ["", "## 3. Facts collected", ""]
    for s in r["sections"]:
        if not s["rows"]:
            continue
        L += [f"### {s['title']}", "", _md_table(["Question", "Status", "Answer", "How it was given", "Client note / remarks"],
             [[x["label"], x["status"], x["value"], x["source"], x["evidence"] or x["note"]] for x in s["rows"]]), ""]
    L += ["## 4. Changes made during the chat", ""]
    L += [_md_table(["Field", "Previous value", "New value", "Previous source", "New source"],
                    [[c["label"], c["old"], c["new"], c["old_source"], c["new_source"]] for c in r["changes"]]), ""] \
        if r["changes"] else ["No answers were changed in the chat.", ""]
    L += ["## 5. Open items (no definite answer)", ""]
    L += [_md_table(["Field", "Section", "Status", "Current value"],
                    [[o["label"], o["section"], o["status"], o["value"]] for o in r["open_items"]]), ""] \
        if r["open_items"] else ["None.", ""]
    L += ["## 6. Not applicable (skipped by rules)", ""]
    L += [", ".join(f"{n['label']} ({n['section']})" for n in r["not_applicable"]) or "None.", ""]
    L += ["## 7. Draft documents", "",
          "Blanks in the firm's templates filled from the answers above. A blank with no definite answer is left as it is in the draft.", ""]
    for d in r["documents"]:
        L += [f"### {d['title']} — {d['filled']} of {d['total']} blanks filled", ""]
        if d["review"]:
            L += [f"_{d['review']}_", ""]
        L += [_md_table(["Blank", "Value", "Taken from", "Note for the attorney"],
                        [[b["blank"], b["value"] or "(left blank)", b["source"], b["note"]] for b in d["blanks"]]), ""]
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
    doc.add_paragraph("Questions and requests from the client (not answered by the assistant):")
    for q in r["client_questions"] or ["None"]:
        doc.add_paragraph(q, style="List Bullet")
    if r["other_flags"]:
        doc.add_paragraph("Flagged by the rules:")
        for x in r["other_flags"]:
            doc.add_paragraph(x, style="List Bullet")
    doc.add_heading("3. Facts collected", 1)
    for s in r["sections"]:
        if not s["rows"]:
            continue
        doc.add_heading(s["title"], 2)
        table(["Question", "Status", "Answer", "How it was given", "Client note / remarks"],
              [[x["label"], x["status"], x["value"], x["source"], x["evidence"] or x["note"]] for x in s["rows"]])
    doc.add_heading("4. Changes made during the chat", 1)
    if r["changes"]:
        table(["Field", "Previous value", "New value", "Previous source", "New source"],
              [[c["label"], c["old"], c["new"], c["old_source"], c["new_source"]] for c in r["changes"]])
    else:
        doc.add_paragraph("No answers were changed in the chat.")
    doc.add_heading("5. Open items (no definite answer)", 1)
    if r["open_items"]:
        table(["Field", "Section", "Status", "Current value"],
              [[o["label"], o["section"], o["status"], o["value"]] for o in r["open_items"]])
    else:
        doc.add_paragraph("None.")
    doc.add_heading("6. Not applicable (skipped by rules)", 1)
    doc.add_paragraph(", ".join(f"{n['label']} ({n['section']})" for n in r["not_applicable"]) or "None.")
    doc.add_heading("7. Draft documents", 1)
    doc.add_paragraph("Blanks in the firm's templates filled from the answers above. "
                      "A blank with no definite answer is left as it is in the draft.")
    for d in r["documents"]:
        doc.add_heading(f"{d['title']} — {d['filled']} of {d['total']} blanks filled", 2)
        if d["review"]:
            doc.add_paragraph(d["review"]).runs[0].italic = True
        table(["Blank", "Value", "Taken from", "Note for the attorney"],
              [[b["blank"], b["value"] or "(left blank)", b["source"], b["note"]] for b in d["blanks"]])
    doc.add_heading("Appendix: chat transcript", 1)
    for m in r["transcript"]:
        p = doc.add_paragraph()
        p.add_run(f"{m['role'].capitalize()}: ").bold = True
        p.add_run(m["content"])
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
