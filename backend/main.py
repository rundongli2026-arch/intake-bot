"""FastAPI backend. Sessions are saved to sessions/*.json, so a page refresh or restart keeps them.

Run: python -m uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import json
import secrets
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

from intake import engine, llm
from intake.export import export_dict
from intake.forms import TemplateMissing, fill_plan, render_form
from intake.report import build_report, render_docx, render_markdown
from intake.rules import classify_reply_meta, current_view, progress
from intake.schema import load_schema
from intake.state import FieldState, IntakeState

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"
SESSIONS_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Intake assistant API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
schema = load_schema()
_lock = threading.Lock()


# ---------------- persistence ----------------

def _path(sid: str) -> Path:
    if not sid.isalnum():
        raise HTTPException(404, "Session not found")
    return SESSIONS_DIR / f"{sid}.json"


def _load(sid: str) -> IntakeState:
    p = _path(sid)
    if not p.exists():
        raise HTTPException(404, "Session not found")
    st = IntakeState.model_validate_json(p.read_text(encoding="utf-8"))
    for f in schema.fields:                       # a question added to the list after the session started
        st.fields.setdefault(f.id, FieldState(id=f.id))
    return st


def _save(sid: str, st: IntakeState) -> None:
    _path(sid).write_text(st.model_dump_json(indent=1), encoding="utf-8")


def _view(sid: str, st: IntakeState, warnings: list[str] | None = None) -> dict:
    return {
        "id": sid, "done": st.done, "turn": st.turn,
        "messages": [m.model_dump() for m in st.messages],
        "current": current_view(st, schema),      # the open question and how to draw it
        "progress": progress(st, schema),
        "attorney_items": st.attorney_items,
        "warnings": warnings or [],
    }


# ---------------- endpoints ----------------

@app.get("/api/health")
def health():
    try:
        llm.load_api_key()
        return {"ok": True, "model": llm.MODEL}
    except llm.LLMError as e:
        return {"ok": False, "error": str(e), "model": None}


@app.post("/api/sessions")
def create_session():
    st = engine.start(schema)
    sid = secrets.token_hex(6)
    _save(sid, st)
    return _view(sid, st)


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    return _view(sid, _load(sid))


class ReplyReq(BaseModel):
    text: str = ""                 # a typed reply
    answer: dict | None = None     # an answer given with buttons, rows or a checklist (see rules.record_answer)
    use_llm: bool = True


@app.post("/api/sessions/{sid}/reply")
def reply(sid: str, req: ReplyReq):
    text = req.text.strip()
    if not text and req.answer is None:
        raise HTTPException(400, "Empty message")
    with _lock:
        st = _load(sid)
        if st.done and (req.answer is not None or classify_reply_meta(text) != "go_back"):
            raise HTTPException(409, "Intake already complete")
        try:
            warnings = engine.handle(st, schema, text, req.use_llm, answer=req.answer)
        except ValueError as e:
            raise HTTPException(400, str(e))
        _save(sid, st)
    return _view(sid, st, warnings)


@app.get("/api/sessions/{sid}/export.json")
def export_json(sid: str):
    st = _load(sid)
    body = json.dumps(export_dict(st, schema), ensure_ascii=False, indent=2)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="intake_{sid}.json"'})


@app.get("/api/sessions/{sid}/report.md")
def report_md(sid: str):
    md = render_markdown(build_report(export_dict(_load(sid), schema)))
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="intake_report_{sid}.md"'})


@app.get("/api/sessions/{sid}/report.docx")
def report_docx(sid: str):
    data = render_docx(build_report(export_dict(_load(sid), schema)))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="intake_report_{sid}.docx"'})


@app.get("/api/sessions/{sid}/documents")
def documents(sid: str):
    """What would go into each blank of the firm's document templates, and why the rest stay blank."""
    return fill_plan(_load(sid), schema)


@app.get("/api/sessions/{sid}/documents/{form_id}.docx")
def document_docx(sid: str, form_id: str):
    try:
        data, name = render_form(form_id, _load(sid), schema)
    except KeyError:
        raise HTTPException(404, "Unknown document")
    except TemplateMissing as e:
        raise HTTPException(404, str(e))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
