from intake.parser import QUESTIONS, ParseError, parse_docx, parse_member_rows
import pytest


def test_all_questions_recognised(samples):
    for p in samples:
        parsed = parse_docx(p)
        assert set(parsed) == {q[0] for q in QUESTIONS}
        assert parsed["B01"]["answer"], p.name          # every sample names the company
        assert parsed["C01"]["checked"], p.name         # every sample ticks a management structure


def test_checkboxes_exemplar1(samples):
    parsed = parse_docx(next(p for p in samples if "Exemplar_1" in p.name))
    assert parsed["C01"]["checked"] == ["Board-managed"]
    assert parsed["B06"]["checked"] == ["Yes"]
    assert parsed["D03"]["checked"] == ["To be discussed"] and parsed["D03"]["status"] == "undecided"
    assert parsed["C02"]["status"] == "not_applicable"   # not member-managed


def test_blank_detected_exemplar5(samples):
    parsed = parse_docx(next(p for p in samples if "Exemplar_5" in p.name))
    assert parsed["B02"]["status"] == "blank"
    assert parsed["E08"]["status"] == "blank"


def test_member_rows():
    rows = parse_member_rows("A / x / a@x.com / 60% / Individual\nNote: something else")
    assert rows[0]["name"] == "A" and rows[0]["ownership"] == "60%"
    assert "_unparsed" in rows[1]


def test_not_a_docx():
    with pytest.raises(ParseError):
        parse_docx(b"not a word file")
