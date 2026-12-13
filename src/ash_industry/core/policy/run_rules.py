"""[core] 사람이 없는 run 의 종류(notify, act)와 notify run 이 쓸 수 있는 도구를 정하는 순수 규칙."""

from typing import Literal
from collections.abc import Callable

from ash_industry.core.tools.tools_registry import ToolRegistry

# notify: 읽고 말하기만. 브리핑, 체크인, 목표 차례처럼 알리는 run 이 행동 권한을 가지면 사고가 난다
# (알림 run 이 전화를 건 Pickle 사례).
# act: 행동 가능. 대화 세션과 사용자가 run_kind: act 로 적은 작업
RunKind = Literal["notify", "act"]
# notify run 에서 빠지는 내장 도구. MCP 는 kind 가 write 나 unknown 이면 빠진다
NOTIFY_EXCLUDED = frozenset({"bash", "write_file", "edit_file"})
# 알림 run 이 받는 거절 문구. effector 와 BoundTool 이 token 의 run_kind 로 같은 판정을 낸다
NOTIFY_REFUSAL = "알림(notify) run 은 쓰기 도구를 쓸 수 없다. 행동이 필요하면 작업에 run_kind: act 를 적는다"


def allowed_in_notify(name: str, mcp_kind: str | None) -> bool:
    """notify run 이 이 도구를 볼 수 있는가. mcp_kind 는 MCP 도구의 read, write, unknown, 아니면 None."""
    if name in NOTIFY_EXCLUDED:
        return False
    return mcp_kind is None or mcp_kind == "read"


def notify_registry(base: ToolRegistry, mcp_kind_of: Callable[[str], str | None]) -> ToolRegistry:
    """base 에서 notify run 이 볼 수 있는 도구만 고른 새 레지스트리."""
    picked = ToolRegistry()
    for tool in base.list_all():
        if allowed_in_notify(tool.name, mcp_kind_of(tool.name)):
            picked.register(tool)
    return picked
