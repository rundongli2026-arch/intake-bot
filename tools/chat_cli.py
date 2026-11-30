#!/usr/bin/env python3
"""Run an intake chat from the command line, one turn per call (handy for testing and scripted demos).

    python tools/chat_cli.py start  SESSION.json
    python tools/chat_cli.py show   SESSION.json
    python tools/chat_cli.py say    SESSION.json "typed reply"
    python tools/chat_cli.py answer SESSION.json '{"option": "Yes", "detail": "...", "note": "..."}'
    python tools/chat_cli.py report SESSION.json REPORT.md

Answer shapes: {"option": ..., "detail"?: ...} for buttons, {"rows": [{column key: value}]} for row questions,
{"checked": [{"item": ..., "note"?: ...}]} for the checklist, {"undecided": true}, {"attorney": true};
any of them may carry "note". Add --llm to label typed replies with the model (needs api.txt); default is rules only.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from intake import engine                                    # noqa: E402
from intake.export import export_dict                        # noqa: E402
from intake.report import build_report, render_markdown      # noqa: E402
from intake.rules import current_view, progress              # noqa: E402
from intake.schema import load_schema                        # noqa: E402
from intake.state import IntakeState                         # noqa: E402


def show(st, schema, last=1):
    for m in st.messages[-last:]:
        print(f"[{m.role}] {m.content}\n")
    cur = current_view(st, schema)
    if cur:
        keep = {k: v for k, v in cur.items() if v not in ("", [], None) and k not in ("question",)}
        print("CURRENT QUESTION:", json.dumps(keep, ensure_ascii=False, indent=1))
    print("PROGRESS:", progress(st, schema), "| DONE:", st.done)


def main():
    args = [a for a in sys.argv[1:] if a != "--llm"]
    use_llm = "--llm" in sys.argv
    cmd, path = args[0], Path(args[1])
    schema = load_schema()
    if cmd == "start":
        st = engine.start(schema)
    else:
        st = IntakeState.model_validate_json(path.read_text(encoding="utf-8"))
    if cmd == "say":
        for w in engine.handle(st, schema, args[2], use_llm):
            print("WARNING:", w)
    elif cmd == "answer":
        engine.handle(st, schema, answer=json.loads(args[2]))
    elif cmd == "report":
        Path(args[2]).write_text(render_markdown(build_report(export_dict(st, schema))), encoding="utf-8")
        print("report written to", args[2])
        return
    if cmd != "show":
        path.write_text(st.model_dump_json(indent=1), encoding="utf-8")
    show(st, schema, last=1 if cmd != "show" else 2)


if __name__ == "__main__":
    main()
