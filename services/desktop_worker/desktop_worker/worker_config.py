"""[desktop_worker] 환경변수로 받는 워커 설정."""

import os
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Mapping

DEFAULT_PORT = 8772
DEFAULT_HOME = "~/.ash/desktop-worker"
DEFAULT_GATEWAY_SOCKET = "~/.ash/desktop-gateway/gateway.sock"
DEFAULT_CUA = "/Applications/CuaDriver.app/Contents/MacOS/cua-driver"
# 비밀이 보이는 앱. 이름은 macOS 언어에 따라 바뀌어 한국어와 영어를 함께 둔다
SECRET_APPS = (
    "1Password", "Bitwarden", "Dashlane", "LastPass", "Enpass", "KeePassXC", "Proton Pass",
    "Passwords", "암호", "Keychain Access", "키체인 접근",
)
# 질문을 적는 화면. 맨 앞 창을 고를 때 건너뛴다
HUD_APPS = ("Ash Industry",)


def _names(raw: str) -> tuple[str, ...]:
    return tuple(name.strip() for name in raw.split(",") if name.strip())


@dataclass(frozen=True)
class WorkerConfig:
    access_key: str
    home: Path
    cua_path: Path
    gateway_socket: Path
    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT
    excluded_apps: tuple[str, ...] = SECRET_APPS
    skip_apps: tuple[str, ...] = HUD_APPS

    @property
    def socket(self) -> Path:
        return self.home / "cua.sock"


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
        cua_path=Path(env.get("DESKTOP_CUA_PATH", DEFAULT_CUA)),
        gateway_socket=Path(env.get("DESKTOP_GATEWAY_SOCKET", DEFAULT_GATEWAY_SOCKET)).expanduser(),
        port=int(env.get("DESKTOP_PORT", str(DEFAULT_PORT))),
        excluded_apps=(*SECRET_APPS, *_names(env.get("DESKTOP_EXCLUDED_APPS", ""))),
        skip_apps=(*HUD_APPS, *_names(env.get("DESKTOP_SKIP_APPS", ""))),
    )
