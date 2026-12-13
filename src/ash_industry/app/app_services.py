"""[app] AppServices: 세션을 만들 때 넘기는 앱 단위 서비스 묶음(예전 extra dict)."""

from typing import TYPE_CHECKING
from dataclasses import dataclass, replace

if TYPE_CHECKING:
    from ash_industry.agent_layer.usermodel.usermodel_store import UserModelStore
    from ash_industry.agent_layer.openloop.openloop_store import OpenLoopStore
    from ash_industry.core.skills.skills_registry import SkillRegistry
    from ash_industry.core.policy.approval_rules import ApprovalRules
    from ash_industry.core.procedures.learner import ProcedureLearner
    from ash_industry.core.policy.capability import CapabilityIssuer
    from ash_industry.core.budget.budget_ledger import BudgetLedger
    from ash_industry.core.external.inbox import ExternalEventInbox
    from ash_industry.core.policy.pipeline import SecurityPipeline
    from ash_industry.core.proactive.triggers import ActivityClock
    from ash_industry.core.policy.decision_log import DecisionLog
    from ash_industry.memory.memory_service import MemoryService
    from ash_industry.model_layer.model_types import ModelConfig
    from ash_industry.core.policy.sandbox import DefaultSandbox
    from ash_industry.core.plugins.runner import PluginRunner


@dataclass(frozen=True)
class AppServices:
    """기동 때 한 번 만드는 서비스들. 세션마다 다른 것은 보안 파이프라인과 sandbox 뿐이라 with_security 로 바꿔 낀다."""

    pipeline: "SecurityPipeline"
    plugin_runner: "PluginRunner"
    skill_registry: "SkillRegistry"
    sandbox: "DefaultSandbox"
    approval_rules: "ApprovalRules"
    memory: "MemoryService"
    model_config: "ModelConfig"
    activity_clock: "ActivityClock"
    procedure_learner: "ProcedureLearner | None" = None
    openloop_store: "OpenLoopStore | None" = None
    user_model_store: "UserModelStore | None" = None
    external_inbox: "ExternalEventInbox | None" = None
    budget: "BudgetLedger | None" = None
    decision_log: "DecisionLog | None" = None
    # 승인된 도구 호출마다 capability token 을 만든다. 묶인 도구(bound_tool, effector)는 이것 없이는 돌지 않는다
    capability: "CapabilityIssuer | None" = None

    def with_security(self, pipeline: "SecurityPipeline", sandbox: "DefaultSandbox") -> "AppServices":
        """같은 서비스에 세션 전용 파이프라인과 sandbox 만 바꾼 사본. 원본은 그대로 둔다."""
        return replace(self, pipeline=pipeline, sandbox=sandbox)
