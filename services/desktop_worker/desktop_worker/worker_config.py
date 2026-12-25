"""[desktop_worker] 환경변수로 받는 워커 설정."""

import os
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Mapping

DEFAULT_PORT = 8772
DEFAULT_HOME = "~/.ash/desktop-worker"
DEFAULT_GATEWAY_SOCKET = "~/.ash/desktop-gateway/gateway.sock"


def _names(raw: str) -> tuple[str, ...]:
    return tuple(name.strip() for name in raw.split(",") if name.strip())


@dataclass(frozen=True)
class WorkerConfig:
    access_key: str
    home: Path
    gateway_socket: Path
    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT
    # 게이트웨이가 정한 비밀번호 앱과 HUD 에 더할 앱 이름
    excluded_apps: tuple[str, ...] = ()
    skip_apps: tuple[str, ...] = ()


def load_config(env: Mapping[str, str] = os.environ) -> WorkerConfig:
    """접근 키가 없으면 ValueError. 화면을 내주는 서버라 키 없이 뜨지 않는다."""
    home = Path(env.get("DESKTOP_HOME", DEFAULT_HOME)).expanduser()
    key_file = home / "access_key"
    key = env.get("DESKTOP_ACCESS_KEY", "") or (key_file.read_text(encoding="utf-8") if key_file.is_file() else "")
    if not key.strip():
        raise ValueError(f"접근 키가 없다. setup.sh 를 돌리면 {key_file} 에 만든다")
    return WorkerConfig(
        access_key=key.strip(),
        home=home,
        gateway_socket=Path(env.get("DESKTOP_GATEWAY_SOCKET", DEFAULT_GATEWAY_SOCKET)).expanduser(),
        port=int(env.get("DESKTOP_PORT", str(DEFAULT_PORT))),
        excluded_apps=_names(env.get("DESKTOP_EXCLUDED_APPS", "")),
        skip_apps=_names(env.get("DESKTOP_SKIP_APPS", "")),
    )
