"""FastAPI 后端。会话保存在 sessions/*.json，刷新页面或重启后可恢复。

运行：python -m uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import json
import secrets
import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

from intake import engine, llm
from intake.export import export_dict
from intake.parser import ParseError, parse_docx
from intake.report import build_report, render_docx, render_markdown
from intake.rules import add_missing_fields, applies, classify_reply_meta, gaps, progress
from intake.schema import load_schema
from intake.state import IntakeState

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"
SAMPLE_DIRS = [ROOT / "samples", ROOT.parent / "客户填写示例"]
SESSIONS_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Intake follow-up API")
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
    add_missing_fields(st, schema)
    return st


def _save(sid: str, st: IntakeState) -> None:
    _path(sid).write_text(st.model_dump_json(indent=1), encoding="utf-8")


def _samples() -> list[Path]:
    found: dict[str, Path] = {}
    for d in SAMPLE_DIRS:
        if d.exists():
            for p in sorted(d.glob("*.docx")):
                found.setdefault(p.name, p)   # 同名文件只列一次，samples/ 优先
    return list(found.values())


# ---------------- view model ----------------

def _view(sid: str, st: IntakeState, warnings: list[str] | None = None, changed: list[str] | None = None) -> dict:
    sections = []
    for sec in schema.sections:
        rows = []
        for f in schema.fields:
            if f.section != sec["id"] or f.tier in ("derived", "off", "record"):
                continue
            fs = st.fields[f.id]
            rows.append({"id": f.id, "label": f.label, "tier": f.tier, "status": fs.status,
                         "value": fs.value, "source": fs.source, "evidence": fs.evidence,
                         "note": fs.note, "attempts": fs.attempts, "origin": f.origin})
        applicable = [r for r in rows if r["status"] != "na"]
        done = sum(r["status"] in ("filled", "attorney", "skipped") or
                   (r["tier"] == "once" and r["status"] in ("vague", "undecided")) for r in applicable)
        sections.append({"id": sec["id"], "title": sec["title"], "fields": rows,
                         "applicable": len(applicable), "done": done})
    return {
        "id": sid, "form_name": st.form_name, "done": st.done, "turn": st.turn,
        "messages": [m.model_dump() for m in st.messages],
        "asked": st.asked, "progress": progress(st, schema), "sections": sections,
        "attorney_items": st.attorney_items,
        "derived": {f.id: st.fields[f.id].value for f in schema.fields if f.tier == "derived"},
        "form_labels": {k: v.get("full_label") or v["label"] for k, v in st.form_answers.items()},
        "open_ids": [f.id for f in gaps(st, schema)],
        "log": st.log, "warnings": warnings or [], "changed": changed or [],
    }


# ---------------- endpoints ----------------

@app.get("/api/health")
def health():
    try:
        llm.load_api_key()
        model = llm.active_model()
        return {"ok": True, "model": model, "preferred": llm.MODEL}
    except llm.LLMError as e:
        return {"ok": False, "error": str(e), "model": None}


@app.get("/api/samples")
def samples():
    return [{"name": p.name} for p in _samples()]


class CreateReq(BaseModel):
    sample: str | None = None
    use_llm: bool = True


def _create(data: bytes, name: str, use_llm: bool) -> dict:
    try:
        parsed = parse_docx(data)
    except ParseError as e:
        raise HTTPException(400, str(e))
    st, warnings = engine.start(parsed, name, schema, use_llm)
    sid = secrets.token_hex(6)
    _save(sid, st)
    return _view(sid, st, warnings)


@app.post("/api/sessions")
def create_session(req: CreateReq):
    p = next((p for p in _samples() if p.name == req.sample), None)
    if p is None:
        raise HTTPException(404, "Sample not found")
    return _create(p.read_bytes(), p.name, req.use_llm)


@app.post("/api/sessions/upload")
async def create_session_upload(file: UploadFile = File(...), use_llm: bool = True):
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(400, "Please upload a .docx file.")
    return _create(await file.read(), file.filename, use_llm)


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    return _view(sid, _load(sid))


class ReplyReq(BaseModel):
    text: str
    use_llm: bool = True


@app.post("/api/sessions/{sid}/reply")
def reply(sid: str, req: ReplyReq):
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "Empty message")
    with _lock:
        st = _load(sid)
        if st.done and classify_reply_meta(text) != "go_back":
            raise HTTPException(409, "Intake already complete")
        before = {k: (v.value, v.status) for k, v in st.fields.items()}
        warnings = engine.handle(st, schema, text, req.use_llm)
        changed = [k for k, v in st.fields.items() if (v.value, v.status) != before[k]
                   and schema.by_id[k].tier != "derived"]
        _save(sid, st)
    return _view(sid, st, warnings, changed)


@app.get("/api/sessions/{sid}/export.json")
def export_json(sid: str):
    st = _load(sid)
    body = json.dumps(export_dict(st, schema), ensure_ascii=False, indent=2)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="intake_{sid}.json"'})


@app.get("/api/sessions/{sid}/report.json")
def report_json(sid: str):
    return build_report(export_dict(_load(sid), schema))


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
