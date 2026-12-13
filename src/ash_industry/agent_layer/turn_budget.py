"""[agent_layer] 루프가 모델을 부르기 전에 묻고 부른 뒤 적는 비용 guard 의 기본 클래스(상한 없음)."""

from ash_industry.model_layer.model_types import AssistantMessage, Usage


class TurnBudget:
    """기본은 상한이 없다. 원장(core.budget)이 에이전트에 묶인 guard 를 상속해 만든다."""

    def exhausted(self) -> str | None:
        """더 부를 수 없으면 그 이유. 부를 수 있으면 None."""
        return None

    async def charge(self, model: str, usage: Usage) -> None:
        """모델 호출 하나의 사용량을 적는다."""
        return None


async def charge_message(budget: "TurnBudget | None", model: str, message: AssistantMessage) -> None:
    """호출 하나를 적는다. 오류로 끝난 호출도 프로바이더가 알려 준 만큼은 적고, 사용량이 없는 오류는 건너뛴다."""
    if budget is None:
        return
    if message.error_message is None or message.usage.input or message.usage.output:
        await budget.charge(model, message.usage)
