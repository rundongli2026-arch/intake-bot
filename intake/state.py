"""The field table: the source of truth for one intake session.

Each field keeps its value, status, where the value came from, the original wording and
how many times it has been asked.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# missing:   no value                       filled:    has a definite value
# vague:     has a value but it is unclear  undecided: the client said it is not decided yet
# na:        not applicable (condition not met)
# attorney:  handed to the attorney (undecided, or asked the maximum number of times)
# skipped:   an ask-once field was asked and the client gave no answer
Status = Literal["missing", "filled", "vague", "undecided", "na", "attorney", "skipped"]


class FieldState(BaseModel):
    id: str
    value: Any = None
    status: Status = "missing"
    source: str | None = None        # e.g. "form:B01", "chat:turn3", "rule-heuristic"
    evidence: str | None = None      # the original wording
    note: str | None = None          # explanation added by the rules
    attempts: int = 0                # how many times the field has been asked
    prev_status: str | None = None   # status before it became "na", restored if it applies again
    reasked: bool = False            # the one free re-ask in plain words has been used
    history: list[dict] = Field(default_factory=list)


class Message(BaseModel):
    role: Literal["assistant", "user"]
    content: str


class IntakeState(BaseModel):
    form_name: str = ""
    form_answers: dict[str, dict] = Field(default_factory=dict)  # the parsed form, by question id
    fields: dict[str, FieldState] = Field(default_factory=dict)
    messages: list[Message] = Field(default_factory=list)
    attorney_items: list[str] = Field(default_factory=list)       # client questions and items handed to the attorney
    asked: list[str] = Field(default_factory=list)                # the field asked in the last turn
    turn: int = 0
    done: bool = False
    undo: dict | None = None    # snapshot taken before the last reply was recorded, used by "go back":
                                # {"field_id", "field_state", "attorney_items"}
