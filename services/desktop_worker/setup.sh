#!/bin/sh
# 환경을 잠긴 버전으로 맞추고 접근 키를 만든다. 다시 실행해도 같은 상태가 되고 이미 있는 키는 바꾸지 않는다.
# 화면을 찍고 읽는 일은 Ash Desktop Gateway(services/desktop_gateway)가 한다. 이 워커에는 macOS 권한을 주지 않는다.
set -eu
cd "$(dirname "$0")"
export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
uv sync --frozen
key="${DESKTOP_HOME:-$HOME/.ash/desktop-worker}/access_key"
mkdir -p "$(dirname "$key")"
[ -s "$key" ] || (umask 077 && openssl rand -hex 32 > "$key")
.venv/bin/python -c "import desktop_worker.desktop_server"
echo "desktop-worker environment ready. access key: $key"
