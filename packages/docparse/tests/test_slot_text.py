"""[test] 빈 괄호 자리와 체크 칸 위치 찾기."""

import pytest
from datetime import date

from docparse.template.slot_text import (
    LineSlot, date_at, line_slot, line_span, slot_span, date_edits, date_slots, single_box, box_options, slot_labels,
    box_positions, has_blank_date,
)


def test_slot_span_is_inside_parens_only() -> None:
    text = "성명(      ) 연락처（＿＿＿）"
    start, end = slot_span(text, "성명") or (0, 0)
    assert text[start - 1] == "(" and text[end] == ")"
    assert slot_span(text, "연락처") is not None
    assert slot_span("성명(홍길동)", "성명") is None
    assert slot_span(text, "주소") is None


def test_slot_labels_skip_filled_numbers_and_repeats() -> None:
    assert slot_labels("성명(   ) 서명(인) 2026(   ) 성명(   ) 기간 (  )") == ["성명", "기간"]


def test_box_options_drop_slot_tail_and_duplicates() -> None:
    assert box_options("해당 여부: □ 예 □ 아니오") == ["예", "아니오"]
    assert box_options("☐ 기타(        ) □ 기타") == ["기타"]
    assert box_options("(□본사 □공장)") == ["본사", "공장"]
    assert box_options("체크 칸이 없다") == []


def test_box_positions_need_all_options_in_order() -> None:
    text = "□ 예 ■ 아니오"
    assert box_positions(text, ("예", "아니오")) == {"예": 0, "아니오": 4}
    assert box_positions(text, ("아니오", "예")) is None
    assert box_positions(text, ("모름",)) is None


def _write(text: str, index: int, *dates: date) -> str:
    for start, end, part in date_edits(text, index, dates) or []:
        text = text[:start] + part + text[end:]
    return text


@pytest.mark.parametrize(("text", "filled"), [
    ("2026년    월    일", "2026년 3월 5일"),
    ("   2026 년     월     일", "   2026년 3월 5일"),
    ("년          월          일", "2026년 3월 5일"),
    ("작성일: 20  년  월  일 (인)", "작성일: 2026년 3월 5일 (인)"),
    ("          년  월  일", "      2026년 3월 5일"),
    ("2026년  5월   일", "2026년 3월 5일"),
])
def test_date_edits_fill_and_refill_the_same_slot(text: str, filled: str) -> None:
    day = date(2026, 3, 5)
    assert has_blank_date(text) and date_at(text, 0) is None
    once = _write(text, 0, day)
    assert once == filled and _write(once, 0, day) == once and date_at(once, 0) == day


def test_date_slots_ignore_words_and_missing_slots() -> None:
    assert date_slots("생년월일") == [] and date_slots("생년 월 일") == [] and not has_blank_date("2026년 3월 5일")
    assert date_edits("2026년  월  일", 1, [date(2026, 3, 5)]) is None
    both = _write("2026년  월  일 ~ 2026년  월  일", 0, date(2026, 3, 5), date(2027, 1, 9))
    assert both == "2026년 3월 5일 ~ 2027년 1월 9일"


def test_single_box_needs_one_leading_box() -> None:
    assert single_box("　□ 시험 인증 (우븐 패브릭)") == ("시험 인증", "시험 인증 (우븐 패브릭)")
    assert single_box("□ ( 자율작성 )") == ("( 자율작성 )", "( 자율작성 )")
    assert single_box("□ 예 □ 아니오") is None and single_box("성별 □ 남") is None and single_box("□") is None


@pytest.mark.parametrize(
    ("text", "slot"),
    [
        ("팀명:  oooooooooo", LineSlot("팀명", "팀명:")),
        ("팀원: OOO,OOO,", LineSlot("팀원", "팀원:")),
        (" 책임자 :", LineSlot("책임자", "책임자 :")),
        ("기간 :    년   월   일  ~   년   월   일 ", LineSlot("기간", "기간 :")),
        ("연구비 :        천원(예정)", LineSlot("연구비", "연구비 :", tail="천원(예정)")),
        ("과제명 : RFP 참고", LineSlot("과제명", "과제명 :", sure=False)),
        ("발표자: 김철수", None),
        ("사업 계획 발표", None),
    ],
)
def test_line_slot(text: str, slot: LineSlot | None) -> None:
    assert line_slot(text) == slot


def test_line_span_needs_the_anchor_and_the_tail() -> None:
    assert line_span(" 비용 :   천원", "비용 :", "천원") == (5, 8)
    assert line_span("총 비용 : 천원", "비용 :") is None
    assert line_span("비용 : 원", "비용 :", "천원") is None
