"""voice: OverhearService 가 말이 끊기면 판단하고, 되풀이하지 않고, 부르면 버리는지 본다."""

import time
import pytest
import asyncio

from ash_industry.voice.overhear_service import (
    OWNER_IDLE_MS, REPEAT_AFTER_MS, TALK_KEEP_MS, WARM_EVERY_MS, OverhearService,
)
from ash_industry.voice.overhear_store import OverhearStore, Suggestion
from ash_industry.voice.overhear_judge import Fact, Remark

QUIET_MS = 20
FACT = Fact("loop:1", "할 일: 견적 보내기")


class FakeJudge:
    def __init__(self, delay=0.0, error=None):
        self.delay, self.error, self.asked = delay, error, []

    async def decide(self, facts, talk):
        self.asked.append(([fact.key for fact in facts], talk))
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return Remark(facts[0], "견적을 보내셔야 합니다.")


async def nothing():
    return None


async def not_muted(fact):
    return False


def make(tmp_path, judge, may_speak=lambda: False, marks=0, warm=nothing, muted=not_muted):
    clock, sent, started = {"ms": 1_000_000_000}, [], time.monotonic()

    async def facts():
        return [FACT]

    async def publish(item):
        sent.append(item)

    def now_ms():
        return clock["ms"] + int((time.monotonic() - started) * 1000)

    store = OverhearStore(str(tmp_path / "overhear.json"))
    for number in range(marks):
        store.add(Suggestion(id=f"m{number}", at_ms=0, key="old", fact="f", line="l", mark="right"))
    service = OverhearService(
        judge, store, facts, publish, now_ms, lambda: f"id{len(sent)}", warm, muted, may_speak, QUIET_MS
    )
    return service, clock, sent, store


async def settle():
    await asyncio.sleep(0.01 * 6)


async def test_judges_what_was_heard_and_keeps_only_the_line(tmp_path):
    judge = FakeJudge()
    service, _, sent, store = make(tmp_path, judge)

    service.hear("그 회사 말이야")
    service.hear("다음 주에 하지 뭐")
    await settle()

    assert judge.asked == [(["loop:1"], "그 회사 말이야\n다음 주에 하지 뭐")]
    assert [item.line for item in sent] == ["견적을 보내셔야 합니다."]
    assert "다음 주에" not in (tmp_path / "overhear.json").read_text("utf-8")
    assert len(store.recent(5)) == 1


async def test_the_same_fact_waits_a_day_and_old_talk_is_dropped(tmp_path):
    judge = FakeJudge()
    service, clock, sent, _ = make(tmp_path, judge)
    service.hear("하나")
    await settle()
    service.hear("둘")
    await settle()
    assert len(judge.asked) == len(sent) == 1

    clock["ms"] += max(REPEAT_AFTER_MS, TALK_KEEP_MS) + 1
    service.hear("셋")
    await settle()

    assert judge.asked[-1][1] == "셋"
    assert len(sent) == 2


async def test_a_call_cancels_the_judgement(tmp_path):
    judge = FakeJudge(delay=0.01 * 3)
    service, _, sent, _ = make(tmp_path, judge)

    service.hear("하나")
    await asyncio.sleep(0.01 * 2)
    assert len(judge.asked) == 1
    service.forget()
    await settle()

    assert sent == []


async def test_a_failed_judgement_does_not_stop_the_next(tmp_path):
    judge = FakeJudge(error=RuntimeError("down"))
    service, _, sent, _ = make(tmp_path, judge)
    service.hear("하나")
    await settle()
    judge.error = None
    service.hear("둘")
    await settle()

    assert len(sent) == 1


async def test_only_one_connection_listens_until_it_goes_quiet(tmp_path):
    service, clock, _, _ = make(tmp_path, FakeJudge())

    assert service.listens("a", True)
    assert not service.listens("b", True)
    clock["ms"] += OWNER_IDLE_MS
    assert service.listens("b", True)
    assert not service.listens("b", False)
    assert service.listens("a", True)


class Mouth:
    def __init__(self, works=True):
        self.works, self.said = works, []

    async def __call__(self, text):
        self.said.append(text)
        return self.works


@pytest.mark.parametrize(
    ("allowed", "marks", "works", "said", "spoken"),
    [(True, 20, True, 1, True), (True, 19, True, 0, False), (False, 20, True, 0, False), (True, 20, False, 1, False)],
)
async def test_speaks_only_when_allowed_and_unlocked(tmp_path, allowed, marks, works, said, spoken):
    service, _, sent, store = make(tmp_path, FakeJudge(), lambda: allowed, marks)
    mouth = Mouth(works)
    assert service.listens(mouth, True)

    service.hear("다음 주에 하지 뭐")
    await settle()

    assert len(mouth.said) == said
    assert sent[0].spoken is store.recent(1)[0].spoken is spoken


async def test_more_talk_is_judged_again_before_anything_is_said(tmp_path):
    judge = FakeJudge()
    service, _, sent, _ = make(tmp_path, judge, lambda: True, 20)
    mouth = Mouth()
    service.listens(mouth, True)

    service.sound()
    service.hear("다음 주에 하지 뭐")
    await asyncio.sleep(0.005)
    service.sound()
    service.hear("아니다 지금 보냈어")
    await settle()

    assert judge.asked[-1][1] == "다음 주에 하지 뭐\n아니다 지금 보냈어"
    assert len(judge.asked) == 2
    assert len(sent) == len(mouth.said) == 1


async def test_never_cuts_into_talk_that_does_not_stop(tmp_path):
    service, _, sent, _ = make(tmp_path, FakeJudge(), lambda: True, 20)
    mouth = Mouth()
    service.listens(mouth, True)

    for _ in range(12):
        service.sound()
        service.hear("쉬지 않고 이어지는 말")
        await asyncio.sleep(0.005)
    await settle()

    assert mouth.said == []
    assert [item.spoken for item in sent] == [False]


async def test_a_muted_fact_is_left_out(tmp_path):
    async def muted(fact):
        return fact == FACT.text

    service, _, sent, _ = make(tmp_path, FakeJudge(), muted=muted)
    service.hear("하나")
    await settle()

    assert sent == []


async def test_the_model_is_loaded_once_when_talk_starts(tmp_path):
    loads = []

    async def warm():
        loads.append(1)

    service, clock, _, _ = make(tmp_path, FakeJudge(), warm=warm)
    service.sound()
    service.sound()
    await settle()
    assert len(loads) == 1

    clock["ms"] += WARM_EVERY_MS
    service.sound()
    await settle()
    assert len(loads) == 2


@pytest.mark.parametrize(
    ("spoken", "mark", "later", "after"),
    [
        (True, None, 1000, "wrong"), (False, None, 1000, None),
        (True, "right", 1000, "right"), (True, None, 60_000, None),
    ],
)
async def test_being_told_to_be_quiet_right_after_speaking_is_a_wrong_mark(tmp_path, spoken, mark, later, after):
    service, clock, _, store = make(tmp_path, FakeJudge())
    store.add(Suggestion(id="s", at_ms=clock["ms"], key="k", fact="f", line="l", mark=mark, spoken=spoken))
    clock["ms"] += later

    assert service.scolded() is (after == "wrong")
    assert store.recent(1)[0].mark == after
