"""GPT 调用：只有一处——每轮给客户回复分类（选择题），不写任何给客户看的文字。

读入问卷不调用模型（判定全部是规则，见 rules.py）。
- classify_reply(): 客户回复 -> kind ∈ {answered, undecided, legal_question, off_topic} + target_field（枚举）。
API Key 只从 api.txt 读取，不写入日志、界面或导出文件。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import create_model

PREFERRED_MODELS = [os.environ.get("INTAKE_MODEL", "gpt-4o"), "gpt-4o-mini"]
MODEL = PREFERRED_MODELS[0]
APP_DIR = Path(__file__).resolve().parent.parent
KEY_PATHS = [APP_DIR / "api.txt", APP_DIR.parent / "api.txt"]


class LLMError(Exception):
    """给界面显示的友好错误（不含任何密钥内容）。"""


def load_api_key() -> str:
    for p in KEY_PATHS:
        if p.exists():
            for line in p.read_text(encoding="utf-8-sig").strip().splitlines():
                line = line.strip()
                if line.startswith("#"):
                    continue
                if line.startswith("OPENAI_API_KEY="):
                    line = line.split("=", 1)[1].strip().strip('"').strip("'")
                if line:
                    return line
            raise LLMError(f"api.txt was found at {p.parent.name}/api.txt but it is empty.")
    raise LLMError("api.txt was not found. Put your OpenAI key in api.txt in the intake-bot folder "
                   "or its parent folder (see api.example.txt).")


_client = None
_active_model: str | None = None


def get_client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=load_api_key(), timeout=60, max_retries=1)
    return _client


def active_model() -> str:
    global _active_model
    if _active_model is None:
        try:
            available = {m.id for m in get_client().models.list().data}
        except Exception as e:  # noqa: BLE001
            raise _friendly(e) from None
        _active_model = next((m for m in PREFERRED_MODELS if m in available), PREFERRED_MODELS[0])
    return _active_model


def _friendly(e: Exception) -> LLMError:
    import openai
    if isinstance(e, LLMError):
        return e
    if isinstance(e, openai.AuthenticationError):
        return LLMError("The OpenAI API rejected the key in api.txt (authentication failed).")
    if isinstance(e, openai.RateLimitError):
        return LLMError("OpenAI rate limit or quota reached. Check your account balance or try again shortly.")
    if isinstance(e, (openai.APIConnectionError, openai.APITimeoutError)):
        return LLMError("Could not reach the OpenAI API (network problem or timeout).")
    if isinstance(e, openai.APIStatusError):
        return LLMError(f"OpenAI API error (HTTP {e.status_code}).")
    return LLMError(f"Unexpected error while calling the model ({type(e).__name__}).")


def _parse(messages: list[dict], fmt):
    client = get_client()
    try:
        comp = client.chat.completions.parse(model=active_model(), messages=messages, response_format=fmt, temperature=0)
    except Exception as e:  # noqa: BLE001
        raise _friendly(e) from None
    msg = comp.choices[0].message
    if msg.parsed is None:
        raise LLMError("The model declined or returned an unreadable answer.")
    return msg.parsed


# ---------------- 每轮回复分类 ----------------

REPLY_SYSTEM = """Classify the client's reply to an intake question. Return two labels.
kind:
- answered: the reply gives information that answers (fully or partly) an intake field.
- undecided: the reply says the matter is not decided, unknown, or should be left to the attorney.
- legal_question: the reply mainly asks for legal, tax or business advice (which option to choose, what is better).
- off_topic: the reply gives no usable information for any field.
- go_back: the client wants to return to / change the answer to the PREVIOUS question.
- no_content: the client agrees or says they will answer, but gives no actual information ("yes", "decide it now", "I want to answer").
- covered: the client says they already answered this elsewhere in the questionnaire.
target_field: which field the reply actually answers. Usually the ASKED field. Choose another listed field ONLY if the reply
clearly addresses that other field instead (e.g. it names the registered agent while the question was about the office address).
Use "none" when kind is legal_question, off_topic, go_back, no_content or covered.
A reply that both answers and asks a question counts as "answered".

Examples (asked field in brackets):
[formation state] "Let's go with Massachusetts." -> answered, formation_state
[formation state] "Massachusetts. Is that the usual choice?" -> answered, formation_state
[formation state] "Which state is better for raising money?" -> legal_question, none
[registered agent] "Please have the firm arrange one." -> answered, registered_agent
[registered agent] "Not decided yet, leave it for the attorney." -> undecided, registered_agent
[management structure] "Manager-managed would be fine, but let the attorney decide." -> undecided, management_structure
[management structure] "Our office is at 12 Oak St, Boston MA." -> answered, principal_office (if listed), otherwise off_topic
[ownership] "Yes, 5% for the university, so 38/38/19/5. Is that right?" -> answered, ownership
[any] "what do you mean?" -> off_topic, none
[contributions] "decide it now" -> no_content, none
[buy-sell details] "i want to answer the last question" -> go_back, none
[loans] "I already covered that under capital calls." -> covered, none"""


def classify_reply(question: str, reply: str, asked_id: str, candidates: dict[str, str]) -> tuple[str, str]:
    """candidates: {field_id: label} 当前可记录的字段（被问的 + 未完成的）。返回 (kind, target_field)。"""
    ids = [asked_id] + [c for c in candidates if c != asked_id] + ["none"]
    Reply = create_model(
        "Reply",
        kind=(Literal["answered", "undecided", "legal_question", "off_topic", "go_back", "no_content", "covered"], ...),
        target_field=(Literal[tuple(ids)], ...),              # type: ignore[valid-type]
    )
    fields = "\n".join(f"- {fid}: {label}{'  (ASKED)' if fid == asked_id else ''}" for fid, label in candidates.items())
    user = f"FIELDS:\n{fields}\n\nQUESTION ASKED (field {asked_id}):\n{question}\n\nCLIENT'S REPLY:\n{reply}"
    res = _parse([{"role": "system", "content": REPLY_SYSTEM}, {"role": "user", "content": user}], Reply)
    return res.kind, res.target_field
