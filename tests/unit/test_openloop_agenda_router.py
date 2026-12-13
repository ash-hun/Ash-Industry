"""openloop 의 agenda_router: 결정 기록에서 막힘과 확인 필요를 에이전트마다 하나씩 고르는 attention 목록."""

from ash_industry.ui.web.router.agenda_router import attention_items


def test_attention_items_keeps_the_latest_blocked_or_needs_attention_per_agent():
    recent = [
        {"type": "proactive", "agent": "scribe", "outcome": "no_change", "reason": "decision=silent", "ts": 5},
        {"type": "proactive", "agent": "scribe", "outcome": "blocked", "reason": "quiet hours", "ts": 4},
        {"type": "tool", "agent": "scribe", "outcome": "blocked"},
        {"type": "proactive", "agent": "scribe", "outcome": "needs_attention", "reason": "x", "ts": 3},
        {"type": "proactive", "agent": "main", "session": "s", "outcome": "needs_attention", "reason": "y", "ts": 2},
    ]

    assert attention_items(recent) == [
        {"agent": "scribe", "session": "", "outcome": "blocked", "reason": "quiet hours", "ts": 4},
        {"agent": "main", "session": "s", "outcome": "needs_attention", "reason": "y", "ts": 2},
    ]
    assert attention_items([]) == []
