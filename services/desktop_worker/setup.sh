#!/bin/sh
# 환경을 잠긴 버전으로 맞추고, Cua Driver(고정 버전)가 없으면 받아 검사한 뒤 설치하고, 접근 키를 만든다.
# 다시 실행해도 같은 상태가 된다. 이미 있는 Cua Driver 와 키는 바꾸지 않는다.
# 끝나면 시스템 설정 > 개인정보 보호 및 보안 > 화면 및 시스템 오디오 녹음에서 CuaDriver 를 켠다. 손쉬운 사용은 켜지 않는다.
set -eu
cd "$(dirname "$0")"
version=0.79.3
team=YCK386LBJ7
app=/Applications/CuaDriver.app
export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
uv sync --frozen
signed_by_cua() {
  codesign --verify --strict "$1" && codesign -dv "$1" 2>&1 | grep -q "^TeamIdentifier=$team\$"
}
if [ ! -d "$app" ]; then
  case "$(uname -m)" in
    arm64) arch=arm64 sum=9c9e7b97acdd25d3a5f524146fe13177899cff19b5ffe034ea03d8dc87cb585f ;;
    *) arch=x86_64 sum=8d478996f6ad5eea5f31d871d5d10d9381fbf76a5fe5b87c632474bdc1ad72f3 ;;
  esac
  name="cua-driver-rs-$version-darwin-$arch"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL --max-time 300 -o "$tmp/cua.tar.gz" \
    "https://github.com/trycua/cua/releases/download/cua-driver-rs-v$version/$name.tar.gz"
  echo "$sum  $tmp/cua.tar.gz" | shasum -a 256 -c -
  tar -xzf "$tmp/cua.tar.gz" -C "$tmp"
  signed_by_cua "$tmp/$name/CuaDriver.app"
  ditto "$tmp/$name/CuaDriver.app" "$app"
fi
signed_by_cua "$app" || { echo "CuaDriver.app 의 서명이 맞지 않는다" >&2; exit 1; }
found="$("$app/Contents/MacOS/cua-driver" --version | awk '{print $2}')"
[ "$found" = "$version" ] || echo "주의: CuaDriver $found 가 설치돼 있다. 시험한 버전은 $version"
"$app/Contents/MacOS/cua-driver" telemetry disable >/dev/null
key="${DESKTOP_HOME:-$HOME/.ash/desktop-worker}/access_key"
mkdir -p "$(dirname "$key")"
[ -s "$key" ] || (umask 077 && openssl rand -hex 32 > "$key")
.venv/bin/python -c "import desktop_worker.desktop_server"
echo "desktop-worker environment ready. access key: $key"
