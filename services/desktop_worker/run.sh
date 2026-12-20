#!/bin/sh
# 화면 안내 워커를 띄운다. 포트는 DESKTOP_PORT(기본 8772), 접근 키는 setup.sh 가 만든 ~/.ash/desktop-worker/access_key
set -eu
cd "$(dirname "$0")"
# launchd 는 셸의 환경변수를 주지 않는다. DESKTOP_EXCLUDED_APPS="카카오톡,메시지" 같은 설정은 이 파일에 적는다
if [ -f worker.env ]; then set -a; . ./worker.env; set +a; fi
exec .venv/bin/desktop-worker
