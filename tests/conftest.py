import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def schema():
    from intake.schema import load_schema
    return load_schema()


def auto_answer(st, schema, overrides=None):
    """Answer the open question with a value that carries the question id, so it can be found in the report."""
    from intake import engine
    from intake.rules import current_view
    cur = current_view(st, schema)
    fid = cur["id"]
    ans = (overrides or {}).get(fid)
    if ans is None:
        if cur["kind"] == "choice":
            option = cur["options"][0]
            ans = {"option": option, "note": f"note-{fid}"}
            if option in cur["detail_if"]:
                ans["detail"] = f"detail-{fid}"
        elif cur["kind"] == "rows":
            ans = {"rows": [{c["key"]: f"{c['key']}-{fid}-{i}" for c in cur["columns"]} for i in (1, 2)]}
        elif cur["kind"] == "checklist":
            ans = {"checked": [{"item": cur["items"][0], "note": f"note-{fid}"}]}
        else:
            ans = f"text-{fid}"
    if isinstance(ans, str):
        engine.handle(st, schema, ans, use_llm=False)
    else:
        engine.handle(st, schema, answer=ans)
    return fid


def run_all(schema, overrides=None, limit=200):
    from intake import engine
    st = engine.start(schema)
    asked = []
    while not st.done and len(asked) < limit:
        asked.append(auto_answer(st, schema, overrides))
    return st, asked
