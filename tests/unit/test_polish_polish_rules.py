"""polish: 윤문할 답을 고르고, 의미가 바뀐 흔적이 있는 윤문본을 버리는지 검증한다."""

import pytest

from ash_industry.agent_layer.polish.polish_rules import clean_polished, rejection, worth_polishing

ORIGINAL = "Sir, 좋은 질문입니다. 500회 이하면 `pmset -g` 로 /etc/pm.conf 를 먼저 보시죠. 대개 앱이 원인입니다."


def test_only_long_prose_is_polished():
    assert worth_polishing("가" * 400, 400, 6000, 0.5)
    assert not worth_polishing("가" * 399, 400, 6000, 0.5)
    assert not worth_polishing("가" * 6001, 400, 6000, 0.5)
    assert not worth_polishing("가" * 200 + "```\n" + "x" * 400 + "\n```", 400, 6000, 0.5)


def test_clean_drops_report_and_outer_fence():
    assert clean_polished("```\n본문\n```", "원문") == "본문"
    assert clean_polished("본문\n\n---\n뺀 내용: 인사", "원문") == "본문"
    assert clean_polished("```py\nx\n```", "```py\nx\n```") == "```py\nx\n```"


def test_shorter_text_with_same_facts_is_accepted():
    assert rejection(ORIGINAL, "Sir, 사이클이 500회 이하면 `pmset -g` 부터 보시죠. 대개 앱이 원인입니다.") is None


@pytest.mark.parametrize(
    "polished",
    [
        "", "고칠 곳 없음", ORIGINAL, ORIGINAL * 2,
        "Sir, 300회 이하면 앱이 원인입니다.",
        "Sir, `top` 을 보시죠.",
        "Sir, https://example.com 을 보시죠.",
        "Sir, /etc/hosts 를 보시죠.",
        "- Sir, 앱이 원인입니다.",
        "Sir.\n```\npmset\n```",
    ],
)
def test_changed_facts_or_format_are_rejected(polished):
    assert rejection(ORIGINAL, polished) is not None
