"""字段表（Source of Truth）。每个字段保存值、状态、来源、原文证据和追问次数。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# missing: 没有值          filled: 有明确值
# vague: 有值但不够明确      undecided: 客户明确说还没决定
# na: 条件不满足、不适用     attorney: 交律师（未定或问满次数）
# skipped: 问一次字段已问过、客户没回答
Status = Literal["missing", "filled", "vague", "undecided", "na", "attorney", "skipped"]


class FieldState(BaseModel):
    id: str
    value: Any = None
    status: Status = "missing"
    source: str | None = None        # 例如 "form:B01"、"chat:turn3"、"llm-review"
    evidence: str | None = None      # 原文摘录
    note: str | None = None          # 规则或 LLM 给出的说明
    attempts: int = 0                # 已追问次数
    prev_status: str | None = None   # 变为不适用前的状态，恢复适用时还原
    reasked: bool = False            # 客户没听懂时已免费重问过一次
    history: list[dict] = Field(default_factory=list)


class Message(BaseModel):
    role: Literal["assistant", "user"]
    content: str


class IntakeState(BaseModel):
    form_name: str = ""
    form_answers: dict[str, dict] = Field(default_factory=dict)  # 解析出的原始问卷
    fields: dict[str, FieldState] = Field(default_factory=dict)
    messages: list[Message] = Field(default_factory=list)
    attorney_items: list[str] = Field(default_factory=list)       # 客户的法律问题、交律师事项
    asked: list[str] = Field(default_factory=list)                # 上一轮问的字段
    turn: int = 0
    done: bool = False
    log: list[str] = Field(default_factory=list)                  # 被拒绝的更新等调试信息
    undo: dict | None = None    # 上一轮回答前的快照：{"field_id", "field_state", "attorney_items"}，用于"回到上一题"
