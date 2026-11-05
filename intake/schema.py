"""读取 config/field_schema.yaml。字段定义和判定短语只放在 YAML 里，代码不写死。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_SCHEMA = Path(__file__).resolve().parent.parent / "config" / "field_schema.yaml"
TIER_ORDER = {"required": 0, "conditional": 1, "once": 2}
TIERS = ("required", "conditional", "once", "derived", "off", "record")


@dataclass
class FieldDef:
    id: str
    section: int
    label: str
    tier: str
    type: str = "text"
    options: list[str] = field(default_factory=list)
    source: list[str] = field(default_factory=list)
    origin: str = "questionnaire"
    applies_if: dict | None = None
    description: str = ""
    question: str = ""
    covered_hint: bool = False      # 追问时附"已在表里写过就直接说"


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
    def active(self) -> list[FieldDef]:
        """本阶段启用的字段（不含 off）。"""
        return [f for f in self.fields if f.tier != "off"]

    @property
    def askable(self) -> list[FieldDef]:
        return [f for f in self.fields if f.tier in TIER_ORDER]


def _phrase_re(phrases: list[str]):
    if not phrases:
        return None
    alts = [r"\b" + re.escape(p).replace(r"\ ", r"\s+") + r"\b" for p in phrases]
    return re.compile("|".join(alts), re.I)


def load_schema(path: str | Path = DEFAULT_SCHEMA) -> Schema:
    raw: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    fields = []
    for f in raw["fields"]:
        src = f.get("source") or []
        if isinstance(src, str):
            src = [src]
        origin = f.get("origin") or ("derived" if f["tier"] == "derived" else "questionnaire")
        fields.append(FieldDef(
            id=f["id"], section=f["section"], label=f["label"], tier=f["tier"],
            type=f.get("type", "text"), options=[str(o) for o in f.get("options", [])],
            source=src, origin=origin, applies_if=f.get("applies_if"),
            description=f.get("description", ""), question=f.get("question", ""),
            covered_hint=bool(f.get("covered_hint", False)),
        ))
    ids = [f.id for f in fields]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate field ids in schema")
    for f in fields:
        if f.applies_if and f.applies_if["field"] not in ids:
            raise ValueError(f"{f.id}: applies_if refers to unknown field {f.applies_if['field']}")
        if f.tier not in TIERS:
            raise ValueError(f"{f.id}: unknown tier {f.tier}")
    return Schema(fields=fields, sections=raw["sections"], max_attempts=raw.get("max_attempts", 2),
                  undecided_phrases=[str(x) for x in raw.get("undecided_phrases", [])],
                  advice_phrases=[str(x) for x in raw.get("advice_phrases", [])])
