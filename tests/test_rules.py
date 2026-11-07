from intake.parser import parse_docx
from intake.rules import (applies, build_state, classify_reply_rules, gaps, next_targets, question_for,
                          record_reply, refresh)
from intake.state import Message


def _state(schema, samples, n):
    p = next(p for p in samples if f"Exemplar_{n}" in p.name)
    st = build_state(parse_docx(p), schema, p.name)
    refresh(st, schema)
    return st


def _flagged(st, schema):
    return {f.id for f in schema.askable if f.tier in ("required", "conditional")
            and st.fields[f.id].status in ("undecided", "vague")}


def test_schema(schema):
    assert sum(f.tier == "required" for f in schema.fields) == 10
    assert schema.undecided_re.search("We have NO  preference") and not schema.undecided_re.search("not yet formed")


def test_generic_rules_on_samples(schema, samples):
    """Baseline of what the rules flag on the 5 samples; re-check after changing the phrase lists."""
    expected = {
        1: {"registered_agent", "contributions", "buy_sell_details"},
        2: set(),
        3: {"formation_state", "registered_agent"},
        4: set(),
        5: {"compensation_details", "ein_responsible_party"},
    }
    for n, exp in expected.items():
        assert _flagged(_state(schema, samples, n), schema) == exp, n


def test_known_false_positives_gone(schema, samples):
    st1 = _state(schema, samples, 1)
    assert st1.fields["principal_office"].status == "filled"        # "Same as company address for now"
    st3 = _state(schema, samples, 3)
    assert st3.fields["management_structure"].status == "filled"    # "Member-managed — For now"
    assert st3.fields["company_name"].status == "filled"


def test_client_questions_go_to_attorney(schema, samples):
    st = _state(schema, samples, 3)
    assert any("what do most startups use?" in x for x in st.attorney_items)


def test_molly_fields_asked_with_hint(schema, samples):
    st = _state(schema, samples, 2)
    ids = [f.id for f in gaps(st, schema)]
    for fid in ("regulatory_issues", "outside_investment", "promised_equity", "loans", "ip_origin", "founder_agreements"):
        assert fid in ids
    q = question_for(schema.by_id["loans"], st.fields["loans"], st)
    assert q.endswith("If you already covered this in your form, just say so.")
    assert "filed_documents" not in ids                     # not formed yet: filed documents are not asked
    assert "filed_documents" in [f.id for f in gaps(_state(schema, samples, 5), schema)]


def test_covered_reply(schema, samples):
    st = _state(schema, samples, 2)
    st.turn = 1
    record_reply(st, schema, "loans", "I already covered that in the form", "covered")
    fs = st.fields["loans"]
    assert fs.status == "filled" and fs.note == "covered_elsewhere"


def test_template_uses_full_question_and_original_text(schema, samples):
    st = _state(schema, samples, 3)
    q = question_for(schema.by_id["formation_state"], st.fields["formation_state"], st)
    assert q.startswith('In the question "**State / Jurisdiction of Formation**", you wrote: “Massachusetts or Delaware')
    assert "This part still seems open." in q and "leave it for the attorney" in q
    assert "[" not in q
    st1 = _state(schema, samples, 1)
    q2 = question_for(schema.by_id["registered_agent"], st1.fields["registered_agent"], st1)
    assert "Registered agent name and registered office address" in q2      # full question, not the truncated prefix


def test_management_branch(schema, samples):
    st = _state(schema, samples, 5)
    assert applies(schema.by_id["member_managers"], st, schema)
    assert st.fields["managers"].status == "na"


def test_single_member_skips_sections_4_5(schema, samples):
    st = _state(schema, samples, 5)
    assert st.fields["member_count"].value == 2
    st.fields["member_count"].value = 1
    refresh(st, schema)
    assert all(f.section not in (4, 5) for f in gaps(st, schema))
    st.fields["member_count"].value = 2
    refresh(st, schema)
    assert st.fields["compensation_details"].status == "undecided"   # status survives becoming applicable again


def test_one_question_per_turn_and_order(schema, samples):
    st = _state(schema, samples, 1)
    assert len(next_targets(st, schema)) == 1
    tiers = [f.tier for f in gaps(st, schema)]
    assert tiers == sorted(tiers, key=["required", "conditional", "once"].index)


def test_undecided_flow(schema, samples):
    st = _state(schema, samples, 3)
    st.turn = 1
    fs = st.fields["formation_state"]
    record_reply(st, schema, "formation_state", "Let's go with Massachusetts.", "answered")
    assert fs.status == "filled" and fs.value.endswith("[Update in chat] Let's go with Massachusetts.")
    fs2 = st.fields["registered_agent"]
    record_reply(st, schema, "registered_agent", "leave it for the attorney", "undecided")
    refresh(st, schema)
    assert fs2.status == "attorney"


def test_max_attempts(schema, samples):
    st = _state(schema, samples, 1)
    st.fields["registered_agent"].attempts = schema.max_attempts
    refresh(st, schema)
    assert st.fields["registered_agent"].status == "attorney"
    st.fields["alternate_names"].status, st.fields["alternate_names"].attempts = "missing", 1
    refresh(st, schema)
    assert st.fields["alternate_names"].status == "skipped"


def test_choice_reply(schema, samples):
    st = _state(schema, samples, 1)
    record_reply(st, schema, "management_structure", "manager-managed please", "answered")
    assert st.fields["management_structure"].value == ["Manager-managed"]
    record_reply(st, schema, "approval_required", "I'm not sure what that means", "answered")
    assert st.fields["approval_required"].status == "vague"


def test_rule_classifier(schema):
    assert classify_reply_rules("Should we choose member-managed for tax reasons?", schema) == "legal_question"
    assert classify_reply_rules("not decided yet", schema) == "undecided"
    assert classify_reply_rules("Leave it to the attorney.", schema) == "undecided"
    assert classify_reply_rules("Massachusetts", schema) == "answered"


def test_legal_question_does_not_consume_attempt(schema, samples):
    from intake import engine
    st = _state(schema, samples, 3)
    st.messages.append(Message(role="assistant", content="q"))
    st.asked = ["formation_state"]
    st.fields["formation_state"].attempts = 1
    engine.handle(st, schema, "Should we pick Delaware for tax reasons?", use_llm=False)
    assert st.fields["formation_state"].attempts == 1 and st.asked == ["formation_state"]


def test_loop_terminates_in_offline_mode(schema, samples):
    from intake import engine
    for p in samples:
        st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
        for _ in range(200):
            if st.done:
                break
            engine.handle(st, schema, "I'm not sure yet", use_llm=False)
        assert st.done, p.name


def test_reply_appends_to_form_value(schema, samples):
    st = _state(schema, samples, 1)
    st.turn = 2
    record_reply(st, schema, "buy_sell_details", "Mediation first, then an arbitrator. Does that work?", "answered")
    v = st.fields["buy_sell_details"].value
    assert v.startswith("Drag-along") and "[Update in chat] Mediation first" in v
    assert any("Does that work?" in x for x in st.attorney_items)


def test_quote_shows_trigger_sentence(schema, samples):
    st = _state(schema, samples, 1)
    q = question_for(schema.by_id["contributions"], st.fields["contributions"], st)
    assert "We are not sure how a SAFE works" in q


def test_off_topic_free_reask_once(schema, samples):
    from intake import engine
    p = next(p for p in samples if "Exemplar_5" in p.name)
    st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
    first = st.asked[0]; attempts = st.fields[first].attempts
    st.messages.append(Message(role="user", content="x"))
    # rule mode never yields off_topic, so call the re-ask directly
    from intake.engine import _plain_reask
    msg = _plain_reask(st, schema, first)
    assert st.asked == [first] and st.fields[first].attempts == attempts and st.fields[first].reasked
    assert schema.by_id[first].question in msg


def test_meta_classification():
    from intake.rules import classify_reply_meta
    assert classify_reply_meta("decide it now") == "no_content"
    assert classify_reply_meta("Yes") == "no_content"
    assert classify_reply_meta("i want to answer the last question") == "go_back"
    assert classify_reply_meta("go back") == "go_back"
    assert classify_reply_meta("Massachusetts") is None
    assert classify_reply_meta("Yes, Delaware.") is None          # a reply with content is not no_content


def test_go_back_restores_previous_field(schema, samples):
    from intake import engine
    p = next(p for p in samples if "Exemplar_1" in p.name)
    st, _ = engine.start(parse_docx(p), p.name, schema, use_llm=False)
    first = st.asked[0]
    engine.handle(st, schema, "leave it for the attorney", use_llm=False)
    assert st.fields[first].status == "attorney" and st.attorney_items
    engine.handle(st, schema, "go back", use_llm=False)
    assert st.asked == [first] and st.fields[first].status == "undecided"
    assert not any(x.startswith(schema.by_id[first].label) for x in st.attorney_items)
    engine.handle(st, schema, "decide it now", use_llm=False)
    assert st.asked == [first] and "Sure — go ahead." in st.messages[-1].content
    engine.handle(st, schema, "The firm should arrange a commercial agent.", use_llm=False)
    assert st.fields[first].status == "filled"


def test_followup_template_contains_real_question(schema, samples):
    st = _state(schema, samples, 1)
    q = question_for(schema.by_id["contributions"], st.fields["contributions"], st)
    assert "Would you like to decide it now" not in q
    assert schema.by_id["contributions"].question in q and "leave it for the attorney" in q


def test_closing_question_reply_goes_to_attorney(schema, samples):
    from intake.export import export_dict
    from intake.report import build_report, render_markdown
    st = _state(schema, samples, 3)
    reply = "Yes, whether Grant's 50,000 should be a loan or equity."
    record_reply(st, schema, "open_items", reply, "answered")
    assert f"Client question: {reply}" in st.attorney_items
    report = render_markdown(build_report(export_dict(st, schema)))
    assert reply in report.split("## 3.")[0]


def test_closing_question_with_nothing_to_add_is_not_flagged(schema, samples):
    for reply in ("No", "No, thanks.", "Nothing else", "None", "That's all, thank you"):
        st = _state(schema, samples, 3)
        before = list(st.attorney_items)
        record_reply(st, schema, "open_items", reply, "answered")
        assert st.attorney_items == before, reply
    st = _state(schema, samples, 3)
    record_reply(st, schema, "open_items", "No, but what about the loan?", "answered")
    assert any("what about the loan" in x for x in st.attorney_items)
