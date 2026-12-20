"""[app] InfraBuilder: 설정 하나로 도구, 메모리, 저장소, 보안, 스케줄러, proactive, 슬래시 명령을 조립한다."""

import time
import asyncio
from pathlib import Path
from pydantic import SecretStr
from typing import TYPE_CHECKING
from collections.abc import Callable

from ash_industry.app.agent_profile import MAIN_AGENT_ID, AgentProfile
from ash_industry.app.subagent_builder import SubagentBuilder
from ash_industry.app.agent_registry import AgentRegistry
from ash_industry.app.app_assembly import AppAssembly
from ash_industry.app.app_services import AppServices
from ash_industry.app.app_context import AppContext
from ash_industry.common.logger import get_logger

if TYPE_CHECKING:
    from ash_industry.core.proactive.triggers import ActivityClock, ExternalTrigger, ReflectionTrigger
    from ash_industry.core.multi_agent.multi_agent_service import OrchestrationService
    from ash_industry.core.external import ExternalEventInbox, ExternalEventPoller
    from ash_industry.agent_layer.usermodel.usermodel_store import UserModelStore
    from ash_industry.agent_layer.openloop.openloop_store import OpenLoopStore
    from ash_industry.core.scheduler.scheduler_service import SchedulerService
    from ash_industry.agent_layer.session.session_protocol import SessionRepo
    from ash_industry.core.procedures.procedures_store import ProcedureStore
    from ash_industry.core.scheduler.notice_store import PendingNoticeStore
    from ash_industry.core.workflow.workflow_store import WorkflowStore
    from ash_industry.core.skills.skills_registry import SkillRegistry
    from ash_industry.core.multi_agent.factory import AgentDefinition
    from ash_industry.core.procedures.learner import ProcedureLearner
    from ash_industry.core.policy.capability import CapabilityIssuer
    from ash_industry.app.extension_watcher import ExtensionWatcher
    from ash_industry.core.budget.budget_ledger import BudgetLedger
    from ash_industry.core.notify.discord_voice import DiscordVoice
    from ash_industry.core.tools.tools_registry import ToolRegistry
    from ash_industry.app.extension_loader import ExtensionContext
    from ash_industry.memory.memory_service import MemoryService
    from ash_industry.model_layer.model_types import ModelConfig
    from ash_industry.core.plugins.runner import PluginRunner
    from ash_industry.model_layer.embeddings import Embedder
    from ash_industry.core.notify.webpush import PushStore
    from ash_industry.core.policy.mcp_gate import McpGate
    from ash_industry.ash_config import AshSettings
    from ash_industry.core.notify import Notify

logger = get_logger(__name__)

ExternalParts = tuple["ExternalEventInbox | None", "ExternalEventPoller | None", "ExternalTrigger | None"]


class InfraBuilder:
    """build() 한 번이 앱 전체를 조립한다. 각 build_* 는 기능 하나를 맡고 테스트에서 따로 부를 수 있다."""

    def __init__(self, settings: "AshSettings") -> None:
        self._settings = settings
        self._mcp_gate: McpGate | None = None

    def build(self) -> AppAssembly:
        """기동 순서: 도구, 모델, 메모리, 세션 저장소, 보안, 절차, 확장, 스케줄러, 앱 상태, 에이전트, 명령."""
        settings = self._settings
        capability = self.build_capability()
        tool_registry = self.build_tool_registry(capability)
        model_config = self.build_model_config()
        from ash_industry.core.skills.skills_registry import SkillRegistry

        # 스킬 레지스트리는 절차 기억(읽기 전용)으로 노출되므로 메모리보다 먼저 만든다
        skill_registry = SkillRegistry()
        memory = self.build_memory(model_config, skill_registry)
        from ash_industry.core.tools.task_pattern import TaskPatternTool
        from ash_industry.core.tools.episodes import RecallEpisodesTool

        # 작업 패턴 저장과 일화 회상은 메모리가 있어야 해서 메모리 다음에 등록한다. 모든 에이전트가 쓴다
        tool_registry.register(TaskPatternTool(memory))
        tool_registry.register(RecallEpisodesTool(memory))
        session_repo = self.build_session_repo()

        from ash_industry.core.policy.authenticator import NoAuthAuthenticator
        from ash_industry.core.policy.validator import DefaultInputValidator
        from ash_industry.core.policy.auto_approve import AutoApproveStore
        from ash_industry.core.policy.approval_rules import ApprovalRules
        from ash_industry.core.policy.pipeline import SecurityPipeline
        from ash_industry.core.policy.sandbox import DefaultSandbox
        from ash_industry.core.policy.policy import AllowAllPolicy

        # 승인 기억은 앱에 하나. web 의 세션별 sandbox 도 같은 규칙 파일을 본다
        approval_rules = ApprovalRules(settings.security.approvals_path)
        # MCP 도구 정책 문도 앱에 하나. 로더가 도구를 색인하고 세션별 sandbox 가 같은 문에 묻는다
        self._mcp_gate = self.build_mcp_gate() if settings.mcp_servers else None
        # 결정 기록도 앱에 하나. 모든 sandbox 와 성찰 세션이 같은 파일에 쓴다
        from ash_industry.core.policy.decision_log import DecisionLog

        self._decision_log = DecisionLog(path=settings.security.decision_log_path)
        sandbox = DefaultSandbox(
            dangerous_patterns=settings.security.dangerous_commands,
            require_approval_for=settings.security.require_approval_for,
            approval_rules=approval_rules,
            mcp_gate=self._mcp_gate,
            decision_log=self._decision_log,
            no_always_tools=settings.security.no_always_tools,
            hard_blocked_tools=settings.security.hard_blocked_tools,
        )
        pipeline = SecurityPipeline(
            validator=DefaultInputValidator(max_length=settings.security.input_max_length),
            authenticator=NoAuthAuthenticator(),
            policy=AllowAllPolicy(),
            sandbox=sandbox,
        )
        from ash_industry.core.plugins.runner import PluginRunner

        plugin_runner = PluginRunner()
        procedure_store, procedure_learner = self.build_procedures(model_config, memory)
        agent_defs = asyncio.run(
            self.load_extensions(session_repo, tool_registry, skill_registry, plugin_runner, procedure_store)
        )
        budget = self.build_budget()
        # auto mode 저장소는 앱에 하나. 대화 세션의 sandbox 와 스케줄러의 무인 실행이 같은 값을 본다
        auto_approve = AutoApproveStore(settings.security.auto_approve_path)
        scheduler = self.build_scheduler(
            session_repo, tool_registry, model_config, plugin_runner, skill_registry, budget, auto_approve.enabled,
            capability,
        )
        if scheduler is not None:
            from ash_industry.core.slash.schedule_cmd import make_schedule_handler
            from ash_industry.core.scheduler.classify import make_llm_classifier
            from ash_industry.core.scheduler.tool import ScheduleTool

            # 말로 "1분 뒤에 알려줘" 해도 /schedule 과 같은 일정이 생기게
            tool_registry.register(ScheduleTool(make_schedule_handler(scheduler, make_llm_classifier(model_config))))
            from ash_industry.core.goals.goals_store import GoalStore
            from ash_industry.core.goals.runner import GoalRunner
            from ash_industry.core.goals.tool import GoalTool

            # 맡긴 목표는 스케줄러가 차례를 돌린다. 도구와 러너가 같은 저장소를 본다
            goals = GoalStore()
            scheduler.set_goal_runner(GoalRunner(goals))
            tool_registry.register(GoalTool(goals, scheduler))

        # open loop 과 사용자 모델 저장소는 앱에 하나(모든 세션과 daemon 이 공유). 확장 도구도 약속을 남겨 먼저 만든다
        openloop_store = self.build_openloop_store() if settings.thought.enabled else None
        extensions = self.build_agent_tools(memory, openloop_store)
        ctx = AppContext(
            session_repo=session_repo,
            tool_registry=tool_registry,
            settings=settings,
            agent_tools=extensions.agent_tools,
            extension_commands=extensions.commands,
            mcp_gate=self._mcp_gate,
            auto_approve=auto_approve,
        )
        user_model_store = (
            self.build_user_model_store() if settings.thought.enabled and settings.user_model.enabled else None
        )
        from ash_industry.core.proactive import ActivityClock, FeedbackLearner

        # 외부 이벤트 소스는 트리거 합성보다 먼저 만든다
        external_inbox, external_poller, external_trigger = self.build_external()
        activity_clock = ActivityClock()
        feedback_learner = FeedbackLearner(base_threshold=settings.proactive.effective_threshold())
        ctx.activity_clock = activity_clock
        ctx.external_trigger = external_trigger
        ctx.reflection_trigger = self.build_reflection_trigger(activity_clock, external_trigger)
        ctx.feedback_learner = feedback_learner
        ctx.external_inbox = external_inbox
        ctx.external_poller = external_poller
        ctx.extension_watcher = self.build_extension_watcher(tool_registry, skill_registry, plugin_runner)
        ctx.memory = memory
        ctx.push_store = self.build_push_store()
        ctx.notifier = self.build_notifier(ctx.push_store)
        ctx.procedure_learner = procedure_learner
        # TUI 모드엔 화면 방송이 없다. 외부 채널이 있으면 스케줄 결과가 거기로 간다(web 은 기동 시 fan_out 으로 덮는다)
        if scheduler is not None and ctx.notifier is not None:
            scheduler.set_notifier(ctx.notifier)
        ctx.scheduler = scheduler
        ctx.notice_store = self.build_notice_store() if scheduler is not None else None
        ctx.workflow_store = self.build_workflow_store()

        services = AppServices(
            pipeline=pipeline,
            plugin_runner=plugin_runner,
            skill_registry=skill_registry,
            sandbox=sandbox,
            approval_rules=approval_rules,
            memory=memory,
            model_config=model_config,
            activity_clock=activity_clock,
            procedure_learner=procedure_learner,
            openloop_store=openloop_store,
            user_model_store=user_model_store,
            external_inbox=external_inbox,
            budget=budget,
            decision_log=self._decision_log,
            capability=capability,
        )
        orchestration = self.build_subagents(ctx, services, agent_defs)
        self.register_commands(ctx, services, procedure_store, agent_defs, orchestration)
        profile = AgentProfile.main(settings, model_config, feedback_learner)
        agents = AgentRegistry.load(ctx, services, profile, settings.team.dir)
        # 에이전트가 둘 이상이면 서로 묻는 도구. 받는 쪽 세션은 기본으로 레지스트리가 열고 Web 이 기동 때 바꾼다
        if len(agents.ids()) > 1:
            from ash_industry.app.agent_conversation import AskAgentTool

            tool_registry.register(AskAgentTool(agents, agents.open_peer_session))
        if scheduler is not None:
            scheduler.set_agent_resolver(agents.task_agent)
        return AppAssembly(
            ctx=ctx, services=services, profile=profile, sessions=agents.builder(MAIN_AGENT_ID), agents=agents
        )

    def build_capability(self) -> "CapabilityIssuer":
        """승인된 호출에 서명할 발급기. effector 를 쓰면 설정의 서명키가 필요하고, 아니면 기동 때 만든 키로 충분하다."""
        from ash_industry.core.policy.capability import CapabilityIssuer, generate_keys

        cfg = self._settings.effector
        if cfg.signing_key is not None and cfg.signing_key.get_secret_value():
            return CapabilityIssuer(cfg.signing_key.get_secret_value(), ttl_sec=cfg.token_ttl_sec)
        if cfg.url:
            raise RuntimeError(
                "ASH_EFFECTOR__URL 이 있으면 ASH_EFFECTOR__SIGNING_KEY 가 필요하다. "
                "`python -m ash_industry.effector keygen` 으로 만든다"
            )
        signing, _ = generate_keys()
        return CapabilityIssuer(signing, ttl_sec=cfg.token_ttl_sec)

    def build_tool_registry(self, capability: "CapabilityIssuer | None" = None) -> "ToolRegistry":
        """셸과 파일 도구 일곱은 effector(url 이 있으면 원격) 아니면 capability 에 묶인 로컬 도구.

        발급기가 없으면(테스트, 옛 조립) 묶지 않는다.
        """
        from ash_industry.core.tools.tools_registry import AshTool, ToolRegistry
        from ash_industry.core.tools.builtin.web_search import WebSearchTool
        from ash_industry.core.tools.builtin.web_fetch import WebFetchTool
        from ash_industry.effector.effector_cli import build_registry

        registry = ToolRegistry()
        cfg = self._settings.effector
        tools: list[AshTool] = []
        if cfg.url and capability is not None:
            from ash_industry.effector.effector_client import EffectorClient, remote_tools

            key = cfg.access_key.get_secret_value() if cfg.access_key is not None else None
            client = EffectorClient(cfg.url, timeout_sec=cfg.timeout_sec, access_key=key)
            tools.extend(asyncio.run(remote_tools(client)))
            logger.info(f"[Effector] {len(tools)} tools from {cfg.url}")
        else:
            from ash_industry.core.policy.capability import CapabilityVerifier
            from ash_industry.core.tools.bound_tool import BoundTool

            verifier = CapabilityVerifier(capability.verify_key) if capability is not None else None
            tools.extend(BoundTool(t, verifier) if verifier is not None else t for t in build_registry().list_all())
        tools.extend((WebSearchTool(), WebFetchTool()))
        for tool in tools:
            registry.register(tool)
        return registry

    def build_agent_tools(
        self, memory: "MemoryService | None" = None, loops: "OpenLoopStore | None" = None
    ) -> "ExtensionContext":
        """확장 디렉터리의 패키지가 에이전트 전용 도구와 슬래시 명령을 등록한다. main 의 레지스트리에는 넣지 않는다."""
        from ash_industry.app.extension_loader import ExtensionContext, ExtensionLoader
        from ash_industry.core.tools.tools_registry import ToolRegistry

        ext = ExtensionContext(
            agent_tools=ToolRegistry(), memory=memory, loops=loops,
            mcp_audit=self._mcp_gate.audit if self._mcp_gate is not None else None,
        )
        ExtensionLoader(self._settings.plugin.extensions_dir).load(ext)
        return ext

    def build_model_config(self) -> "ModelConfig":
        from ash_industry.model_layer.model_types import ModelConfig

        llm = self._settings.llm
        return ModelConfig(
            provider=llm.provider,
            model=llm.model,
            api_key=llm.api_key.get_secret_value() if llm.api_key else None,
            base_url=llm.base_url,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
        )

    def build_memory(self, model_config: "ModelConfig", skill_registry: "SkillRegistry") -> "MemoryService":
        """임베딩, 항목과 작업 기억 저장소(in_memory 또는 Postgres), 요약과 사실 추출을 단 메모리 서비스."""
        from ash_industry.memory.consolidation.semantic_extract import llm_fact_extractor
        from ash_industry.memory.retrieval.coverage_extract import llm_entity_extractor
        from ash_industry.memory.long_term.procedural import SkillRegistryProcedures
        from ash_industry.app.agent_profile import thought_model_config
        from ash_industry.app.agent_registry import load_agent_specs
        from ash_industry.memory.memory_service import MemoryService
        from ash_industry.memory.retrieval import ScoringParams

        settings = self._settings
        mcfg = settings.memory
        embedder = self.build_embedder()
        from ash_industry.memory.stores.store_protocol import ItemStore
        from ash_industry.memory.working.state import WorkingStore

        item_store: ItemStore
        working_store: WorkingStore
        if mcfg.backend == "in_memory":
            from ash_industry.memory.working.in_memory import InMemoryWorkingStore
            from ash_industry.memory.stores.in_memory import InMemoryItemStore

            item_store = InMemoryItemStore()
            working_store = InMemoryWorkingStore()
        else:
            dsn = mcfg.postgres_dsn or settings.session.postgres_dsn
            if not dsn:
                raise ValueError("ASH_MEMORY__POSTGRES_DSN 또는 ASH_SESSION__POSTGRES_DSN 설정 필요")
            from ash_industry.memory.working.postgres import PostgresWorkingStore
            from ash_industry.memory.stores.postgres import PostgresItemStore

            item_store = PostgresItemStore(dsn=dsn, dimensions=embedder.dimensions if embedder else 0)
            working_store = PostgresWorkingStore(dsn=dsn)

        return MemoryService(
            item_store,
            working_store,
            extractor=llm_fact_extractor(model_config),
            procedures=SkillRegistryProcedures(skill_registry),
            # 정본은 team/<id>.yaml 이다. 에이전트 레지스트리도 같은 파일을 읽는다
            # ponytail: main 은 정의 파일이 없어 기본 정책(자기 것만)이다, 열어야 하면 설정에 memory 를 둔다
            policies={agent_id: spec.memory for agent_id, spec in load_agent_specs(settings.team.dir).items()},
            stm_turns=mcfg.stm_turns,
            stm_max_age_hours=mcfg.stm_max_age_hours,
            inject_limit=mcfg.recall_limit,
            fixed_facts=mcfg.fixed_facts,
            importance_threshold=mcfg.importance_threshold,
            scoring=ScoringParams(
                recency_half_life_hours=mcfg.recency_half_life_hours,
                importance_half_life_hours=mcfg.importance_half_life_days * 24,
            ),
            interference_threshold=mcfg.interference_threshold,
            embedder=embedder,
            min_similarity=mcfg.min_similarity,
            coverage=llm_entity_extractor(
                thought_model_config(settings.thought, model_config).model_copy(update={"temperature": 0.0})
            ) if mcfg.coverage_recall else None,
            timeline=mcfg.timeline_recall,
        )

    def build_session_repo(self) -> "SessionRepo":
        scfg = self._settings.session
        if scfg.persistence_backend == "postgres":
            from ash_industry.agent_layer.session.postgres import PostgresSessionRepo

            if not scfg.postgres_dsn:
                raise ValueError("ASH_SESSION__POSTGRES_DSN must be set when persistence_backend=postgres")
            return PostgresSessionRepo(dsn=scfg.postgres_dsn)
        from ash_industry.agent_layer.session.jsonl import JsonlSessionRepo

        return JsonlSessionRepo(sessions_root=scfg.sessions_dir)

    def build_procedures(
        self, model_config: "ModelConfig", memory: "MemoryService | None" = None
    ) -> tuple["ProcedureStore", "ProcedureLearner | None"]:
        from ash_industry.core.procedures import ProcedureLearner, ProcedureStore, llm_distiller, llm_reflector

        pcfg = self._settings.procedures
        store = ProcedureStore(pcfg.dir)
        learner = (
            ProcedureLearner(
                store, llm_distiller(model_config), min_tool_calls=pcfg.min_tool_calls, memory=memory,
                reflector=llm_reflector(model_config) if pcfg.reflect else None,
            )
            if pcfg.enabled
            else None
        )
        if learner is not None and memory is not None:
            # consolidate(세션 종료, 유휴 틱) 끝에 EDM 에서 절차를 정제한다
            memory.attach_refiner(learner.refine)
        return store, learner

    def build_mcp_gate(self) -> "McpGate":
        from ash_industry.core.policy.mcp_policy_store import McpPolicyStore
        from ash_industry.core.policy.mcp_audit import McpAudit
        from ash_industry.core.policy.mcp_gate import McpGate

        security = self._settings.security
        return McpGate(McpPolicyStore(security.mcp_policy_path), McpAudit(security.mcp_audit_path))

    async def load_extensions(
        self,
        session_repo: "SessionRepo",
        tool_registry: "ToolRegistry",
        skill_registry: "SkillRegistry",
        plugin_runner: "PluginRunner",
        procedure_store: "ProcedureStore",
    ) -> list["AgentDefinition"]:
        """기본 세션, 사용자 도구, 스킬, 승인된 절차, 플러그인, MCP 를 싣고 서브 에이전트 정의를 돌려준다."""
        settings = self._settings
        # 개발 중 고정 세션 유지. 추후 UUID 방식으로 교체 예정
        await session_repo.create(session_id="default")

        tools_dir = Path(settings.plugin.tools_dir).expanduser()
        if tools_dir.exists():
            from ash_industry.core.tools.tools_loader import ToolLoader

            await ToolLoader(tool_registry).load_directory(str(tools_dir))

        skills_dir = Path(settings.plugin.skills_dir).expanduser()
        if skills_dir.exists():
            await skill_registry.load_directory(str(skills_dir))

        # 승인된 절차 → procedure_<name> 도구 + /<name> 스킬. 저장소가 비어 있으면 아무것도 안 한다
        if settings.procedures.enabled:
            from ash_industry.core.procedures import register_approved

            names = register_approved(procedure_store, tool_registry, skill_registry)
            if names:
                logger.info(f"[Procedures] {len(names)} approved procedure(s) registered as tools")

        plugins_dir = Path(settings.plugin.plugins_dir).expanduser()
        if plugins_dir.exists():
            from ash_industry.core.plugins.plugins_loader import PluginLoader

            await PluginLoader(plugin_runner).load_directory(str(plugins_dir))

        if settings.mcp_servers:
            from ash_industry.core.tools.mcp_loader import MCPToolLoader

            await MCPToolLoader(tool_registry, gate=self._mcp_gate).load_servers(settings.mcp_servers)

        # 서브 세션은 첫 위임 때 부모 세션 기준으로 만든다(AgentFactory.node_for)
        if settings.agents.enabled:
            from ash_industry.core.multi_agent.multi_agent_loader import load_agent_definitions

            return load_agent_definitions(settings.agents.agents_dir)
        return []

    def build_extension_watcher(
        self, tool_registry: "ToolRegistry", skill_registry: "SkillRegistry", plugin_runner: "PluginRunner"
    ) -> "ExtensionWatcher | None":
        """plugin.watch_files 가 켜져 있으면 기동 때 있던 도구, 스킬, 플러그인 디렉터리를 지켜본다."""
        pcfg = self._settings.plugin
        if not pcfg.watch_files:
            return None
        from ash_industry.core.plugins.plugins_loader import PluginLoader
        from ash_industry.app.extension_watcher import ExtensionWatcher
        from ash_industry.core.tools.tools_loader import ToolLoader

        candidates = {
            pcfg.tools_dir: ToolLoader(tool_registry).load_directory,
            pcfg.skills_dir: skill_registry.load_directory,
            pcfg.plugins_dir: PluginLoader(plugin_runner).load_directory,
        }
        # ponytail: 기동 뒤에 만든 디렉터리는 지켜보지 않는다, 필요해지면 부모 디렉터리를 지켜본다
        reloaders = {d: fn for d, fn in candidates.items() if Path(d).expanduser().is_dir()}
        return ExtensionWatcher(reloaders) if reloaders else None

    def build_scheduler(
        self,
        session_repo: "SessionRepo",
        tool_registry: "ToolRegistry",
        model_config: "ModelConfig",
        plugin_runner: "PluginRunner",
        skill_registry: "SkillRegistry",
        budget: "BudgetLedger | None" = None,
        auto_approve: "Callable[[str], bool] | None" = None,
        capability: "CapabilityIssuer | None" = None,
    ) -> "SchedulerService | None":
        """croniter 가 없으면 서비스의 루프가 조용히 건너뛴다."""
        scfg = self._settings.scheduler
        if not scfg.enabled:
            return None
        from ash_industry.core.scheduler.scheduler_service import SchedulerService
        from ash_industry.core.scheduler.scheduler_loader import load_tasks

        return SchedulerService(
            tasks=load_tasks(scfg.schedules_dir),
            session_repo=session_repo,
            tool_registry=tool_registry,
            model=model_config,
            schedules_dir=scfg.schedules_dir,
            plugin_runner=plugin_runner,
            skill_registry=skill_registry,
            dangerous_patterns=self._settings.security.dangerous_commands,
            mcp_gate=self._mcp_gate,
            budget=budget,
            decision_log=self._decision_log,
            auto_approve=auto_approve,
            capability=capability,
            hard_blocked_tools=self._settings.security.hard_blocked_tools,
        )

    def build_budget(self) -> "BudgetLedger | None":
        """하루 비용 상한이 0 이면 원장을 두지 않는다(적지도 막지도 않는다)."""
        cfg = self._settings.budget
        if cfg.daily_usd <= 0:
            return None
        from ash_industry.core.budget.budget_ledger import BudgetLedger

        ledger = BudgetLedger(daily_usd=cfg.daily_usd, path=cfg.path)
        logger.info(f"[Budget] daily limit ${cfg.daily_usd:.2f} per agent, ledger {cfg.path}")
        return ledger

    def build_embedder(self) -> "Embedder | None":
        """메모리 의미 검색과 같은 약속 판정이 함께 쓰는 임베딩. ASH_MEMORY__EMBEDDING_* 설정 하나를 따른다."""
        from ash_industry.model_layer.embeddings import build_embedder

        settings = self._settings
        mcfg = settings.memory
        return build_embedder(
            mcfg.embedding_provider,
            model=mcfg.embedding_model,
            dimensions=mcfg.embedding_dimensions,
            api_key=(mcfg.embedding_api_key or settings.llm.api_key or SecretStr("")).get_secret_value() or None,
            base_url=mcfg.embedding_base_url,
        )

    def persistence_dsn(self, explicit: str | None) -> str | None:
        """저장소별 DSN. 비우면 세션, 메모리 DSN 순으로 물려받는다."""
        settings = self._settings
        return explicit or settings.session.postgres_dsn or settings.memory.postgres_dsn

    def build_notice_store(self) -> "PendingNoticeStore":
        """기본 메모리. postgres 는 DSN 이 없으면 알리고 메모리로 물러선다."""
        from ash_industry.core.scheduler.notice_store import PendingNoticeStore

        cfg = self._settings.scheduler
        if cfg.notice_backend == "postgres":
            dsn = self.persistence_dsn(cfg.postgres_dsn)
            if dsn:
                from ash_industry.core.scheduler.notice_postgres_store import PostgresPendingNoticeStore

                return PostgresPendingNoticeStore(dsn=dsn)
            logger.warning("[Scheduler] notice_backend=postgres 이지만 DSN 이 없어 알림 보류 큐를 메모리에 둔다")
        return PendingNoticeStore()

    def build_workflow_store(self) -> "WorkflowStore":
        """기본 메모리. postgres 는 DSN 이 없으면 알리고 메모리로 물러선다."""
        from ash_industry.core.workflow.workflow_store import WorkflowStore

        cfg = self._settings.workflow
        if cfg.backend == "postgres":
            dsn = self.persistence_dsn(cfg.postgres_dsn)
            if dsn:
                from ash_industry.core.workflow.workflow_postgres_store import PostgresWorkflowStore

                return PostgresWorkflowStore(dsn=dsn)
            logger.warning("[Workflow] backend=postgres 이지만 DSN 이 없어 위임과 작업 기록을 메모리에 둔다")
        return WorkflowStore()

    def build_openloop_store(self) -> "OpenLoopStore":
        """기본 jsonl. postgres 는 dsn 이 없으면 session/memory DSN 으로, 그래도 없으면 jsonl 로 물러선다."""
        settings = self._settings
        cfg = settings.openloop
        embedder = self.build_embedder()
        if cfg.backend == "in_memory":
            from ash_industry.agent_layer.openloop import InMemoryOpenLoopStore

            return InMemoryOpenLoopStore(embedder)
        if cfg.backend == "postgres":
            dsn = self.persistence_dsn(cfg.postgres_dsn)
            if dsn:
                from ash_industry.agent_layer.openloop import PostgresOpenLoopStore

                return PostgresOpenLoopStore(dsn=dsn, embedder=embedder)
        from ash_industry.agent_layer.openloop import JsonlOpenLoopStore

        return JsonlOpenLoopStore(path=cfg.path, embedder=embedder)

    def build_user_model_store(self) -> "UserModelStore":
        cfg = self._settings.user_model
        if cfg.backend == "in_memory":
            from ash_industry.agent_layer.usermodel import InMemoryUserModelStore

            return InMemoryUserModelStore()
        from ash_industry.agent_layer.usermodel import JsonlUserModelStore

        return JsonlUserModelStore(path=cfg.path)

    def build_external(self) -> ExternalParts:
        """외부 이벤트 소스 → (inbox, poller, trigger). 꺼져 있거나 소스가 없으면 (None, None, None)."""
        settings = self._settings
        cfg = settings.external
        if not cfg.enabled:
            return None, None, None
        from ash_industry.core.external import (
            ExternalEventInbox,
            ExternalEventPoller,
            InMemorySeenStore,
            JsonlSeenStore,
            SeenStore,
            build_mcp_sources,
            load_source_specs,
        )

        specs = load_source_specs(cfg.sources_dir)
        sources = build_mcp_sources(specs, settings.mcp_servers, detail_max_chars=cfg.detail_max_chars)
        if not sources:
            return None, None, None
        from ash_industry.core.proactive import ExternalTrigger

        seen: SeenStore
        if cfg.seen_backend == "in_memory":
            seen = InMemorySeenStore(ttl_sec=cfg.seen_ttl_sec, max_keys=cfg.seen_max_keys)
        else:
            seen = JsonlSeenStore(path=cfg.seen_path, ttl_sec=cfg.seen_ttl_sec, max_keys=cfg.seen_max_keys)
        inbox = ExternalEventInbox(maxlen=cfg.inbox_max_events, seen=seen)
        trigger = ExternalTrigger()
        poller = ExternalEventPoller(
            sources,  # type: ignore[arg-type]  # McpToolSource 목록을 ExternalSource 목록으로 넘긴다(list 불변성)
            inbox,
            seen,
            trigger=trigger,
            max_events_per_tick=cfg.max_events_per_tick,
        )
        logger.info(f"[ExternalTrigger] {len(sources)} source(s) loaded from {cfg.sources_dir}")
        return inbox, poller, trigger

    def build_reflection_trigger(
        self, activity_clock: "ActivityClock", external_trigger: "ExternalTrigger | None" = None
    ) -> "ReflectionTrigger":
        """interval / idle / both. 외부 소스가 있으면 어떤 모드든 외부 트리거와 합성해 외부 이벤트로도 깬다."""
        from ash_industry.core.proactive import AnyTrigger, IdleTrigger, IntervalTrigger

        pcfg = self._settings.proactive
        interval = IntervalTrigger(pcfg.daemon_interval_sec)
        idle = IdleTrigger(activity_clock, pcfg.daemon_idle_sec)
        base: ReflectionTrigger
        if pcfg.daemon_trigger == "idle":
            base = idle
        elif pcfg.daemon_trigger == "both":
            base = AnyTrigger([interval, idle])
        else:
            base = interval
        if external_trigger is None:
            return base
        return AnyTrigger([base, external_trigger])

    def build_push_store(self) -> "PushStore | None":
        """앱 Web Push 구독 저장소. VAPID 키 둘과 subject, Postgres 세션 저장소가 다 있을 때만."""
        cfg, session = self._settings.notify, self._settings.session
        keys = cfg.webpush_vapid_public_key and cfg.webpush_vapid_private_key is not None and cfg.webpush_subject
        if not keys:
            return None
        if session.persistence_backend != "postgres" or not session.postgres_dsn:
            logger.info("[Notify] web push off: 구독을 둘 Postgres 세션 저장소가 없다")
            return None
        from ash_industry.core.notify.webpush import PushStore

        return PushStore(session.postgres_dsn)

    def build_notifier(self, push_store: "PushStore | None" = None) -> "Notify | None":
        """채널 설정이 하나도 없으면 None(기존 동작 그대로). 여럿이면 모두에 보낸다."""
        cfg = self._settings.notify
        from ash_industry.core.notify import (
            KIND_TYPES,
            discord_notifier,
            fan_out,
            only_kinds,
            slack_notifier,
            with_agents,
        )
        from ash_industry.core.notify import Delivery, SentStore

        # 채널 셋이 보낸 키 파일 하나를 같이 쓴다. 키에 채널이 들어 있어 섞이지 않는다
        delivery = Delivery(SentStore(cfg.sent_path), clock=time.time, retries=cfg.retries)
        channels = []
        if cfg.slack_webhook_url is not None:
            channels.append(slack_notifier(cfg.slack_webhook_url.get_secret_value(), delivery=delivery))
            logger.info("[Notify] slack channel enabled")
        if cfg.discord_webhook_url is not None:
            text = discord_notifier(cfg.discord_webhook_url.get_secret_value(), delivery=delivery)
            voice = self.build_discord_voice()
            if voice is None:
                channels.append(text)
            else:
                from ash_industry.core.notify.discord_voice import voice_first

                types = {KIND_TYPES[k] for k in cfg.discord_voice_kinds if k in KIND_TYPES}
                channels.append(voice_first(voice, types, text))
            logger.info("[Notify] discord channel enabled" + (" (voice first)" if voice is not None else ""))
        if push_store is not None and cfg.webpush_vapid_private_key is not None:
            from ash_industry.core.notify.webpush import pywebpush_sender, webpush_notifier

            send = pywebpush_sender(cfg.webpush_vapid_private_key.get_secret_value(), cfg.webpush_subject)
            channels.append(webpush_notifier(push_store, send, delivery))
            logger.info("[Notify] web push channel enabled")
        if not channels:
            return None
        notify = channels[0] if len(channels) == 1 else fan_out(*channels)
        return only_kinds(cfg.kinds, with_agents(self.agent_identities(), notify))

    def build_discord_voice(self) -> "DiscordVoice | None":
        """봇 토큰, 서버, 사용자 id 가 다 있고 TTS 와 discord.py 가 준비되면 음성. 하나라도 없으면 None(글로만)."""
        cfg = self._settings.notify
        if cfg.discord_bot_token is None or cfg.discord_guild_id is None or cfg.discord_user_id is None:
            return None
        import importlib.util

        if importlib.util.find_spec("discord") is None:
            logger.warning("[Notify] discord voice off, text only: uv sync --extra discord 가 필요하다")
            return None
        try:
            from ash_industry.core.notify.discord_voice import DiscordGateway, DiscordVoice
            from ash_industry.voice.voice_service import VoiceService
            from ash_industry.voice.speech_text import speech_text

            v = self._settings.voice
            tts = VoiceService.from_config(
                stt_provider="browser",
                tts_provider=cfg.discord_tts_provider,
                tts_options=v.tts_options(cfg.discord_tts_provider),
                english_tts_provider=v.english_tts_provider,
                english_tts_options=v.english_tts_options(),
            )
        except Exception as exc:
            logger.warning(f"[Notify] discord voice off, text only: {exc}")
            return None

        async def synthesize(text: str) -> bytes:
            return await tts.synthesize(text, v.tts_lang)

        gateway = DiscordGateway(cfg.discord_bot_token.get_secret_value(), cfg.discord_guild_id)
        return DiscordVoice(gateway, cfg.discord_user_id, synthesize, speech_text)

    def agent_identities(self) -> dict[str, tuple[str, str, str]]:
        """에이전트 id → (이름, 아바타 주소, 주색). 정의 파일을 읽는 곳은 load_agent_specs 하나다."""
        from ash_industry.app.agent_registry import load_agent_specs
        from ash_industry.memory.scope import MAIN_AGENT

        base = self._settings.notify.avatar_base_url.rstrip("/")
        brands = {MAIN_AGENT: (self._settings.brand.name, self._settings.brand.palette.primary)}
        brands.update({
            agent_id: (spec.name, spec.palette.primary)
            for agent_id, spec in load_agent_specs(self._settings.team.dir).items()
        })
        return {
            agent_id: (name, f"{base}/{agent_id}.png" if base else "", color)
            for agent_id, (name, color) in brands.items()
        }

    def build_subagents(
        self, ctx: AppContext, services: AppServices, agent_defs: list["AgentDefinition"]
    ) -> "OrchestrationService | None":
        """정의마다 위임 도구를 등록하고, 하나라도 실리면 orchestrate 도구까지. 팩토리 하나를 모든 정의가 공유한다."""
        settings = self._settings
        if not settings.agents.enabled or not agent_defs:
            return None
        from ash_industry.core.multi_agent.multi_agent_service import OrchestrationService, load_supervisor_prompt
        from ash_industry.core.multi_agent.orchestrate_tool import OrchestrateTool
        from ash_industry.core.multi_agent.factory import AgentFactory

        builder = SubagentBuilder(ctx, services, ctx.tool_registry)
        factory = AgentFactory(build_session=builder.build_session, session_repo=ctx.session_repo)
        loaded: list[AgentDefinition] = []
        for definition in agent_defs:
            try:
                tool = builder.node_tool(definition, factory)
                # 최상위 에이전트의 기능 담당은 그 에이전트만 맡긴다. 팀 전용 풀에 두면 main 의 전체 도구에는 안 보인다
                pool = ctx.agent_tools if definition.parent and ctx.agent_tools is not None else ctx.tool_registry
                pool.register(tool)
                loaded.append(definition)
                logger.info(f"[AgentLoader] Loaded agent: {definition.name} (tool: {tool.name})")
            except Exception as exc:
                logger.info(f"[AgentLoader] Failed to load agent '{definition.name}': {exc}")
        if not loaded:
            return None
        # 오케스트레이션: 메인 LLM 이 패턴을 고르는 도구. /orchestrate 는 명령 등록에서
        orchestration = OrchestrationService(
            loaded,
            factory,
            services.memory,
            supervisor_prompt=load_supervisor_prompt(settings.agents.supervisor_prompt),
        )
        ctx.tool_registry.register(OrchestrateTool(orchestration))
        logger.info(f"[AgentLoader] orchestrate tool ready ({len(loaded)} agent(s))")
        return orchestration

    def register_commands(
        self,
        ctx: AppContext,
        services: AppServices,
        procedure_store: "ProcedureStore",
        agent_defs: list["AgentDefinition"],
        orchestration: "OrchestrationService | None",
    ) -> None:
        """슬래시 명령 디스패처를 만들고, 켜진 기능의 명령만 등록한다."""
        from ash_industry.core.slash.remember_cmd import make_remember_handler
        from ash_industry.core.slash.dispatcher import SlashCommandDispatcher
        from ash_industry.core.scheduler.classify import make_llm_classifier

        settings = self._settings
        model_config = services.model_config
        memory = services.memory
        session_repo = ctx.session_repo
        tool_registry = ctx.tool_registry
        # "/schedule ~에" 항목을 등록할 때 알림/작업을 한 번 가른다
        dispatcher = SlashCommandDispatcher(
            scheduler=ctx.scheduler,
            schedule_classifier=make_llm_classifier(model_config),
            skill_registry=services.skill_registry,
        )
        ctx.dispatcher = dispatcher
        dispatcher.register_scoped(
            "remember",
            make_remember_handler(memory, session_repo),
            "내용 저장/검색/삭제 (list | search <키워드> | forget <id>)",
        )
        from ash_industry.core.slash.patterns_cmd import make_patterns_handler

        dispatcher.register_scoped(
            "patterns", make_patterns_handler(memory), "지금 에이전트의 작업 패턴 (forget <이름>)"
        )
        for command in ctx.extension_commands:
            dispatcher.register_scoped(command.name, command.handler, command.description)
        from ash_industry.core.goals.tool import GOAL_TOOL, GoalTool

        goal_tool = tool_registry.get(GOAL_TOOL)
        if isinstance(goal_tool, GoalTool):
            from ash_industry.core.slash.goal_cmd import make_goal_handler

            dispatcher.register_scoped(
                "goal", make_goal_handler(goal_tool), "지금 에이전트에게 계속 맡기는 목표 (<문장> | stop <문장>)"
            )
        if services.openloop_store is not None:
            from ash_industry.core.slash.openloop_cmd import make_openloop_handler

            dispatcher.register(
                "openloop",
                make_openloop_handler(services.openloop_store),
                "추적 중인 약속/미완 작업 (done <id> | dismiss <id>)",
            )
        if services.user_model_store is not None:
            from ash_industry.core.slash.usermodel_cmd import make_usermodel_handler
            from ash_industry.agent_layer.usermodel import UserModelBuilder

            dispatcher.register_scoped(
                "usermodel",
                make_usermodel_handler(
                    services.user_model_store,
                    UserModelBuilder(model_config),
                    memory,
                    build_source_limit=settings.user_model.build_source_limit,
                ),
                "증류된 사용자 모델 (build로 갱신)",
            )
        if settings.thought.enabled:
            from ash_industry.core.slash.journal_cmd import make_journal_handler
            from ash_industry.agent_layer.journal import ReflectionJournaler

            dispatcher.register_scoped(
                "journal",
                make_journal_handler(ReflectionJournaler(model_config, memory)),
                "자기 성찰 저널 (write로 작성)",
            )

        from ash_industry.core.slash.ops_cmd import (
            make_branch_handler,
            make_compact_handler,
            make_sessions_handler,
            make_tools_handler,
        )
        from ash_industry.core.slash.procedures_cmd import make_procedures_handler
        from ash_industry.core.slash.cleanup_cmd import make_cleanup_handler
        from ash_industry.core.slash.export_cmd import make_export_handler
        from ash_industry.core.slash.cost_cmd import make_cost_handler

        dispatcher.register("sessions", make_sessions_handler(session_repo), "저장된 세션 목록 표시")
        dispatcher.register_scoped(
            "branch", make_branch_handler(session_repo), "[session_id] 세션을 분기 (없으면 지금 세션)"
        )
        dispatcher.register("tools", make_tools_handler(tool_registry), "사용 가능한 도구 목록 표시")
        dispatcher.register_scoped(
            "procedures",
            make_procedures_handler(
                procedure_store,
                tool_registry,
                services.skill_registry,
                learner=services.procedure_learner,
                session_repo=session_repo,
            ),
            "이 에이전트가 학습한 절차 (approve <name> | reject <name> | show <name> | learn [session_id])",
        )
        dispatcher.register_scoped(
            "compact", make_compact_handler(model_config, session_repo, memory), "현재 세션을 요약해 장기 기억에 저장"
        )
        per_agent_sessions = {f"agent_{d.name}" for d in agent_defs if d.memory.stm == "per_agent"}
        dispatcher.register(
            "cleanup",
            make_cleanup_handler(session_repo, memory, keep_agent_sessions=per_agent_sessions),
            "옛 데이터와 시험 흔적 현황과 삭제 (agents | stm | tests, confirm 필요)",
        )
        if orchestration is not None:
            from ash_industry.core.slash.orchestrate_cmd import make_orchestrate_handler

            dispatcher.register_scoped(
                "orchestrate",
                make_orchestrate_handler(orchestration),
                "<pattern> [--agents a,b] [--promote] <작업>: 서브 에이전트들을 패턴으로 조율",
            )
        dispatcher.register_scoped("export", make_export_handler(session_repo), "현재 세션 대화 내보내기 (md | json)")
        dispatcher.register_scoped("cost", make_cost_handler(session_repo), "현재 세션 토큰 사용량·추정 비용 리포트")


def build_app(settings: "AshSettings") -> AppAssembly:
    """설정 하나로 앱 전체를 조립한다. TUI 와 Web 진입점이 부른다."""
    return InfraBuilder(settings).build()
