"""The field table: the source of truth for one intake session.

Each field keeps its answer, status, where the answer came from, the client's own words and
how many times the question has been asked.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# missing:   not answered yet               filled:    has a definite answer
# vague:     answered but something is unclear or incomplete
# undecided: the client said it is not decided yet
# na:        not applicable (condition not met)
# attorney:  handed to the attorney (left to the attorney, or asked the maximum number of times)
# skipped:   an ask-once question was asked and the client gave no answer
Status = Literal["missing", "filled", "vague", "undecided", "na", "attorney", "skipped"]


class FieldState(BaseModel):
    id: str
    value: Any = None                # text, [option], [row dicts] or [{item, note}]
    detail: str | None = None        # the detail box of a button question
    client_note: str | None = None   # the optional note the client added
    status: Status = "missing"
    source: str | None = None        # "chat:turn3" (typed), "button:turn3" (clicked), "rule" (worked out)
    evidence: str | None = None      # the client's own words for a typed answer
    note: str | None = None          # explanation added by the rules
    attempts: int = 0                # how many times the question has been asked
    prev_status: str | None = None   # status before it became "na", restored if it applies again
    reasked: bool = False            # the one free re-ask in plain words has been used
    history: list[dict] = Field(default_factory=list)


class Message(BaseModel):
    role: Literal["assistant", "user"]
    content: str


class IntakeState(BaseModel):
    fields: dict[str, FieldState] = Field(default_factory=dict)
    messages: list[Message] = Field(default_factory=list)
    attorney_items: list[str] = Field(default_factory=list)   # client questions and items handed to the attorney
    asked: list[str] = Field(default_factory=list)            # the question asked in the last turn
    last_section: int | None = None                           # section of the last question asked
    turn: int = 0
    done: bool = False
    undo: dict | None = None    # snapshot taken before the last reply was recorded, used by "go back":
                                # {"field_id", "field_state", "attorney_items"}
