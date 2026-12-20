"""budget 기능: 세션의 모델 호출이 원장에 적히고 하루 상한에 닿으면 같은 에이전트의 다음 턴이 모델 없이 닫힌다."""

from tests.fixtures.agent_loop_helpers import ScriptedProvider, register, text_turn
from ash_industry.core.budget.budget_ledger import BudgetLedger
from ash_industry.agent_layer.loop import BUDGET_REPLY
from ash_industry.core.session import AgentSession

SID = "budget-s1"


def _session(provider, fx, ledger, session_id: str, agent_name: str | None, memory_agent: str | None = None):
    return AgentSession(
        model=register(provider), session_id=session_id, security_pipeline=fx["pipeline"],
        plugin_runner=fx["plugin_runner"], memory=fx["memory"], tool_registry=fx["tools"],
        skill_registry=fx["skills"], session_repo=fx["repo"], agent_name=agent_name, memory_agent=memory_agent,
        budget=ledger,
    )


async def test_turns_are_charged_and_the_agent_is_stopped_at_the_daily_limit(
    permissive_pipeline, plugin_runner, session_memory, tool_registry, skill_registry, jsonl_repo, tmp_path
) -> None:
    fx = {"pipeline": permissive_pipeline, "plugin_runner": plugin_runner, "memory": session_memory,
          "tools": tool_registry, "skills": skill_registry, "repo": jsonl_repo}
    await jsonl_repo.create(session_id=SID)
    await jsonl_repo.create(session_id="budget-s2")
    ledger = BudgetLedger(daily_usd=0.00001, path=str(tmp_path / "spent.jsonl"))
    provider = ScriptedProvider([text_turn("첫 답"), text_turn("둘째 답")])
    studio = _session(provider, fx, ledger, SID, "studio")
    # 기능 담당 sub-agent 는 부모(studio)의 상한을 나눠 쓴다
    helper = _session(provider, fx, ledger, "budget-s2", "studio_helper", memory_agent="studio")

    first = await studio.prompt("안녕")
    assert first is not None and first.text() == "첫 답"
    assert ledger.spent_today("studio") > 0

    blocked = await helper.prompt("도와줘")

    assert blocked is not None and blocked.text().startswith(BUDGET_REPLY.split("(")[0])
    assert len(provider.calls) == 1
    assert BudgetLedger(daily_usd=0.00001, path=str(tmp_path / "spent.jsonl")).exhausted("studio") is not None
