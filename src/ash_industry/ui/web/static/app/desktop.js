// 데스크톱 앱(Electron) 연결부. window.ashDesktop 이 없으면(브라우저) 아무것도 하지 않는다.
import { logActivity, SYSTEM } from './shell.js';
import { listenNow } from './voice-ui.js';
import { setView } from './view.js';

const bridge = window.ashDesktop;

if (bridge) {
  // 제목 표시줄을 숨긴 창이라 헤더가 창 끌기와 창 버튼 자리를 맡는다. 자리는 OS 마다 다르다
  document.body.classList.add('desktop-app', `desktop-${bridge.platform}`);
  // 전역 단축키: 셸이 창을 앞으로 가져온 뒤 보낸다. HUD 로 돌아와 듣기를 연다
  bridge.onHotkey(() => {
    setView('hud');
    listenNow();
  });
  logActivity(`desktop · ${bridge.platform} 셸에 연결됨`, 'ok', SYSTEM);
  // 앱 업데이트 진행. 받아 둔 것은 창을 닫으면(트레이) 적용된다
  const UPDATE_LINE = {
    available: (u) => `desktop · ${u.version} 이 있습니다`,
    downloading: (u) => `desktop · ${u.version} 받는 중`,
    ready: (u) => `desktop · ${u.version} 받음. 창을 닫거나 트레이 메뉴에서 다시 시작하면 적용`,
    error: (u) => `desktop · 업데이트 실패 · ${u.error}`,
  };
  bridge.onUpdate?.((u) => {
    const line = UPDATE_LINE[u.state];
    if (line) logActivity(line(u), u.state === 'error' ? 'err' : 'ok', SYSTEM);
  });
}
