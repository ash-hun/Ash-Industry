"""[core] 셸 명령을 실행해 stdout/stderr 를 돌려주는 bash 내장 도구."""

import os
import asyncio
from typing import Any
import signal as os_signal
from collections.abc import Mapping

from ash_industry.model_layer.model_types import TextContent, ToolResultMessage
from ash_industry.core.tools.tools_registry import AshTool

TOOL_NAME = "bash"
DEFAULT_TIMEOUT_SEC = 30
# 모델이 준 timeout 의 상한. 끝나지 않는 명령이 effector 를 영원히 잡지 않게
MAX_TIMEOUT_SEC = 600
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
        timeout = min(int(params.get("timeout", DEFAULT_TIMEOUT_SEC)), MAX_TIMEOUT_SEC)

        def error(text: str) -> ToolResultMessage:
            return ToolResultMessage(
                tool_call_id=tool_call_id, tool_name=self.name, content=[TextContent(text=text)], is_error=True,
            )

        try:
            # 새 세션으로 띄워 시간 초과나 취소 때 셸만이 아니라 그 아래 자식까지 한 묶음으로 죽인다
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=self._env,
                start_new_session=True,
            )
            finished = asyncio.ensure_future(proc.communicate())
            waiting: set[asyncio.Future[Any]] = {finished}
            cancelled = asyncio.ensure_future(signal.wait()) if signal is not None else None
            if cancelled is not None:
                waiting.add(cancelled)
            done, _ = await asyncio.wait(waiting, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            if cancelled is not None:
                cancelled.cancel()
            if finished not in done:
                kill_group(proc)
                finished.cancel()
                return error("Command cancelled" if cancelled in done else f"Command timed out after {timeout}s")
            stdout, stderr = finished.result()
            output = stdout.decode("utf-8", errors="replace")
            err = stderr.decode("utf-8", errors="replace")
            text = output + (f"\n[stderr]\n{err}" if err else "")
            return ToolResultMessage(
                tool_call_id=tool_call_id,
                tool_name=self.name,
                content=[TextContent(text=text or "(no output)")],
                is_error=proc.returncode != 0,
            )
        except Exception as exc:
            return error(str(exc))


def kill_group(proc: asyncio.subprocess.Process) -> None:
    """셸과 그 자식을 함께 죽인다. 이미 끝났으면 아무것도 하지 않는다."""
    try:
        os.killpg(proc.pid, os_signal.SIGKILL)
    except ProcessLookupError:
        return
    except PermissionError:
        proc.kill()
