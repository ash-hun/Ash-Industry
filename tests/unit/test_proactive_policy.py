"""proactive: 정책의 Dual-Channel 계획과 먼저 말하기 게이팅(임계치, 쿨다운, 응답 대기, 조용한 시간, 하루 상한)."""

import pytest
from datetime import datetime

from ash_industry.core.proactive import DefaultProactivityPolicy, FeedbackLearner, ProactivityPolicy
from ash_industry.agent_layer.thought.thought_types import ProactiveAction, ThoughtFrame
from ash_industry.core.proactive.quiet_rules import DailyCap


FILLER = "배포 로그 보고 올게요, 잠시만요"


ASK = ThoughtFrame(decision="ask", confidence=0.95, utterance="x")


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _policy(clock: _Clock, **kw) -> DefaultProactivityPolicy:
    return DefaultProactivityPolicy(confidence_threshold=0.5, clock=clock, **kw)


def test_default_policy_satisfies_protocol():
    assert isinstance(DefaultProactivityPolicy(), ProactivityPolicy)


@pytest.mark.parametrize(
    ("frame", "mode", "filler"),
    [
        (ThoughtFrame(needs_background=False), "immediate", ""),
        (ThoughtFrame(needs_background=True, filler=FILLER), "deferred", FILLER),
        (ThoughtFrame(needs_background=True, filler="   "), "deferred", None),
    ],
)
def test_plan_response_picks_mode_and_filler(frame, mode, filler):
    plan = DefaultProactivityPolicy().plan_response(frame)

    assert plan.mode == mode
    if filler is None:
        assert plan.filler.strip()
    else:
        assert plan.filler == filler


def test_plan_response_rotates_fallback_fillers():
    policy = DefaultProactivityPolicy()

    seen = {policy.plan_response(ThoughtFrame(needs_background=True)).filler for _ in range(3)}

    assert len(seen) >= 2


@pytest.mark.parametrize(
    ("frame", "reason"),
    [
        (ThoughtFrame(decision="silent", confidence=0.9), "silent"),
        (ThoughtFrame(decision="ask", confidence=0.4), "confidence"),
    ],
)
def test_decide_proactive_suppresses_silent_or_low_confidence(frame, reason):
    decision = DefaultProactivityPolicy(confidence_threshold=0.6).decide_proactive(frame)

    assert decision.speak is False
    assert reason in decision.reason
    assert (decision.confidence, decision.threshold) == (frame.confidence, 0.6)


def test_decide_proactive_speaks_and_splits_actions_by_risk():
    frame = ThoughtFrame(
        decision="act",
        confidence=0.8,
        utterance="배포 상태가 궁금한 듯",
        proactive_actions=[
            ProactiveAction(kind="tool", description="로그 읽기", risk="low"),
            ProactiveAction(kind="tool", description="재배포", risk="high"),
        ],
    )

    decision = DefaultProactivityPolicy(confidence_threshold=0.6).decide_proactive(frame)

    assert decision.speak is True
    assert decision.message == "배포 상태가 궁금한 듯"
    assert (decision.confidence, decision.threshold) == (0.8, 0.6)
    assert [a.risk for a in decision.autonomous_actions] == ["low"]
    assert [a.risk for a in decision.approval_actions] == ["high"]


def test_decide_proactive_follows_threshold_provider():
    learner = FeedbackLearner(base_threshold=0.6, step=0.05)
    policy = DefaultProactivityPolicy(threshold_provider=learner.threshold)
    frame = ThoughtFrame(decision="ask", confidence=0.58, utterance="x")
    before = policy.decide_proactive(frame, session_id="s1").speak

    learner.record(accepted=True)
    learner.record(accepted=True)

    assert before is False
    assert policy.decide_proactive(frame, session_id="s2").speak is True


def test_decide_proactive_cooldown_blocks_until_elapsed():
    clock = _Clock()
    policy = _policy(clock, cooldown_sec=300)
    first = policy.decide_proactive(ASK, session_id="s1")
    policy.note_user_activity("s1")

    clock.t += 100
    second = policy.decide_proactive(ASK, session_id="s1")
    clock.t += 250
    third = policy.decide_proactive(ASK, session_id="s1")

    assert first.speak is True
    assert second.speak is False and second.reason == "cooldown"
    assert third.speak is True


def test_withdraw_undoes_cooldown_and_awaiting_of_the_last_pass():
    clock = _Clock()
    policy = _policy(clock, cooldown_sec=300, ignore_after_sec=600)
    policy.decide_proactive(ASK, session_id="s1")
    policy.note_user_activity("s1")
    clock.t += 400
    policy.decide_proactive(ASK, session_id="s1")

    policy.withdraw("s1")
    policy.withdraw("s1")
    clock.t += 700

    assert policy.check_awaiting("s1") is None
    assert policy.decide_proactive(ASK, session_id="s1").speak is True


def test_withdraw_without_pass_keeps_cooldown():
    policy = _policy(_Clock(), cooldown_sec=300)
    policy.decide_proactive(ASK, session_id="s1")
    policy.note_user_activity("s1")
    policy.decide_proactive(ASK, session_id="s1")

    policy.withdraw("s2")

    assert policy.decide_proactive(ASK, session_id="s1").reason == "cooldown"


def test_decide_proactive_cooldown_is_per_session():
    policy = _policy(_Clock(), cooldown_sec=300)

    speaks = [policy.decide_proactive(ASK, session_id=s).speak for s in ("a", "b")]

    assert speaks == [True, True]


def test_decide_proactive_cooldown_follows_provider():
    clock = _Clock()
    cooldown = {"sec": 300}
    policy = _policy(clock, cooldown_sec=300, cooldown_provider=lambda: cooldown["sec"])
    first = policy.decide_proactive(ASK, session_id="s1")
    policy.note_user_activity("s1")
    clock.t += 100
    blocked = policy.decide_proactive(ASK, session_id="s1")

    cooldown["sec"] = 60
    allowed = policy.decide_proactive(ASK, session_id="s1")

    assert first.speak is True and blocked.reason == "cooldown"
    assert allowed.speak is True


def test_feedback_learner_reset_returns_to_new_base_and_is_idempotent():
    learner = FeedbackLearner(base_threshold=0.6, step=0.05)
    learner.record(accepted=True)

    learner.reset(0.9)
    once = learner.threshold()
    learner.reset(0.9)

    assert once == 0.9 and learner.threshold() == 0.9
    assert FeedbackLearner(base_threshold=0.6, max_threshold=0.8).threshold() == 0.6


def test_decide_proactive_empty_utterance_is_silent_without_consuming_cooldown():
    policy = _policy(_Clock(), cooldown_sec=300)
    analysis_only = ThoughtFrame(decision="act", confidence=0.9, interpretation="사용자는 불안해 보인다", rationale="r")

    muted = policy.decide_proactive(analysis_only, session_id="s1")
    spoken = policy.decide_proactive(
        ThoughtFrame(decision="act", confidence=0.9, utterance="배포 결과 공유 잊지 마세요"), session_id="s1"
    )

    assert muted.speak is False and muted.reason == "empty utterance"
    assert spoken.speak is True and spoken.message == "배포 결과 공유 잊지 마세요"


def test_decide_proactive_awaiting_reply_blocks_even_after_cooldown():
    clock = _Clock()
    policy = _policy(clock, cooldown_sec=300)
    idle = policy.check_awaiting("s1")
    policy.decide_proactive(ASK, session_id="s1")

    clock.t += 1000
    blocked = policy.decide_proactive(ASK, session_id="s1")

    assert idle is None
    assert blocked.speak is False and blocked.reason == "awaiting reply"
    assert policy.decide_proactive(ASK, session_id="s2").speak is True


def test_awaiting_expires_after_long_silence():
    clock = _Clock()
    policy = _policy(clock, cooldown_sec=0, awaiting_expire_sec=1800)
    policy.decide_proactive(ASK, session_id="s1")

    clock.t += 1799
    still = policy.check_awaiting("s1")
    clock.t += 1

    assert still is not None and policy.check_awaiting("s1") is None
    assert policy.check_awaiting("s1") is None
    assert policy.decide_proactive(ASK, session_id="s1").speak is True


def test_note_user_activity_releases_gate_idempotently():
    policy = _policy(_Clock(), cooldown_sec=0)
    policy.decide_proactive(ASK, session_id="s1")

    policy.note_user_activity("s1")
    policy.note_user_activity("s1")
    policy.note_user_activity("never-spoke")

    assert policy.check_awaiting("s1") is None
    assert policy.decide_proactive(ASK, session_id="s1").speak is True


def test_check_awaiting_reports_ignored_once_per_utterance():
    clock = _Clock()
    policy = _policy(clock, cooldown_sec=0, ignore_after_sec=600)
    policy.decide_proactive(ASK, session_id="s1")
    seen = []
    for _ in range(3):
        clock.t += 300
        seen.append(policy.check_awaiting("s1").ignored)

    policy.note_user_activity("s1")
    policy.decide_proactive(ASK, session_id="s1")
    clock.t += 600

    assert seen == [False, True, False]
    assert policy.check_awaiting("s1").ignored is True


SPEAKING_FRAME = ThoughtFrame(decision="act", confidence=1.0, utterance="먼저 말할 거리")


def test_policy_default_is_immediate_and_silent():
    policy = ProactivityPolicy()
    policy.note_user_activity("s")

    decision = policy.decide_proactive(SPEAKING_FRAME, session_id="s")

    assert policy.plan_response(ThoughtFrame(needs_background=True, filler="잠시만")).mode == "immediate"
    assert policy.check_awaiting("s") is None
    assert decision.speak is False
    assert decision.reason == "proactivity disabled"


def test_quiet_hours_silence_the_policy_and_carry_the_outcome():
    clock = _Clock()
    night = lambda: datetime(2026, 12, 13, 23, 0)  # noqa: E731
    policy = _policy(clock, quiet_hours="22:00-08:00", now_local=night)
    frame = ThoughtFrame(decision="ask", confidence=0.95, utterance="x", outcome="blocked")

    decision = policy.decide_proactive(frame, session_id="s1")

    assert decision.speak is False and decision.reason == "quiet hours" and decision.outcome == "blocked"
    day = _policy(clock, quiet_hours="22:00-08:00", now_local=lambda: datetime(2026, 12, 13, 12, 0))
    assert day.decide_proactive(ASK, session_id="s1").speak is True


def test_daily_cap_is_shared_across_sessions_and_a_withdrawn_message_does_not_count():
    clock = _Clock()
    cap = DailyCap(1)
    policy = _policy(clock, cooldown_sec=0, daily_cap=cap)

    first = policy.decide_proactive(ASK, session_id="s1")
    policy.withdraw("s1")
    second = policy.decide_proactive(ASK, session_id="s2")
    third = policy.decide_proactive(ASK, session_id="s3")

    assert (first.speak, second.speak) == (True, True)
    assert third.speak is False and third.reason == "daily cap"
