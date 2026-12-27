"""voice: OverhearRules 가 과거 표시에서 나빠지지 않는 규칙만 제안하고 승인된 것만 쓰는지 본다."""

import pytest

from ash_industry.voice.overhear_rules import COVERS, PROPOSE, OverhearRules, topic
from ash_industry.voice.overhear_store import OverhearStore, Suggestion

WRONG = ["빨래 돌리기", "빨래 널기", "빨래 개기"]


class FakeModel:
    """kinds 는 제안할 이름들, 이름에 든 낱말이 사실에 있으면 그 종류로 본다."""

    def __init__(self, kinds, broken=False):
        self.kinds, self.broken, self.proposed = kinds, broken, 0

    async def write(self, instructions, text, max_tokens, timeout):
        if self.broken:
            return None
        if instructions == PROPOSE:
            self.proposed += 1
            return self.kinds
        assert instructions == COVERS
        kind, fact = (line.split(": ", 1)[1] for line in text.splitlines())
        return "YES" if kind == "전부" or kind in fact else "NO"


def make(tmp_path, model, wrong=WRONG, right=("치과",)):
    marks, changes, ids = OverhearStore(str(tmp_path / "overhear.json")), [], iter("abcdef")
    for mark, texts in (("wrong", wrong), ("right", right)):
        for text in texts:
            marks.add(Suggestion(id=text, at_ms=0, key=text, fact=f"할 일: {text}", line="", mark=mark))

    async def changed():
        changes.append(1)

    return OverhearRules(tmp_path / "rules.json", model, marks, changed, lambda: 0, lambda: next(ids)), marks, changes


async def test_a_safe_rule_waits_for_approval_and_can_be_undone(tmp_path):
    model = FakeModel("전부\n빨래")
    rules, marks, changes = make(tmp_path, model)

    rule = await rules.propose()

    assert rule is not None
    assert (rule.text, rule.state) == ("빨래", "proposed")
    assert (rule.wrong_covered, rule.wrong_total, rule.right_total) == (3, 3, 1)
    assert changes == [1]
    assert not await rules.muted("할 일: 이불 빨래")
    assert rules.decide("a", "active") and rules.decide("a", "active")
    assert await rules.muted("할 일: 이불 빨래")
    assert not await rules.muted("일정: 치과")

    again = OverhearRules(tmp_path / "rules.json", model, marks, rules._changed, lambda: 0, lambda: "z")
    assert await again.muted("할 일: 이불 빨래")
    assert again.decide("a", "off")
    assert again.shown() == []
    assert not again.decide("a", "active")


@pytest.mark.parametrize(("kinds", "right"), [
    ("전부", ("치과",)), ("빨래", ("이불 빨래",)), ("NONE", ("치과",)), ("설거지", ("치과",)),
])
async def test_unsafe_rules_are_not_proposed_nor_asked_again(tmp_path, kinds, right):
    model = FakeModel(kinds)
    rules, _, changes = make(tmp_path, model, right=right)

    await rules.propose()
    await rules.propose()

    assert rules.shown() == []
    assert changes == []
    assert model.proposed == 1


async def test_too_few_marks_or_no_answer_leaves_nothing(tmp_path):
    few, _, _ = make(tmp_path, FakeModel("빨래"), wrong=WRONG[:2])
    assert await few.propose() is None
    broken, _, _ = make(tmp_path / "b", FakeModel("빨래", broken=True))
    assert await broken.propose() is None


async def test_when_the_model_is_down_an_active_rule_stays_silent(tmp_path):
    model = FakeModel("빨래")
    rules, _, _ = make(tmp_path, model)
    await rules.propose()
    rules.decide("a", "active")
    model.broken = True

    assert await rules.muted("일정: 치과")


def test_topic_drops_the_heading_and_the_date():
    assert topic("할 일: 견적 보내기 (기한 오늘 12월 27일 일요일 23:00)") == "견적 보내기"
    assert topic("일정: 치과 (정기) (내일 12월 28일 월요일 15:00)") == "치과 (정기)"
