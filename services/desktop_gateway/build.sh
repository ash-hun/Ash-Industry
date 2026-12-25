#!/bin/sh
# 게이트웨이를 빌드해 /Applications 에 두고 로그인할 때 뜨게 등록한다. 다시 실행하면 같은 상태로 맞춘다.
# 서명이 바뀌면 macOS 가 손쉬운 사용 권한과 키체인 접근을 다시 묻는다. 그래서 인증서로 서명하고, 없으면 멈춘다.
# 지우려면: launchctl bootout gui/$(id -u)/com.ash.desktop-gateway && rm -r ~/Library/LaunchAgents/com.ash.desktop-gateway.plist "/Applications/Ash Desktop Gateway.app"
set -eu
cd "$(dirname "$0")"
label=com.ash.desktop-gateway
app="/Applications/Ash Desktop Gateway.app"
plist="$HOME/Library/LaunchAgents/$label.plist"
identity="${GATEWAY_SIGN_IDENTITY:-$(security find-identity -v -p codesigning | awk '/Developer ID Application|Apple Development/ {print $2; exit}')}"
[ -n "$identity" ] || { echo "코드 서명 인증서가 없다. Xcode 의 설정 > Accounts 에서 Apple Development 인증서를 만든다" >&2; exit 1; }
swift build -c release --product GatewayApp
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
new="$tmp/Ash Desktop Gateway.app"
mkdir -p "$new/Contents/MacOS"
cp "$(swift build -c release --show-bin-path)/GatewayApp" "$new/Contents/MacOS/desktop-gateway"
cp Info.plist "$new/Contents/Info.plist"
# hardened runtime: 다른 프로그램이 이 앱에 코드를 끼워 넣어 권한을 빌려 쓰지 못하게 한다
codesign --force --options runtime --sign "$identity" "$new"
codesign --verify --strict "$new"
mkdir -p "$(dirname "$plist")"
cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array><string>$app/Contents/MacOS/desktop-gateway</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>Crashed</key><true/></dict>
  <key>LimitLoadToSessionType</key><string>Aqua</string>
</dict>
</plist>
PLIST
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
for _ in $(seq 1 40); do
  launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1 || break
  sleep 0.25
done
# Finder 로 직접 연 앱은 launchd 가 내리지 못한다. 남아 있으면 새 앱이 중복 실행으로 보고 바로 끝난다
pkill -f "^$app/Contents/MacOS/desktop-gateway" || true
for _ in $(seq 1 40); do
  pgrep -f "^$app/Contents/MacOS/desktop-gateway" >/dev/null || break
  sleep 0.25
done
rm -rf "$app"
ditto "$new" "$app"
launchctl bootstrap "gui/$(id -u)" "$plist"
echo "installed $app"
