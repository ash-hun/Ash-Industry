"""[desktop_worker] 제한 정책을 건 Cua Driver 를 띄우고 허용한 네 가지 호출만 보낸다."""

import os
import json
import base64
import asyncio
import logging
from typing import Any
from pathlib import Path
from desktop_worker.screen_rules import ScreenRefused, Window, parse_windows

logger = logging.getLogger(__name__)

POLICY_PATH = Path(__file__).with_name("cua_policy.yaml")
CALL_TIMEOUT_SEC = 15.0
START_TIMEOUT_SEC = 10.0
RETRY_AFTER_SEC = 0.3
# 레티나 5K 화면을 채운 창까지 줄이지 않고 받는다
MAX_IMAGE_SIDE = 6000



class CuaClient:
    def __init__(self, binary: Path, socket: Path) -> None:
        self._binary = binary
        self._socket = socket
        self._daemon: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()

    async def windows(self) -> list[Window]:
        return parse_windows((await self._call("list_windows", {}))["windows"])

    async def capture(self, window: Window) -> bytes:
        """창 하나의 그림(PNG). 줄이면 글자 인식이 틀려 원래 크기로 받는다."""
        args = {
            "pid": window.pid, "window_id": window.window_id, "include_accessibility_tree": False,
            "max_dimension": MAX_IMAGE_SIDE, "screenshot_format": "png",
        }
        try:
            data = await self._call("get_window_state", args)
        except ScreenRefused:
            # 권한과 창이 멀쩡해도 "No content produced" 로 가끔 실패한다(실측 10번에 1번). 읽기라 다시 불러도 된다
            await asyncio.sleep(RETRY_AFTER_SEC)
            data = await self._call("get_window_state", args)
        image = next((v for k, v in data.items() if k.startswith("screenshot_") and k.endswith("_b64")), None)
        if not image:
            raise ScreenRefused(
                f"'{window.app}' 창의 화면을 받지 못했다. 시스템 설정의 화면 및 시스템 오디오 녹음에서"
                " CuaDriver 를 켰는지 확인한다"
            )
        return base64.b64decode(image)

    async def show_pointer(self, label: str, x: float, y: float) -> None:
        # 세션 이름이 포인터 밑 글로 보인다
        await self._call("start_session", {"session": label})
        await self._call("move_cursor", {"session": label, "x": x, "y": y})

    async def hide_pointer(self, label: str) -> None:
        await self._call("end_session", {"session": label})

    async def close(self) -> None:
        if self._daemon is None or self._daemon.returncode is not None:
            return
        self._daemon.terminate()
        try:
            await asyncio.wait_for(self._daemon.wait(), 5.0)
        except TimeoutError:
            self._daemon.kill()

    async def _call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            await self._ensure_daemon()
            code, out, err = await self._run("call", tool, json.dumps(args), "--socket", str(self._socket))
        try:
            data = json.loads(out)
        except ValueError:
            data = None
        if code != 0 or not isinstance(data, dict) or "refusal" in data:
            reason = (err or out).strip().splitlines()
            logger.warning("cua %s failed: %s", tool, reason[0][:200] if reason else code)
            raise ScreenRefused(f"Cua Driver 가 {tool} 을 하지 못했다. 까닭은 워커 로그에 있다")
        return data

    async def _ensure_daemon(self) -> None:
        """떠 있으면 그대로 둔다. 죽었으면 같은 정책으로 다시 띄운다."""
        if self._daemon is not None and self._daemon.returncode is None:
            return
        if not self._binary.is_file():
            raise ScreenRefused(f"Cua Driver 가 없다({self._binary}). services/desktop_worker/setup.sh 를 돌린다")
        self._socket.parent.mkdir(parents=True, exist_ok=True)
        if self._socket.exists():
            # 워커가 강제로 죽으면 앞 데몬이 남는다. 정책이 옛것일 수 있어 끄고 새로 띄운다
            await self._run("stop", "--socket", str(self._socket))
            self._socket.unlink(missing_ok=True)
        self._daemon = await asyncio.create_subprocess_exec(
            str(self._binary), "serve", "--socket", str(self._socket),
            "--pid-file", str(self._socket.with_suffix(".pid")), "--no-permissions-gate", "--no-automation-prompts",
            env=self._env(), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        deadline = asyncio.get_running_loop().time() + START_TIMEOUT_SEC
        while not self._socket.exists():
            if self._daemon.returncode is not None or asyncio.get_running_loop().time() > deadline:
                raise ScreenRefused("Cua Driver 가 뜨지 않는다")
            await asyncio.sleep(0.1)

    def _env(self) -> dict[str, str]:
        return {
            **{k: v for k, v in os.environ.items() if k in ("HOME", "PATH", "TMPDIR", "USER", "LANG")},
            "CUA_DRIVER_POLICY_FILE": str(POLICY_PATH), "CUA_DRIVER_RS_TELEMETRY_ENABLED": "false", "DO_NOT_TRACK": "1",
        }

    async def _run(self, *args: str) -> tuple[int, str, str]:
        proc = await asyncio.create_subprocess_exec(
            str(self._binary), *args, env=self._env(),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), CALL_TIMEOUT_SEC)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise ScreenRefused(f"Cua Driver 가 {CALL_TIMEOUT_SEC:.0f}초 안에 답하지 않는다") from None
        return proc.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
