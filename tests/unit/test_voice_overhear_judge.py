"""voice: OverhearJudge 가 고르기, 앎, 필요를 모두 통과할 때만 할 말을 내는지 본다."""

import pytest

from ash_industry.voice.overhear_judge import KNOWN, LINE, NEED, PICK, Fact, OverhearJudge

FACTS = [Fact("loop:1", "할 일: 견적 보내기"), Fact("event:1", "일정: 치과 (내일 15:00)")]


class FakeModel:
    def __init__(self, pick="2", known="NO", need="YES", line="내일 15시에\n치과가 있습니다."):
        self.answers = {PICK: pick, KNOWN: known, NEED: need, LINE: line}
        self.calls = []

    async def write(self, instructions, text, max_tokens, timeout):
        self.calls.append((instructions, text))
        return self.answers[instructions]


async def test_speaks_about_the_picked_fact_without_showing_the_talk_to_the_writer():
    model = FakeModel()

    remark = await OverhearJudge(model).decide(FACTS, "내일 세 시에 보자")

    assert remark is not None
    assert (remark.fact.key, remark.line) == ("event:1", "내일 15시에 치과가 있습니다.")
    assert "세 시에 보자" not in model.calls[-1][1]


@pytest.mark.parametrize("answers", [
    {"pick": "0"}, {"pick": "9"}, {"pick": None}, {"pick": "none"},
    {"known": "YES"}, {"known": None}, {"need": "NO"}, {"need": "maybe"}, {"line": None}, {"line": " "},
])
async def test_stays_silent_when_any_step_is_not_clear(answers):
    assert await OverhearJudge(FakeModel(**answers)).decide(FACTS, "내일 세 시에 보자") is None


async def test_without_facts_the_model_is_not_asked():
    model = FakeModel()

    assert await OverhearJudge(model).decide([], "내일 세 시에 보자") is None
    assert model.calls == []
