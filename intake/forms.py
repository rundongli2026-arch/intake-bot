"""Draft documents: put intake answers into the blanks of the firm's Word templates. Rules only, no model.

fill_plan(st, schema)            -> for every form, what goes into each blank and why
render_form(form_id, st, schema) -> the filled .docx as bytes

A blank is filled only when the intake has a definite answer for it. Everything else stays in the
document as it was (for example "[DATE]"), and the plan says why.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import yaml

from .rules import value_text
from .schema import Schema
from .state import IntakeState

ROOT = Path(__file__).resolve().parent.parent
FORM_MAP = ROOT / "config" / "form_map.yaml"
TEMPLATES = ROOT / "templates"
LONG = 12          # a typed answer with more words than this is probably a sentence, not a clean value
TENTATIVE = re.compile(r"\b(probably|maybe|perhaps|i think|i guess|for now|not sure|unless|if needed)\b", re.I)


class TemplateMissing(Exception):
    """The firm's template file is not in templates/."""


def load_forms(path: Path = FORM_MAP) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["forms"]


# ---------------- reading answers ----------------

def _filled(st: IntakeState, fid: str) -> bool:
    return st.fields[fid].status == "filled"


def _rows(st: IntakeState, fid: str) -> list[dict]:
    fs = st.fields[fid]
    return fs.value if fs.status == "filled" and isinstance(fs.value, list) else []


def _names(st: IntakeState, fid: str) -> list[str]:
    return [r["name"] for r in _rows(st, fid) if r.get("name")]


def _management(st: IntakeState) -> tuple[str, str]:
    """(option chosen, the rows question that lists the people who manage)."""
    v = st.fields["management_structure"].value
    option = v[0] if _filled(st, "management_structure") and isinstance(v, list) else ""
    return option, {"Manager-managed": "managers", "Member-managed": "member_managers",
                    "Board-managed": "board_members"}.get(option, "")


# Each rule returns (value or None, where it came from, note for the attorney or "").

def _member_names(st, schema):
    names = _names(st, "members")
    if not names:
        return None, "Initial members", "No member rows were entered."
    note = "" if len(names) == 1 else f"{len(names)} members were listed; the template is written for one."
    return "; ".join(names), "Initial members", note


def _member_addresses(st, schema):
    rows = _rows(st, "members")
    if not rows or not all(r.get("address") for r in rows):
        return None, "Initial members", "An address is missing for at least one member."
    note = "" if len(rows) == 1 else f"{len(rows)} members were listed; the template is written for one."
    return "; ".join(r["address"] for r in rows), "Initial members", note


def _member_n(n):
    def rule(st, schema):
        names = _names(st, "members")
        if len(names) < n:
            return None, "Initial members", f"Fewer than {n} members were listed."
        note = f"{len(names)} members were listed; the template has two signature lines." if len(names) > 2 else ""
        return names[n - 1], "Initial members", note
    return rule


def _manager_n(n):
    def rule(st, schema):
        option, fid = _management(st)
        if not fid:
            return None, "Management structure", f"Management structure is “{option or 'not decided'}”; no list of managers."
        names, label = _names(st, fid), schema.by_id[fid].label
        if len(names) < n:
            return None, label, f"Fewer than {n} people were listed."
        notes = []
        if option != "Manager-managed":
            notes.append(f"The client chose “{option}”; the template appoints Managers.")
        if len(names) > 2:
            notes.append(f"{len(names)} people were listed; the template has two lines.")
        return names[n - 1], label, " ".join(notes)
    return rule


CEO = re.compile(r"\bCEO\b|chief executive", re.I)


def _ceo_name(st, schema):
    for fid in ("managers", "member_managers", "board_members"):
        for r in _rows(st, fid):
            if r.get("name") and CEO.search(str(r.get("title") or "")):
                return r["name"], schema.by_id[fid].label, ""
    contact = st.fields["primary_contact"].value
    if _filled(st, "primary_contact") and isinstance(contact, str) and CEO.search(contact) and "," in contact:
        return contact.split(",")[0].strip(), "Primary contact", "Taken from the primary contact's title."
    return None, "Officers / management rows", "No one was given the title CEO."


def _agent(st, schema):
    fs = st.fields["registered_agent"]
    named = _filled(st, "registered_agent") and fs.value == ["I will name a registered agent"] and fs.detail
    if not named:
        chosen = value_text(schema.by_id["registered_agent"], fs) or "not decided"
        return None, f"The client's answer was “{chosen}”."
    return fs.detail.strip(), ""


AGENT = re.compile(r"^(.*?),\s*(\d.*)$", re.S)     # "Name, Inc., 12 Main St, ..." -> name / address starting at the street number


def _registered_agent_name(st, schema):
    detail, why = _agent(st, schema)
    if detail is None:
        return None, "Registered agent", why
    m = AGENT.match(detail)
    if not m:
        return detail, "Registered agent", "Name and address could not be told apart; check this value."
    return m.group(1).strip(), "Registered agent", "Split from “name, address” at the street number."


def _registered_office_address(st, schema):
    detail, why = _agent(st, schema)
    if detail is None:
        return None, "Registered agent", why
    m = AGENT.match(detail)
    if not m:
        return None, "Registered agent", "No address could be separated from the agent's name."
    return m.group(2).strip(), "Registered agent", "Split from “name, address” at the street number."


def _principal_office(st, schema):
    for fid in ("principal_office", "company_address"):
        if _filled(st, fid) and isinstance(st.fields[fid].value, str):
            note = "" if fid == "principal_office" else "No principal office was given; the company address is used."
            return st.fields[fid].value.splitlines()[0], schema.by_id[fid].label, note
    return None, "Principal office address", "Not answered."


def _fiscal_year_end(st, schema):
    text = st.fields["fiscal_year"].value
    if _filled(st, "fiscal_year") and isinstance(text, str) and re.search(r"calendar year", text, re.I):
        return "December 31", "Fiscal year / accounting", "The client said “calendar year”."
    return None, "Fiscal year / accounting", "No fiscal year end could be read from the answer."


RULES = {
    "member_names": _member_names, "member_addresses": _member_addresses,
    "member_1": _member_n(1), "member_2": _member_n(2), "manager_1": _manager_n(1), "manager_2": _manager_n(2),
    "ceo_name": _ceo_name, "registered_agent_name": _registered_agent_name,
    "registered_office_address": _registered_office_address, "principal_office": _principal_office,
    "fiscal_year_end": _fiscal_year_end,
}


# ---------------- the plan ----------------

def _from_field(st: IntakeState, schema: Schema, fid: str):
    f, fs = schema.by_id[fid], st.fields[fid]
    if fs.status != "filled":
        why = {"na": "Does not apply to this client.", "missing": "Not answered.", "skipped": "Not answered.",
               "undecided": "The client is undecided.", "attorney": "Left for the attorney.",
               "vague": "The answer is incomplete."}[fs.status]
        return None, f.label, why
    return value_text(f, fs), f.label, ""


def fill_plan(st: IntakeState, schema: Schema) -> list[dict]:
    """For every form: each blank, the value that goes in (or None), its source and a note for the attorney."""
    plan = []
    for form in load_forms():
        rows = []
        for blank, spec in form["blanks"].items():
            if "none" in spec:
                value, source, note = None, "", spec["none"]
            elif "rule" in spec:
                value, source, note = RULES[spec["rule"]](st, schema)
            else:
                value, source, note = _from_field(st, schema, spec["source"])
            if value and len(value.split()) > LONG:
                note = (note + " " if note else "") + "The answer is a full sentence; tidy it before use."
            elif value and TENTATIVE.search(value):
                note = (note + " " if note else "") + "The answer sounds tentative; confirm it."
            rows.append({"blank": blank, "value": value or None, "filled": bool(value), "source": source,
                         "note": " ".join(x for x in (note, spec.get("review", "")) if x)})
        plan.append({"id": form["id"], "title": form["title"], "template": form["template"],
                     "review": form.get("review", ""), "blanks": rows,
                     "filled": sum(r["filled"] for r in rows), "total": len(rows),
                     "template_found": (TEMPLATES / form["template"]).exists()})
    return plan


# ---------------- writing into the Word template ----------------

def _replace_in_paragraph(par, values: dict[str, str]) -> int:
    """Replace blanks even when Word has split one across several runs; the first run's formatting is kept."""
    done = 0
    while True:
        runs = par.runs
        text = "".join(r.text for r in runs)
        hit = min(((text.find(b), b) for b in values if b in text), default=None)
        if hit is None:
            return done
        start, blank = hit
        end, pos, first = start + len(blank), 0, True
        for r in runs:
            a, b = pos, pos + len(r.text)
            pos = b
            if b <= start or a >= end:
                continue
            keep_before, keep_after = r.text[:max(start - a, 0)], r.text[max(end - a, 0):]
            r.text = keep_before + (values[blank] if first else "") + keep_after
            first = False
        done += 1


def _paragraphs(doc):
    """Every paragraph in the body, tables, headers, footers and text boxes (the firm's footers use text boxes)."""
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph
    roots, seen = [doc.element.body], set()
    for s in doc.sections:
        for part in (s.header, s.footer, s.first_page_header, s.first_page_footer, s.even_page_header, s.even_page_footer):
            if not part.is_linked_to_previous and id(part._element) not in seen:
                seen.add(id(part._element))
                roots.append(part._element)
    for root in roots:
        for p in root.iter(qn("w:p")):
            yield Paragraph(p, None)


def fill_docx(template: bytes, values: dict[str, str]) -> tuple[bytes, dict[str, int]]:
    """Returns the filled document and how many times each blank was replaced."""
    from docx import Document
    doc = Document(io.BytesIO(template))
    counts = {b: 0 for b in values}
    for par in _paragraphs(doc):
        text = "".join(r.text for r in par.runs)
        for b in values:
            counts[b] += text.count(b)
        _replace_in_paragraph(par, values)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue(), counts


def render_form(form_id: str, st: IntakeState, schema: Schema) -> tuple[bytes, str]:
    """The filled .docx for one form and a file name for it."""
    form = next((f for f in fill_plan(st, schema) if f["id"] == form_id), None)
    if form is None:
        raise KeyError(form_id)
    path = TEMPLATES / form["template"]
    if not path.exists():
        raise TemplateMissing(f"Template not found: templates/{form['template']}. See templates/README.md.")
    values = {r["blank"]: r["value"] for r in form["blanks"] if r["filled"]}
    data, _ = fill_docx(path.read_bytes(), values)
    return data, f"{form['title']} - DRAFT.docx"
