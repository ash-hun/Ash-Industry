"""[core] 사용자가 "항상 허용"한 (도구, 패턴) 규칙을 YAML 에 쌓아 같은 패턴의 호출은 다시 묻지 않게 한다."""

import os
import re
import yaml
import shlex
import fnmatch
from typing import Any
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Mapping

DEFAULT_PATH = "~/.ash/approvals.yaml"
PREFIX_WORDS = 2  # bash 는 앞 두 단어까지를 패턴으로 제안한다 (`git status` → `git status …` 전부)
PATH_PARAM_TOOLS = frozenset({"write_file", "edit_file", "read_file"})
ANY = "*"


@dataclass(frozen=True)
class ApprovalRule:
    tool: str
    pattern: str


def subject(tool: str, params: dict[str, Any]) -> str:
    """패턴과 대조할 문자열. bash 는 명령, 파일 도구는 경로, 그 외는 빈 문자열(도구 단위 규칙만 가능)."""
    if tool == "bash":
        return str(params.get("command", ""))
    if tool in PATH_PARAM_TOOLS:
        return str(params.get("path", ""))
    return ""


def tokens(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def suggest_pattern(tool: str, params: dict[str, Any]) -> str:
    """이 호출을 "항상 허용"할 때 저장할 패턴. 결정적이라 같은 호출은 같은 패턴을 낳는다."""
    text = subject(tool, params)
    if tool == "bash":
        head = tokens(text)[:PREFIX_WORDS]
        return " ".join(head) if head else ANY
    if tool in PATH_PARAM_TOOLS and text:
        return f"{Path(text).parent}/*"
    return ANY


def rule_matches(rule: ApprovalRule, tool: str, params: dict[str, Any]) -> bool:
    """bash 패턴은 토큰 접두(`git status` 는 `git status --short` 를 덮는다), 경로 패턴은 glob."""
    if rule.tool != tool:
        return False
    if rule.pattern == ANY:
        return True
    text = subject(tool, params)
    if tool == "bash":
        want = tokens(rule.pattern)
        return bool(want) and tokens(text)[: len(want)] == want
    return fnmatch.fnmatchcase(text, rule.pattern)


def describe(tool: str, params: dict[str, Any]) -> str:
    """승인 화면에 보여 줄 한 줄. bash 는 명령 그대로, 나머지는 도구와 인자."""
    if tool == "bash":
        return subject(tool, params)
    text = subject(tool, params)
    return f"{tool} {text}".strip() if text else f"{tool} {params}"


class ApprovalRules:
    """규칙 파일 하나를 소유한다. 같은 규칙을 두 번 더해도 파일은 한 줄이다."""

    def __init__(self, path: str = DEFAULT_PATH) -> None:
        self._path = Path(path).expanduser()
        self._rules: list[ApprovalRule] = self._load()

    def _load(self) -> list[ApprovalRule]:
        if not self._path.exists():
            return []
        data = yaml.safe_load(self._path.read_text(encoding="utf-8")) or {}
        rows = (data.get("rules") or []) if isinstance(data, dict) else []
        return [
            ApprovalRule(tool=str(r["tool"]), pattern=str(r["pattern"]))
            for r in rows
            if isinstance(r, dict) and r.get("tool") and r.get("pattern")
        ]

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"rules": [{"tool": r.tool, "pattern": r.pattern} for r in self._rules]}
        tmp = self._path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
        os.replace(tmp, self._path)  # 쓰다 죽어도 반쪽 파일이 남지 않는다

    def list(self) -> list[ApprovalRule]:
        return list(self._rules)

    def allows(self, tool: str, params: dict[str, Any]) -> bool:
        return any(rule_matches(r, tool, params) for r in self._rules)

    def add(self, rule: ApprovalRule) -> bool:
        """새로 더해졌으면 True. 이미 있으면 파일을 건드리지 않고 False."""
        if rule in self._rules:
            return False
        self._rules.append(rule)
        self._save()
        return True

    def remove(self, rule: ApprovalRule) -> bool:
        if rule not in self._rules:
            return False
        self._rules.remove(rule)
        self._save()
        return True


class LayeredApprovalRules(ApprovalRules):
    """공용 규칙 위에 에이전트 규칙을 얹는다. 둘 중 하나라도 맞으면 허용하고, 새 규칙은 에이전트 파일에만 쓴다.

    한 에이전트에서 "항상 허용"한 명령이 다른 에이전트로 번지지 않게 한다. 공용 규칙은 사람이 파일을 고친다.
    """

    def __init__(self, common: ApprovalRules, own: ApprovalRules) -> None:
        # 파일은 두 규칙 객체가 각자 소유한다. 기반 클래스의 로드를 다시 하지 않는다
        self._common = common
        self._own = own
        self._path = own._path

    def list(self) -> list[ApprovalRule]:
        own = self._own.list()
        return self._common.list() + [r for r in own if r not in self._common.list()]

    def allows(self, tool: str, params: dict[str, Any]) -> bool:
        return self._common.allows(tool, params) or self._own.allows(tool, params)

    def add(self, rule: ApprovalRule) -> bool:
        """공용에 이미 있으면 에이전트 파일도 건드리지 않는다."""
        if rule in self._common.list():
            return False
        return self._own.add(rule)

    def remove(self, rule: ApprovalRule) -> bool:
        return self._own.remove(rule)


# 승인 카드의 "자세히". 쓰기 내용은 이만큼까지 보이고 전체는 이 길이 안에서 자른다
DETAIL_CONTENT_CHARS = 2000
DETAIL_MAX_CHARS = 4000
# 비밀값처럼 보이는 인자 이름. MCP 정책(mcp_policy.SECRET_PARAM)과 같은 기준
SECRET_PARAM = re.compile(r"(token|secret|password|passwd|api_key|credential)", re.IGNORECASE)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"{text[:limit]}\n…({len(text) - limit}자 더)"


def approval_detail(tool: str, params: Mapping[str, Any]) -> str:
    """승인자가 펼쳐 볼 전체 내용. bash 는 명령과 시간, 쓰기 도구는 내용, 고치기는 바꿀 글과 바뀔 글, 나머지는 인자.

    비밀값처럼 보이는 키는 가린다. 순수 함수.
    """
    if tool == "bash":
        text = f"$ {params.get('command', '')}\ntimeout: {params.get('timeout', 30)}s"
    elif tool == "write_file":
        content = str(params.get("content", ""))
        text = f"{params.get('path', '')}\n--- 내용 {len(content)}자 ---\n{_clip(content, DETAIL_CONTENT_CHARS)}"
    elif tool == "edit_file":
        old, new = str(params.get("old_string", "")), str(params.get("new_string", ""))
        text = (
            f"{params.get('path', '')}\n--- 바꿀 글 ---\n{_clip(old, DETAIL_CONTENT_CHARS // 2)}"
            f"\n--- 바뀔 글 ---\n{_clip(new, DETAIL_CONTENT_CHARS // 2)}"
        )
        if params.get("replace_all"):
            text += "\n(모두 바꿈)"
    else:
        lines = [f"{k}: {'***' if SECRET_PARAM.search(str(k)) else v}" for k, v in params.items()]
        text = "\n".join(lines) if lines else "(인자 없음)"
    return _clip(text, DETAIL_MAX_CHARS)
