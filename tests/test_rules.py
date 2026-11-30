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
    assert st.asked == ["formation_state"] and "If you can settle it now" in st.messages[-1].content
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
    assert "fiscal_year" in asked and "partnership_representative" not in asked


def test_rows_missing_a_required_box_are_asked_again(schema):
    st = engine.start(schema)
    _go_to(st, schema, "members")
    engine.handle(st, schema, answer={"rows": [{"name": "Ana", "ownership": "60%"}, {"name": "Ben"}]})
    assert st.fields["members"].status == "vague" and st.asked == ["members"]
    assert "ownership percentage or units for Ben" in st.messages[-1].content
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


def test_no_idea_is_not_no(schema):
    st = engine.start(schema)
    _go_to(st, schema, "capital_calls")
    engine.handle(st, schema, "No idea what a capital call is to be honest", use_llm=False)
    assert st.fields["capital_calls"].value is None and st.asked == ["capital_calls"]            # asked again, nothing recorded
    engine.handle(st, schema, "No, we have not planned any", use_llm=False)
    assert st.fields["capital_calls"].value == ["No"]


def test_only_real_questions_go_to_the_attorney(schema):
    st = engine.start(schema)
    engine.handle(st, schema, "Tidewater Kelp", use_llm=False)
    engine.handle(st, schema, "Marisol Okafor. I guess CEO? We have no titles yet", use_llm=False)
    assert st.attorney_items == [] and "noted your question" not in st.messages[-1].content
    _go_to(st, schema, "regulatory_issues")
    engine.handle(st, schema, answer={"option": "Yes", "detail": "A state lease", "note": "Can the lease be moved to the company?"})
    assert st.attorney_items == ["Client question (Regulatory / licensing / compliance issues): Can the lease be moved to the company?"]
    assert st.messages[-1].content.startswith("I've noted your question for the attorney.")


def test_typed_same_as_above_uses_the_earlier_answer(schema):
    st = engine.start(schema)
    _go_to(st, schema, "company_address")
    engine.handle(st, schema, "48 Granite Point Road, Rockland, ME", use_llm=False)
    _go_to(st, schema, "principal_office")
    engine.handle(st, schema, "same as above", use_llm=False)
    assert st.fields["principal_office"].value == "48 Granite Point Road, Rockland, ME"


def test_closing_question_keeps_the_clients_questions(schema):
    st = engine.start(schema)
    _go_to(st, schema, "open_items")
    engine.handle(st, schema, "Yes. Should we put the loan in writing?", use_llm=False)
    fs = st.fields["open_items"]
    assert fs.status == "filled" and "loan in writing" in fs.value and st.asked == ["other_information"]
    assert any(x.startswith("Client asks for advice") for x in st.attorney_items)


def test_partly_unsure_answer_keeps_its_text(schema):
    st = engine.start(schema)
    _go_to(st, schema, "exit_events")
    engine.handle(st, schema, "If someone quits we buy them out. The divorce part I don't know.", use_llm=False)
    fs = st.fields["exit_events"]
    assert fs.status == "undecided" and fs.value.startswith("If someone quits")


def test_typed_text_on_a_button_question_is_never_guessed(schema):
    st = engine.start(schema)
    _go_to(st, schema, "cpa_consulted")
    engine.handle(st, schema, "kind of, a friend does our taxes", use_llm=False)
    fs = st.fields["cpa_consulted"]
    assert fs.value is None and fs.client_note.startswith("kind of") and st.asked == ["cpa_consulted"]
    assert "Please choose one of the options: Yes / No." in st.messages[-1].content
    engine.handle(st, schema, answer={"option": "Yes"})
    assert st.asked == ["cpa_details"]
    _go_to(st, schema, "loans")
    engine.handle(st, schema, "yeah my dad lent us 8000 dollars", use_llm=False)
    assert st.fields["loans"].value == ["Yes"] and st.fields["loans"].detail.startswith("yeah my dad")


def test_skip_none_and_empty_replies_do_not_loop(schema):
    st = engine.start(schema)
    _go_to(st, schema, "company_address")
    engine.handle(st, schema, "skip", use_llm=False)
    assert st.fields["company_address"].status == "skipped" and st.asked == ["website"]
    _go_to(st, schema, "alternate_names")
    engine.handle(st, schema, "none", use_llm=False)
    assert st.fields["alternate_names"].value == "none" and st.asked == ["principal_office"]
    engine.handle(st, schema, "ok", use_llm=False)                      # says nothing: asked again once for free
    assert st.asked == ["principal_office"] and st.fields["principal_office"].attempts == 1
    engine.handle(st, schema, "ok", use_llm=False)                      # then it counts as unsure
    assert st.fields["principal_office"].status == "undecided" and st.asked == ["principal_office"]
    engine.handle(st, schema, "ok", use_llm=False)
    assert st.fields["principal_office"].status == "attorney" and st.asked == ["registered_agent"]


def test_advice_question_on_an_ask_once_question_keeps_it_open(schema):
    st = engine.start(schema)
    _go_to(st, schema, "referral")
    engine.handle(st, schema, "Should we have signed an agreement between us?", use_llm=False)
    assert st.asked == ["referral"] and st.fields["referral"].status == "missing"
    engine.handle(st, schema, "My cousin used your firm", use_llm=False)
    assert st.fields["referral"].status == "filled"


def test_questions_inside_an_answer(schema):
    from intake.rules import _client_questions
    assert _client_questions("We filed the articles, do we need the annual report already or is that next year?")
    assert _client_questions("Tobias wrote it at his old job, would they own that then?")
    assert not _client_questions("can you just leave that for the attorney?")
    assert not _client_questions("an LLC I think?")
    assert _client_questions("Do we need FCC approval before the pilot units, or only before selling in volume?")


def test_go_back_change_is_kept_and_stale_flag_is_dropped(schema):
    st = engine.start(schema)
    _go_to(st, schema, "formation_state")
    engine.handle(st, schema, answer={"undecided": True})
    engine.handle(st, schema, answer={"undecided": True})
    assert any(x.startswith("State of formation:") for x in st.attorney_items)
    engine.handle(st, schema, "go back", use_llm=False)
    engine.handle(st, schema, "Illinois", use_llm=False)
    assert st.fields["formation_state"].status == "filled"
    assert not any(x.startswith("State of formation:") for x in st.attorney_items)
    engine.handle(st, schema, answer={"option": "Yes"})
    engine.handle(st, schema, "go back", use_llm=False)
    engine.handle(st, schema, answer={"option": "No"})
    assert st.fields["already_formed"].history[-1]["value_text"] == "Yes"


def test_contact_fields_keep_just_the_address_or_number(schema):
    st = engine.start(schema)
    _go_to(st, schema, "contact_email")
    engine.handle(st, schema, "ok ok, dana@pinecrest.example or just call 555-014-2291", use_llm=False)
    assert st.fields["contact_email"].value == "dana@pinecrest.example"
    assert st.fields["contact_phone"].value == "555-014-2291" and st.asked == ["company_address"]   # phone not asked again


def test_same_as_above_inside_a_sentence_still_needs_the_model_but_plain_form_is_an_answer(schema):
    st = engine.start(schema)
    _go_to(st, schema, "decision_makers")
    engine.handle(st, schema, "same as above", use_llm=False)
    fs = st.fields["decision_makers"]
    assert fs.status == "filled" and "name-member_managers-1" in fs.value


def test_typed_text_is_kept_when_the_client_then_picks_a_button(schema):
    st = engine.start(schema)
    _go_to(st, schema, "regulatory_issues")
    engine.handle(st, schema, "kind of, Dennis has some tax preparer number", use_llm=False)
    engine.handle(st, schema, answer={"option": "Yes", "detail": "PTIN"})
    assert st.fields["regulatory_issues"].client_note.startswith("kind of, Dennis")


def test_referring_back_uses_the_offered_answer_and_keeps_the_sentence(schema):
    st = engine.start(schema)
    _go_to(st, schema, "company_address")
    engine.handle(st, schema, "12 Larkspur Avenue, Springfield IL", use_llm=False)
    _go_to(st, schema, "principal_office")
    engine.handle(st, schema, "yeah its the same as above, we keep the files there", use_llm=False)
    v = st.fields["principal_office"].value
    assert v.startswith("12 Larkspur Avenue") and "we keep the files there" in v


def test_mixed_units_and_percentages_are_flagged(schema):
    st = engine.start(schema)
    _go_to(st, schema, "members")
    engine.handle(st, schema, answer={"rows": [{"name": "A", "ownership": "45%"}, {"name": "B", "ownership": "150,000 units"}]})
    assert any("some shares are given as percentages" in x for x in st.attorney_items)


def test_go_back_only_when_the_message_asks_for_it(schema):
    assert classify_reply_rules("can we go back to the last question?", schema) == "go_back"
    assert classify_reply_rules("go back", schema) == "go_back"
    long = "January 2027 would be ideal. We plan to go back to our old flour supplier next year."
    assert classify_reply_rules(long, schema) == "answered"
    assert classify_reply_rules("we plan to go back to our old supplier", schema) == "answered"


def test_already_told_you_with_nothing_to_copy_is_asked_again(schema):
    st = engine.start(schema)
    _go_to(st, schema, "company_address")
    engine.handle(st, schema, "I already gave you that in the last message", use_llm=False)
    assert st.asked == ["company_address"] and st.fields["company_address"].value is None
