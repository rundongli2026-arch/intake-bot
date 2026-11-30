"""Loads config/field_schema.yaml. Question definitions and trigger phrases live only in the YAML."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_SCHEMA = Path(__file__).resolve().parent.parent / "config" / "field_schema.yaml"
ASKED_TIERS = ("required", "conditional", "once")
TIERS = ASKED_TIERS + ("derived", "record")
KINDS = ("text", "longtext", "choice", "rows", "checklist")
UNDECIDED_OPTIONS = ("to be discussed", "unknown")


@dataclass
class FieldDef:
    id: str
    section: int
    label: str
    tier: str
    kind: str = "text"
    options: list[str] = field(default_factory=list)
    detail_if: list[str] = field(default_factory=list)   # options that open a detail box
    detail_label: str = ""
    columns: list[dict] = field(default_factory=list)    # rows: [{key, label, required}]
    items: list[str] = field(default_factory=list)       # checklist
    prefill_from: list[str] = field(default_factory=list)
    pick_from: list[str] = field(default_factory=list)
    source: str = ""                                     # question id on the firm's form
    origin: str = "questionnaire"
    applies_if: dict | None = None
    question: str = ""
    placeholder: str = ""


@dataclass
class Schema:
    fields: list[FieldDef]
    sections: list[dict]
    max_attempts: int = 2
    undecided_phrases: list[str] = field(default_factory=list)
    advice_phrases: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.by_id = {f.id: f for f in self.fields}
        self.section_by_id = {s["id"]: s for s in self.sections}
        self.undecided_re = _phrase_re(self.undecided_phrases)
        self.advice_re = _phrase_re(self.advice_phrases)

    @property
    def askable(self) -> list[FieldDef]:
        """Questions put to the client, in the order they are asked."""
        return [f for f in self.fields if f.tier in ASKED_TIERS]


def _phrase_re(phrases: list[str]):
    if not phrases:
        return None
    alts = [r"\b" + re.escape(p).replace(r"\ ", r"\s+") + r"\b" for p in phrases]
    return re.compile("|".join(alts), re.I)


def load_schema(path: str | Path = DEFAULT_SCHEMA) -> Schema:
    raw: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    fields = [FieldDef(
        id=f["id"], section=f["section"], label=f["label"], tier=f["tier"], kind=f.get("kind", "text"),
        options=[str(o) for o in f.get("options", [])], detail_if=[str(o) for o in f.get("detail_if", [])],
        detail_label=f.get("detail_label", ""), columns=f.get("columns", []), items=f.get("items", []),
        prefill_from=f.get("prefill_from", []), pick_from=f.get("pick_from", []),
        source=f.get("source", ""), origin=f.get("origin", "questionnaire"), applies_if=f.get("applies_if"),
        question=f.get("question", ""), placeholder=f.get("placeholder", ""),
    ) for f in raw["fields"]]
    ids = [f.id for f in fields]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate field ids in schema")
    sections = {s["id"] for s in raw["sections"]}
    for f in fields:
        if f.tier not in TIERS:
            raise ValueError(f"{f.id}: unknown tier {f.tier}")
        if f.kind not in KINDS:
            raise ValueError(f"{f.id}: unknown kind {f.kind}")
        if f.section not in sections:
            raise ValueError(f"{f.id}: unknown section {f.section}")
        if f.tier in ASKED_TIERS and not f.question:
            raise ValueError(f"{f.id}: a question is required")
        if f.kind == "choice" and not f.options or f.kind == "rows" and not f.columns or f.kind == "checklist" and not f.items:
            raise ValueError(f"{f.id}: {f.kind} needs options / columns / items")
        if any(o not in f.options for o in f.detail_if):
            raise ValueError(f"{f.id}: detail_if must list options of this question")
        for ref in ([f.applies_if["field"]] if f.applies_if else []) + f.prefill_from + f.pick_from:
            if ref not in ids or ids.index(ref) >= ids.index(f.id) and ref != "member_count":
                raise ValueError(f"{f.id}: refers to {ref}, which must be an earlier field")
    return Schema(fields=fields, sections=raw["sections"], max_attempts=raw.get("max_attempts", 2),
                  undecided_phrases=[str(x) for x in raw.get("undecided_phrases", [])],
                  advice_phrases=[str(x) for x in raw.get("advice_phrases", [])])
