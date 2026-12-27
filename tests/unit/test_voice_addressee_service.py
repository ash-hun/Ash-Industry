"""[tests] 이어 들은 말이 에이전트에게 한 말인지 가리는 순서와 실패할 때의 답."""

import pytest

from ash_industry.voice.addressee_service import AddresseeService, Verdict, payload


def service(answer=None, similarity=None):
    asked = []

    async def ask(instructions, data):
        asked.append(data)
        return answer

    async def compare(audio):
        return similarity

    return AddresseeService(ask, compare, ("자비스",)), asked


@pytest.mark.parametrize(
    ("answer", "similarity", "expected"),
    [
        (True, 0.7, Verdict(True, "", 0.7)),
        (False, 0.7, Verdict(False, "content", 0.7)),
        (True, 0.1, Verdict(False, "voice", 0.1)),
        (True, None, Verdict(True)),
        (None, None, Verdict(True)),
    ],
)
async def test_judge_combines_voice_and_content(answer, similarity, expected):
    judge, _ = service(answer, similarity)

    assert await judge.judge(b"", "내일은 맑습니다.", "모레는?") == expected


async def test_other_voice_is_decided_without_asking_the_model():
    judge, asked = service(True, 0.1)

    await judge.judge(b"", "", "밥 먹자")

    assert asked == []


async def test_saying_the_name_is_always_for_the_agent():
    judge, asked = service(False, 0.1)

    assert await judge.judge(b"", "", "자비스 불 꺼줘") == Verdict(True)
    assert asked == []


async def test_unsure_transcript_is_judged_by_voice_only():
    judge, asked = service(False, 0.7)

    assert (await judge.judge(b"", "", "으음", sure=False)).mine
    assert asked == []


def test_payload_keeps_only_the_end_of_a_long_answer():
    assert payload("가" * 700 + "끝", "왜?")["assistant_said"] == "가" * 599 + "끝"


@pytest.mark.parametrize(("answer", "mine"), [(True, True), (False, False), (None, False)])
async def test_after_an_unasked_line_only_a_clear_yes_is_mine(answer, mine):
    async def ask(instructions, data):
        return answer

    verdict = await AddresseeService(ask, None, ("자비스",)).judge(b"", "견적을 보내셔야 합니다.", "그래", True, True)

    assert verdict.mine is mine
