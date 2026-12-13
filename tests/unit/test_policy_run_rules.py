"""run_kind 의 run_rules: 작업의 기본 종류와 notify run 이 보는 도구를 검증한다."""

from ash_industry.core.policy.run_rules import NOTIFY_EXCLUDED, allowed_in_notify, notify_registry
from ash_industry.core.scheduler.task import ScheduledTask, run_kind_for
from ash_industry.core.tools.tools_registry import AshTool, ToolRegistry


class _Tool(AshTool):
    def __init__(self, name: str) -> None:
        self.name, self.description, self.parameters = name, name, {"type": "object"}


def test_run_kind_defaults_to_notify_except_direct_tool_tasks():
    assert run_kind_for(ScheduledTask(name="brief", prompt="아침 브리핑")) == "notify"
    assert run_kind_for(ScheduledTask(name="goal", prompt="", kind="goal")) == "notify"
    assert run_kind_for(ScheduledTask(name="watch", prompt="", kind="tool", tool="housing_watch")) == "act"
    assert run_kind_for(ScheduledTask(name="deploy", prompt="배포", run_kind="act")) == "act"


def test_notify_registry_drops_write_tools_and_mcp_write_or_unknown():
    base = ToolRegistry()
    for name in ("bash", "read_file", "write_file", "send_email", "search_gmail_messages", "mystery"):
        base.register(_Tool(name))
    kinds = {"send_email": "write", "search_gmail_messages": "read", "mystery": "unknown"}

    picked = notify_registry(base, kinds.get)

    assert sorted(t.name for t in picked.list_all()) == ["read_file", "search_gmail_messages"]
    assert all(not allowed_in_notify(name, None) for name in NOTIFY_EXCLUDED)
