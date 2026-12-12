"""tools 의 bash 내장 도구: 명령 결과, 실패와 시간 초과 오류, 셸에 넘기는 환경변수 허용 목록을 검증한다."""

import os
import pytest

from ash_industry.core.tools.builtin.bash import BashTool, shell_env


async def test_bash_returns_command_output():
    result = await BashTool().execute("c1", {"command": "echo hello"})

    assert result.is_error is False
    assert "hello" in result.content[0].text


@pytest.mark.parametrize(
    ("params", "text"),
    [({"command": "exit 1"}, ""), ({"command": "sleep 10", "timeout": 1}, "timed out")],
)
async def test_bash_reports_failure_or_timeout_as_error(params, text):
    result = await BashTool().execute("c1", params)

    assert result.is_error is True
    assert text in result.content[0].text


def test_shell_env_keeps_only_the_passthrough_keys():
    environ = {"PATH": "/bin", "HOME": "/root", "ANTHROPIC_API_KEY": "sk-secret", "ASH_SECURITY__API_KEYS": "k"}

    assert shell_env(environ) == {"PATH": "/bin", "HOME": "/root"}


async def test_bash_does_not_see_backend_secrets(monkeypatch):
    monkeypatch.setenv("ASH_PROBE_SECRET", "leak")

    result = await BashTool().execute("c1", {"command": "echo \"[$ASH_PROBE_SECRET][$HOME]\""})

    assert result.content[0].text.strip() == f"[][{os.environ['HOME']}]"
