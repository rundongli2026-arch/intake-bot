"""Rule-based parser for the firm's General Corporate Client Intake Form (.docx).

Splits the document by the fixed question order, reads checkboxes (☒/☐) and detects blanks. No model calls.
Returns {qid: {"label", "kind", "answer", "options", "checked", "status", "flags"}}.
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import BinaryIO

from docx import Document
from docx.oxml.ns import qn

# (question id, key, question text prefix, kind, parent condition)
QUESTIONS = [
    ("A01", "company_org_name", "Company / Organization Name", "text", None),
    ("A02", "primary_contact", "Primary Contact Name and Title", "text", None),
    ("A03", "email", "Email", "text", None),
    ("A04", "phone", "Phone", "text", None),
    ("A05", "company_address", "Company Address", "text", None),
    ("A06", "website", "Website", "text", None),
    ("A07", "entity_type", "Entity Type:", "text", None),
    ("A08", "formation_state", "State / Jurisdiction of Formation", "text", None),
    ("A09", "formation_date", "Approximate Date of Formation", "text", None),
    ("A10", "industry", "Industry / Business Description", "text", None),
    ("A11", "referral", "How were you referred to us?", "text", None),
    ("B01", "llc_name", "Proposed LLC Name", "text", None),
    ("B02", "alternate_names", "Alternate LLC Names", "text", None),
    ("B03", "principal_office", "Principal office address", "text", None),
    ("B04", "registered_agent", "Registered agent name", "text", None),
    ("B05", "business_purpose", "Business purpose", "text", None),
    ("B06", "ein_needed", "Will the LLC need an EIN?", "choice", None),
    ("B07", "ein_responsible_party", "If yes, please identify the responsible party", "text", ("B06", {"Yes"})),
    ("B08", "tax_classification", "Expected tax classification:", "choice_text", None),
    ("B09", "cpa_consulted", "Has a CPA or tax advisor been consulted", "choice", None),
    ("B10", "cpa_details", "If yes, please identify the advisor", "text", ("B09", {"Yes"})),
    ("C01", "management_structure", "How will the LLC be managed?", "choice_text", None),
    ("C02", "member_managers", "If member-managed, please identify", "text", ("C01", {"Member-managed"})),
    ("C03", "managers", "If manager-managed, please identify", "text", ("C01", {"Manager-managed"})),
    ("C04", "board_members", "If board-managed, please identify", "text", ("C01", {"Board-managed"})),
    ("C05", "authorized_signers", "Please identify any officers or other persons who should have authority", "text", None),
    ("C06", "approval_required", "Should any actions require member, manager or board approval?", "choice", None),
    ("C07", "approval_details", "If yes, please identify approval thresholds", "text", ("C06", {"Yes"})),
    ("D01", "members", "Please identify each initial member", "text", None),
    ("D02", "contributions", "What will each member contribute", "text", None),
    ("D03", "pro_rata_distributions", "Will profits, losses and distributions follow", "choice", None),
    ("D04", "distribution_details", "If no, please describe any special allocation", "text", ("D03", {"No"})),
    ("D05", "capital_calls", "Will the LLC have capital calls", "choice", None),
    ("D06", "capital_call_details", "If yes, please describe timing", "text", ("D05", {"Yes"})),
    ("D07", "compensation", "Should any member, manager, board member or officer receive compensation", "choice", None),
    ("D08", "compensation_details", "If yes, please describe", "text", ("D07", {"Yes"})),
    ("E01", "transfer_restrictions", "Are there any desired restrictions on transfers", "choice", None),
    ("E02", "transfer_details", "If yes, please describe any consent rights", "text", ("E01", {"Yes"})),
    ("E03", "exit_events", "What should happen if a member dies", "text", None),
    ("E04", "buy_sell_rights", "Should the operating agreement include buy-sell rights", "choice", None),
    ("E05", "buy_sell_details", "If yes, please describe", "text", ("E04", {"Yes"})),
    ("E06", "fiduciary_duties", "Should any member, manager or board member owe limited", "choice", None),
    ("E07", "confidentiality_ip", "Please describe any expectations regarding confidentiality", "text", None),
    ("E08", "partnership_representative", "Who should serve as tax matters partner", "text", None),
    ("E09", "fiscal_year_accounting", "What fiscal year, accounting method", "text", None),
    ("F01", "owners", "Please identify the company", "text", None),
    ("F02", "decision_makers", "Please identify any directors, managers, officers or other authorized", "text", None),
    ("F03", "other_parties", "Are there any other parties involved", "choice", None),
    ("F04", "other_parties_list", "If yes, please list names and roles", "text", ("F03", {"Yes"})),
    ("G01", "background_documents", "Please provide copies of any documents", "text", None),
    ("H01", "disputes", "Please let us know whether there are any actual or potential disputes", "text", None),
    ("H02", "adverse_parties", "Please identify any individuals or companies that may be adverse", "text", None),
    ("H03", "other_info", "Please include any other information", "text", None),
]

SECTION_HEADINGS = {
    "general corporate client intake form", "client and company information",
    "llc formation and governance information", "llc management structure",
    "members, capitalization and economics", "operating agreement terms",
    "ownership and key parties", "background documents", "additional information",
}
TEMPLATE_LINES = [r"^name / ", r"^_{5,}$", r"^training exemplar", r"^thank you for contacting", r"^submitting this form"]
BG_ITEMS = [
    "certificate of organization", "any existing or draft operating agreement",
    "member list, ownership schedule", "any prior consents", "tax, accounting or cpa guidance",
    "contracts, proposals, term sheets", "relevant emails, notices", "any deadlines, agency notices",
]
UNDECIDED_OPTIONS = ("to be discussed", "unknown")


class ParseError(Exception):
    """The file could not be parsed (not a .docx, or not this version of the firm's template)."""


def norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def _paragraphs(src):
    doc = Document(src)
    for p in doc.element.body.iter(qn("w:p")):
        text = norm("".join(t.text or "" for t in p.iter(qn("w:t"))))
        if text:
            yield text


def _split_choices(text: str):
    parts = re.split(r"([☐☒])", text)
    options, checked = [], []
    for i in range(1, len(parts) - 1, 2):
        opt = parts[i + 1].strip()
        options.append(opt)
        if parts[i] == "☒":
            checked.append(opt)
    return options, checked


def parse_docx(src: str | Path | bytes | BinaryIO) -> dict:
    if isinstance(src, (bytes, bytearray)):
        src = io.BytesIO(src)
    elif isinstance(src, Path):
        src = str(src)
    items = {qid: {"id": qid, "key": key, "label": label, "kind": kind, "lines": [], "options": [], "checked": []}
             for qid, key, label, kind, _ in QUESTIONS}
    order = [q[0] for q in QUESTIONS]
    ptr, current, matched = 0, None, 0
    try:
        paras = list(_paragraphs(src))
    except Exception as e:  # not a valid .docx
        raise ParseError(f"Could not read the file as a Word document ({type(e).__name__}).") from e
    for text in paras:
        low = text.lower()
        if low in SECTION_HEADINGS:
            continue
        hit = next((j for j in range(ptr, min(ptr + 4, len(order)))
                    if low.startswith(items[order[j]]["label"].lower())), None)
        if hit is not None:
            current, ptr = items[order[hit]], hit + 1
            matched += 1
            current["full_label"] = re.split(r"[☐☒]", text)[0].strip().rstrip(":").strip()   # full question text
            if "☐" in text or "☒" in text:
                current["options"], current["checked"] = _split_choices(text)
            continue
        if current is None or any(re.search(p, low) for p in TEMPLATE_LINES):
            continue
        if current["id"] == "G01":
            base = low.split(" — ")[0]
            if any(base.startswith(b) for b in BG_ITEMS):
                if " — " in text:
                    current["lines"].append(text)
                continue
        current["lines"].append(text)

    if matched < len(QUESTIONS) * 0.8:
        raise ParseError(f"Only {matched} of {len(QUESTIONS)} questions were recognised. "
                         "This demo supports the firm's General Corporate Client Intake Form template only.")

    for qid, key, label, kind, parent in QUESTIONS:
        it = items[qid]
        it["answer"] = "\n".join(it.pop("lines")).strip()
        flags = []
        has_text, has_choice = bool(it["answer"]), bool(it["checked"])
        triggered = True
        if parent:
            pid, trig = parent
            triggered = bool(set(items[pid]["checked"]) & trig)
            if not triggered and has_text:
                flags.append(f"answered although {pid} is not {sorted(trig)}")
        answered = has_choice if kind == "choice" else (has_choice or has_text)
        unsure_choice = any(c.lower().startswith(UNDECIDED_OPTIONS) for c in it["checked"])
        if parent and not triggered and not has_text:
            status = "not_applicable"
        elif not answered:
            status = "blank"
        elif unsure_choice:
            status = "undecided"
        else:
            status = "answered"
        it["status"], it["flags"] = status, flags
    return items


def parse_member_rows(answer: str) -> list[dict]:
    """One person per line as 'Name / Address / Email / % / Individual'; lines that don't split are kept in _unparsed."""
    cols = ["name", "address", "email", "ownership", "type"]
    rows = []
    for line in answer.splitlines():
        parts = [p.strip() for p in line.split(" / ")]
        if len(parts) >= 4:
            rows.append(dict(zip(cols, parts + [""] * (len(cols) - len(parts)))))
        else:
            rows.append({"_unparsed": line})
    return rows
