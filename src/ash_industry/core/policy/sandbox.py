"""[core] 보안 파이프라인 Step 4 의 샌드박스 구현체(위험 명령 차단과 승인 흐름, 전부 허용)를 제공한다."""

import re
import fnmatch
from typing import Any
from collections.abc import Awaitable, Callable

from ash_industry.core.policy.approval_rules import (
    ApprovalRule,
    ApprovalRules,
    approval_detail,
    describe,
    suggest_pattern,
)
from ash_industry.core.policy.pipeline import ApprovalResult, Decision, PolicyResult, SandboxBlocked, SandboxProtocol
from ash_industry.ash_config import DEFAULT_DANGEROUS_COMMANDS
from ash_industry.core.policy.decision_log import DecisionLog
from ash_industry.core.policy.mcp_gate import McpGate
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

# 승인 콜백의 답. True/False 는 이번 한 번, "always" 는 제안된 패턴을 규칙으로 남긴다.
ApprovalChoice = bool | str
# (보일 한 줄, 이유, 항상 허용 패턴, 펼쳐 볼 전체 내용)
ApprovalCallback = Callable[[str, str, str, str], Awaitable[ApprovalChoice]]
ALWAYS = "always"
# 승인 창이 시간 안에 답을 받지 못했다. 거부와 같지만 사용자에게 다르게 알린다
TIMEOUT = "timeout"
DEFAULT_APPROVAL_TOOLS = ("bash", "write_file")
# 위험 패턴을 보는 인자. 셸 도구(bash)가 받는 명령이다. 파일 내용(write_file 의 content)은 보지 않는다
COMMAND_PARAM = "command"
# "항상 허용" 을 줄 수 없는 MCP 도구 종류. 저장되는 규칙이 "어떤 인자든" 이라 한 번의 승인이 영구 허용이 된다
NO_ALWAYS_MCP_KINDS = frozenset({"write", "unknown"})
HARD_BLOCKED_REASON = "설정(security.hard_blocked_tools)이 막은 도구. 승인으로도 열리지 않는다"


def matches_any(name: str, patterns: list[str]) -> bool:
    """도구 이름이 glob 목록 중 하나에 걸리는가. 순수 함수."""
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


class DefaultSandbox(SandboxProtocol):
    """Step 4: 실행 샌드박스.

    - 위험 명령어 패턴 차단
    - require_approval 툴 목록에 대해 Human-in-the-loop 승인 플로우
    - 승인 기억(approval_rules): 사용자가 "항상 허용"한 패턴은 다시 묻지 않는다
    """

    def __init__(
        self,
        dangerous_patterns: list[str] | None = None,
        require_approval_for: list[str] | None = None,
        approval_callback: ApprovalCallback | None = None,
        approval_rules: ApprovalRules | None = None,
        mcp_gate: McpGate | None = None,
        agent_id: str = "main",
        auto_approve: Callable[[], bool] | None = None,
        decision_log: DecisionLog | None = None,
        no_always_tools: list[str] | None = None,
        hard_blocked_tools: list[str] | None = None,
    ) -> None:
        # 모든 판정을 근거와 함께 남긴다. None 이면 남기지 않는다
        self._decision_log = decision_log
        # 결제, 발송, 삭제처럼 한 번의 승인이 규칙이 되면 안 되는 도구와, 승인으로도 열리지 않는 도구
        self._no_always = list(no_always_tools or [])
        self._hard_blocked = list(hard_blocked_tools or [])
        # None 이면 기본 목록, 빈 목록이면 차단을 끈다. 설정에서 []를 주면 그 뜻 그대로 따른다
        patterns = DEFAULT_DANGEROUS_COMMANDS if dangerous_patterns is None else dangerous_patterns
        self._patterns = [re.compile(p, re.IGNORECASE) for p in patterns]
        self._require_approval = set(
            DEFAULT_APPROVAL_TOOLS if require_approval_for is None else require_approval_for
        )
        self._approval_callback = approval_callback
        self._rules = approval_rules
        # MCP 도구는 정책 문이 먼저 본다(인자 고정, deny, 에이전트 제한, 시간당 상한). ask 면 아래 승인 흐름을 탄다
        self._mcp_gate = mcp_gate
        self._agent_id = agent_id
        # auto mode. 켜져 있으면 물을 호출을 묻지 않고 허용한다. 위험 명령과 정책 deny 는 그 앞에서 막힌다.
        # 매번 불러 읽으므로 HUD 에서 바꾸면 세션을 다시 만들지 않아도 바로 따른다
        self._auto_approve = auto_approve
        self.policy_reason = ""  # 마지막 "policy" 판정의 이유. 세션이 도구 결과에 싣는다

    async def approve(
        self,
        policy_result: PolicyResult,
        command: str,
    ) -> ApprovalResult:
        pattern = self.dangerous_pattern(command)
        if pattern is not None:
            raise SandboxBlocked(reason=f"Blocked by sandbox: dangerous pattern '{pattern}'", command=command)
        return ApprovalResult(approved=True)

    def dangerous_pattern(self, command: str) -> str | None:
        """command 에 걸리는 첫 위험 패턴. 없으면 None."""
        return next((p.pattern for p in self._patterns if p.search(command)), None)

    async def request_approval(
        self, command: str, reason: str, always_pattern: str = "", detail: str = "",
    ) -> ApprovalChoice:
        """Human-in-the-loop 승인 요청. approval_callback이 없으면 자동 거부."""
        if self._approval_callback:
            return await self._approval_callback(command, reason, always_pattern, detail)
        return False

    async def authorize(self, tool_name: str, params: dict[str, Any]) -> bool:
        return await self.decide(tool_name, params) == "allow"

    async def decide(self, tool_name: str, params: dict[str, Any]) -> Decision:
        """이 호출을 실행해도 되는가. 위험 명령 → 승인 불필요 → 기억된 규칙 → 사용자에게 질문 순으로 결정한다.

        규칙은 사용자가 승인 화면에서 "항상 허용"을 골랐을 때만 생긴다. 코드가 먼저 넓히지 않는다.
        판정과 그 근거(source)는 결정 기록에 남는다.
        """
        decision, source, mcp = await self._decide(tool_name, params)
        if self._decision_log is not None:
            self._decision_log.tool(self._agent_id, tool_name, params, decision, source, mcp=mcp)
        return decision

    async def _decide(self, tool_name: str, params: dict[str, Any]) -> tuple[Decision, str, bool]:
        """(판정, 근거, MCP 도구인가)."""
        if self.hard_blocked(tool_name):
            # 규칙, auto mode, 승인 어느 것보다 먼저. 사람이 허용해도 열리지 않는다
            self.policy_reason = HARD_BLOCKED_REASON
            return "blocked", "hard_blocked", False
        command = params.get(COMMAND_PARAM)
        if isinstance(command, str) and self.dangerous_pattern(command) is not None:
            # 승인과 "항상 허용" 규칙보다 먼저 본다. 사람이 bash 를 늘 허용해도 rm -rf / 는 나가지 않는다
            return "blocked", "dangerous", False
        verdict = self._mcp_gate.evaluate(self._agent_id, tool_name, params) if self._mcp_gate else None
        mcp = verdict is not None
        if verdict is not None and verdict.mode == "deny":
            self.policy_reason = verdict.reason
            return "policy", "mcp_deny", mcp
        if verdict is None and not self.is_approval_required(tool_name):
            return "allow", "no_approval_needed", mcp
        if verdict is not None and verdict.mode == "allow":
            return "allow", "mcp_allow", mcp
        if self._rules is not None and self._rules.allows(tool_name, params):
            return "allow", "rule", mcp
        if self.auto_mode():
            logger.info(f"[Sandbox] auto mode allowed '{tool_name}' for agent '{self._agent_id}'")
            if verdict is not None and self._mcp_gate is not None:
                self._mcp_gate.record_auto(self._agent_id, tool_name)
            return "allow", "auto", mcp
        offer = self._rules is not None and self.allows_always(tool_name)
        pattern = suggest_pattern(tool_name, params) if offer else ""
        shown = describe(tool_name, params)
        if verdict is not None and self._mcp_gate is not None:
            shown = self._mcp_gate.describe(tool_name, params)
        reason = f"MCP 도구 · {verdict.reason}" if verdict is not None else f"Tool '{tool_name}' requires approval"
        choice = await self.request_approval(
            command=shown, reason=reason, always_pattern=pattern, detail=approval_detail(tool_name, params),
        )
        if choice == ALWAYS:
            if not pattern:
                # 카드에 버튼이 없어도 답은 올 수 있다(음성, 옛 화면). 규칙 없이 이번 한 번만 허용한다
                return "allow", "approved", mcp
            if self._rules is not None:
                self._rules.add(ApprovalRule(tool=tool_name, pattern=pattern))
            return "allow", "always", mcp
        if choice == TIMEOUT:
            return "timeout", "timeout", mcp
        return ("allow", "approved", mcp) if choice is True else ("deny", "denied", mcp)

    def hard_blocked(self, tool_name: str) -> bool:
        return matches_any(tool_name, self._hard_blocked)

    def allows_always(self, tool_name: str) -> bool:
        """"항상 허용" 을 제안해도 되는 도구인가. MCP 의 write, unknown 과 설정의 glob 에 걸리면 아니다."""
        if matches_any(tool_name, self._no_always):
            return False
        info = self._mcp_gate.info(tool_name) if self._mcp_gate is not None else None
        return info is None or info.kind not in NO_ALWAYS_MCP_KINDS

    def set_approval_callback(self, callback: ApprovalCallback) -> None:
        self._approval_callback = callback

    def set_approval_rules(self, rules: ApprovalRules | None) -> None:
        """세션의 에이전트가 정해진 뒤 그 에이전트의 승인 규칙으로 바꾼다(TUI 가 기동 때 부른다)."""
        self._rules = rules

    def is_approval_required(self, tool_name: str) -> bool:
        if self._mcp_gate is not None and self._mcp_gate.info(tool_name) is not None:
            return self._mcp_gate.effective_mode(tool_name, self._agent_id) == "ask"
        return tool_name in self._require_approval

    def auto_mode(self) -> bool:
        return self._auto_approve is not None and self._auto_approve()

    def approval_tools(self) -> list[str]:
        """승인을 묻는 도구. auto mode 면 묻지 않으므로 빈 목록이다(프롬프트에 승인 규칙을 붙이지 않는다)."""
        if self.auto_mode():
            return []
        asks = self._mcp_gate.ask_tools(self._agent_id) if self._mcp_gate is not None else []
        return sorted(self._require_approval | set(asks))


class PermissiveSandbox(SandboxProtocol):
    """모든 명령 허용. 개발/테스트 전용. 네 메서드 모두 기반의 Permissive 동작을 쓴다."""
