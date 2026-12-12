"""[core] 셸 명령을 실행해 stdout/stderr 를 돌려주는 bash 내장 도구."""

import os
import asyncio
from typing import Any
from collections.abc import Mapping

from ash_industry.model_layer.model_types import TextContent, ToolResultMessage
from ash_industry.core.tools.tools_registry import AshTool

TOOL_NAME = "bash"
# 셸에 넘기는 환경변수. 백엔드 프로세스의 나머지(모델 키, 접근 키, DSN)는 모델이 시킨 명령에 보이지 않는다
ENV_PASSTHROUGH = ("PATH", "HOME", "USER", "SHELL", "TERM", "TZ", "LANG", "LC_ALL", "TMPDIR")
TOOL_DESCRIPTION = "Execute a bash command and return stdout/stderr. Use with caution."
TOOL_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "command": {"type": "string", "description": "The bash command to execute"},
        "timeout": {"type": "integer", "description": "Timeout in seconds (default 30)", "default": 30},
    },
    "required": ["command"],
}


def shell_env(environ: Mapping[str, str]) -> dict[str, str]:
    """environ 에서 셸에 넘길 변수만 고른다. 순수 함수."""
    return {key: environ[key] for key in ENV_PASSTHROUGH if key in environ}


class BashTool(AshTool):
    name = TOOL_NAME
    description = TOOL_DESCRIPTION
    parameters = TOOL_PARAMETERS
    execution_mode = "sequential"

    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        # ponytail: 허용 목록이 고정이다, 모델이 돌리는 CLI 가 다른 변수를 꼭 써야 하면 설정으로 뺀다
        self._env = shell_env(os.environ if environ is None else environ)

    async def execute(
        self,
        tool_call_id: str,
        params: dict[str, Any],
        signal: asyncio.Event | None = None,
    ) -> ToolResultMessage:
        command = params["command"]
        timeout = params.get("timeout", 30)

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=self._env,
            )
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except TimeoutError:
                proc.kill()
                return ToolResultMessage(
                    tool_call_id=tool_call_id,
                    tool_name=self.name,
                    content=[TextContent(text=f"Command timed out after {timeout}s")],
                    is_error=True,
                )

            output = stdout.decode("utf-8", errors="replace")
            error = stderr.decode("utf-8", errors="replace")
            is_error = proc.returncode != 0
            text = output + (f"\n[stderr]\n{error}" if error else "")

            return ToolResultMessage(
                tool_call_id=tool_call_id,
                tool_name=self.name,
                content=[TextContent(text=text or "(no output)")],
                is_error=is_error,
            )
        except Exception as exc:
            return ToolResultMessage(
                tool_call_id=tool_call_id,
                tool_name=self.name,
                content=[TextContent(text=str(exc))],
                is_error=True,
            )
