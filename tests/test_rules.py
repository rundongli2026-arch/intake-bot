from conftest import auto_answer, run_all

from intake import engine
from intake.rules import classify_reply_rules, current_view, gaps, refresh


def _go_to(st, schema, fid, overrides=None):
    while st.asked[0] != fid:
        auto_answer(st, schema, overrides)


def test_schema(schema):
    assert sum(f.tier == "required" for f in schema.fields) == 9
    assert sum(f.origin == "attorney" for f in schema.fields) == 11
    forms = {f.source for f in schema.fields if f.source}
    assert len(forms) == 53                                    # every question on the firm's form is still there
    assert schema.undecided_re.search("We have NO  preference") and not schema.undecided_re.search("not yet formed")


def test_starts_empty_and_follows_the_list_order(schema):
    st = engine.start(schema)
    assert st.asked == ["company_org_name"] and len(st.messages) == 1
    st, asked = run_all(schema)
    order = [f.id for f in schema.askable]
    assert asked == sorted(asked, key=order.index) and st.done
    assert "managers" not in asked and "member_managers" in asked          # first option is member-managed
    assert "formation_date" in asked and "target_formation_date" not in asked


def test_buttons_do_not_need_the_model(schema, monkeypatch):
    from intake import llm
    monkeypatch.setattr(llm, "classify_reply", lambda *a: (_ for _ in ()).throw(AssertionError("model called")))
    st = engine.start(schema)
    _go_to(st, schema, "website")
    engine.handle(st, schema, answer={"option": "Yes", "detail": "example.com", "note": "launching soon"}, use_llm=True)
    fs = st.fields["website"]
    assert (fs.value, fs.detail, fs.client_note, fs.status) == (["Yes"], "example.com", "launching soon", "filled")
    assert st.messages[-2].content == "Yes — example.com\nNote: launching soon"


def test_typed_reply_to_a_button_question(schema):
    st = engine.start(schema)
    _go_to(st, schema, "already_formed")
    engine.handle(st, schema, "no", use_llm=False)
    assert st.fields["already_formed"].value == ["No"] and st.asked == ["target_formation_date"]
    _go_to(st, schema, "registered_agent")
    engine.handle(st, schema, "the firm can arrange it", use_llm=False)
    assert st.fields["registered_agent"].value == ["Please have the firm arrange one"]


def test_required_unsure_is_asked_once_more_then_goes_to_attorney(schema):
    st = engine.start(schema)
    _go_to(st, schema, "formation_state")
    engine.handle(st, schema, "Massachusetts or Delaware, no preference", use_llm=False)
    assert st.asked == ["formation_state"] and "let me ask once more" in st.messages[-1].content
    engine.handle(st, schema, answer={"undecided": True})
    assert st.fields["formation_state"].status == "attorney" and st.asked == ["already_formed"]
    assert any(x.startswith("State of formation: still open after 2 asks") for x in st.attorney_items)


def test_leave_for_attorney_is_not_asked_again(schema):
    st = engine.start(schema)
    _go_to(st, schema, "formation_state")
    engine.handle(st, schema, "Please leave it for the attorney", use_llm=False)
    assert st.fields["formation_state"].status == "attorney" and st.asked == ["already_formed"]


def test_ask_once_question_accepts_unsure(schema):
    st = engine.start(schema)
    engine.handle(st, schema, answer={"undecided": True})
    assert st.fields["company_org_name"].status == "undecided" and st.asked == ["primary_contact"]
    _go_to(st, schema, "ein_needed")
    engine.handle(st, schema, answer={"option": "Unknown"})
    assert st.fields["ein_needed"].status == "undecided" and st.fields["ein_responsible_party"].status == "na"


def test_advice_question_is_not_answered_and_not_counted(schema):
    st = engine.start(schema)
    _go_to(st, schema, "formation_state")
    engine.handle(st, schema, "Which is better for raising money?", use_llm=False)
    assert st.asked == ["formation_state"] and st.fields["formation_state"].attempts == 1
    assert "can't give legal" in st.messages[-1].content
    assert any("Which is better" in x for x in st.attorney_items)


def test_note_asking_for_advice_goes_to_attorney(schema):
    st = engine.start(schema)
    _go_to(st, schema, "tax_classification")
    engine.handle(st, schema, answer={"option": "Partnership", "note": "Please advise if this hurts us later."})
    assert any(x.startswith("Client note (Expected tax classification)") for x in st.attorney_items)


def test_conditions_and_member_count(schema):
    one = [{"name": "Ana", "ownership": "100%"}]
    st, asked = run_all(schema, {"members": {"rows": one}, "management_structure": {"option": "Manager-managed"}})
    assert st.fields["member_count"].value == 1
    assert not any(schema.by_id[i].section in (5, 6) for i in asked)       # single member: both sections skipped
    assert "managers" in asked and "member_managers" not in asked
    assert "fiscal_year" in asked


def test_rows_missing_a_required_box_are_asked_again(schema):
    st = engine.start(schema)
    _go_to(st, schema, "members")
    engine.handle(st, schema, answer={"rows": [{"name": "Ana", "ownership": "60%"}, {"name": "Ben"}]})
    assert st.fields["members"].status == "vague" and st.asked == ["members"]
    assert "ownership percentage or units for every row" in st.messages[-1].content
    engine.handle(st, schema, answer={"rows": [{"name": "Ana", "ownership": "60%"}, {"name": "Ben", "ownership": "30%"}]})
    assert st.fields["member_count"].value == 2
    assert any("add up to 90%" in x for x in st.attorney_items)


def test_same_as_above_and_name_buttons(schema):
    st = engine.start(schema)
    engine.handle(st, schema, "Acme Robotics", use_llm=False)
    _go_to(st, schema, "company_name")
    assert current_view(st, schema)["suggestion"] == "Acme Robotics"
    _go_to(st, schema, "day_to_day_control")
    assert current_view(st, schema)["pick"] == ["name-member_managers-1", "name-member_managers-2"]


def test_go_back_restores_the_previous_answer(schema):
    st = engine.start(schema)
    _go_to(st, schema, "already_formed")
    engine.handle(st, schema, answer={"option": "Yes"})
    assert st.asked == ["formation_date"]
    engine.handle(st, schema, "go back", use_llm=False)
    assert st.asked == ["already_formed"] and st.fields["already_formed"].status == "missing"
    engine.handle(st, schema, answer={"option": "No"})
    assert st.asked == ["target_formation_date"] and st.fields["formation_date"].status == "na"


def test_reply_labels_by_rules(schema):
    assert classify_reply_rules("go back to the last question", schema) == "go_back"
    assert classify_reply_rules("Should we pick Delaware?", schema) == "legal_question"
    assert classify_reply_rules("not sure yet", schema) == "undecided"
    assert classify_reply_rules("ok", schema) == "no_content"
    assert classify_reply_rules("Yes", schema) == "answered"
    assert classify_reply_rules("12 Oak Street, Boston", schema) == "answered"


def test_done_means_nothing_left(schema):
    st, _ = run_all(schema)
    refresh(st, schema)
    assert st.done and gaps(st, schema) == []
