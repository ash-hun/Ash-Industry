"""[test] Cua Driver 를 대신하는 스크립트로 정책, 환경변수, 실패 처리, 다시 띄우기를 본다."""

import pytest
from test_screen_rules import win
from desktop_worker.screen_rules import ScreenRefused
from desktop_worker.cua_client import POLICY_PATH, CuaClient

FAKE = """#!/bin/sh
case "$1" in
  serve)
    echo "$CUA_DRIVER_POLICY_FILE $CUA_DRIVER_RS_TELEMETRY_ENABLED ${SECRET:-none}" >> "$(dirname "$3")/serves"
    : > "$3"; exec sleep 30 ;;
  call) case "$2" in
      list_windows) echo '{"windows": []}' ;;
      get_window_state)
        tries="$(dirname "$0")/tries"; echo x >> "$tries"
        if [ "$(wc -l < "$tries")" -lt 2 ]; then echo 'No content produced' >&2; exit 1; fi
        echo '{"screenshot_png_b64": "cG5n"}' ;;
      move_cursor) echo 'Permission denied: user policy' >&2; exit 1 ;;
      *) echo '{"refusal": {"code": "session_ended"}}' ;;
    esac ;;
esac
"""


@pytest.fixture
async def cua(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET", "leak")
    binary = tmp_path / "cua-driver"
    binary.write_text(FAKE)
    binary.chmod(0o755)
    client = CuaClient(binary, tmp_path / "cua.sock")
    yield client
    await client.close()


async def test_starts_once_with_policy_and_restarts_after_death(cua, tmp_path):
    await cua.windows()
    await cua.windows()
    assert (tmp_path / "serves").read_text() == f"{POLICY_PATH} false none\n"
    cua._daemon.kill()
    await cua._daemon.wait()
    assert await cua.windows() == []
    assert len((tmp_path / "serves").read_text().splitlines()) == 2


async def test_refusals_become_errors(cua):
    with pytest.raises(ScreenRefused, match="start_session"):
        await cua.show_pointer("여기", 1, 1)
    with pytest.raises(ScreenRefused, match="end_session"):
        await cua.hide_pointer("여기")


async def test_capture_retries_once(cua, tmp_path):
    assert await cua.capture(win("A", 1)) == b"png"
    assert len((tmp_path / "tries").read_text().splitlines()) == 2


async def test_driver_message_stays_out_of_the_error(cua):
    with pytest.raises(ScreenRefused) as refused:
        await cua._call("move_cursor", {})
    assert "Permission denied" not in str(refused.value)


async def test_missing_driver_says_how_to_install(tmp_path):
    with pytest.raises(ScreenRefused, match="setup.sh"):
        await CuaClient(tmp_path / "none", tmp_path / "s").windows()


def test_policy_allows_no_input_tool():
    text = POLICY_PATH.read_text(encoding="utf-8")
    for tool in ("click", "type_text", "press_key", "hotkey", "run_script", "clipboard", "get_desktop_state"):
        assert tool not in text
