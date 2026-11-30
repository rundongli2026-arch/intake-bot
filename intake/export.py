"""Export JSON: the field table, items for the attorney and the transcript. Never contains the API key."""
from __future__ import annotations

from datetime import datetime, timezone

from .forms import fill_plan
from .rules import applies, gaps, value_text
from .schema import Schema
from .state import IntakeState


def export_dict(st: IntakeState, schema: Schema) -> dict:
    return {
        "disclaimer": "Demo only - not legal advice. Values are client-provided and NOT verified by an attorney.",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "complete": st.done,
        "fields": [
            {
                "id": f.id, "label": f.label, "section": schema.section_by_id[f.section]["title"],
                "tier": f.tier, "origin": f.origin, "applicable": applies(f, st, schema) if f.tier != "derived" else None,
                "kind": f.kind, "form_question": f.source, "applies_if": f.applies_if,
                **st.fields[f.id].model_dump(exclude={"id"}),
                "value_text": value_text(f, st.fields[f.id]),
            }
            for f in schema.fields
        ],
        "open_items": [f.id for f in gaps(st, schema)],
        "attorney_items": st.attorney_items,
        "documents": fill_plan(st, schema),
        "transcript": [m.model_dump() for m in st.messages],
    }
