// HUD 진입점 — 모듈을 잇고 기본 세션에 붙는다.
import { showQuote, setupCollapse } from './shell.js';
import { scrollToEnd } from './messages.js';
import { setInputEnabled } from './composer.js';
import { connect } from './session.js';
import { handleMessage } from './events.js';
import { restoreView } from './view.js';
import { loadShortcuts } from './shortcuts.js';
import './workflow.js';
import './settings.js';
import './auto-mode.js';
import './doc-edit.js';
import './form-register.js';
import './desktop.js';
import './pet-bridge.js';
import './header.js';
import './ion.js';

setupCollapse('chat-toggle', 'chat-collapsed', 'hud.chatCollapsed', scrollToEnd);
setupCollapse('sessions-toggle', 'sessions-collapsed', 'hud.sessionsCollapsed');

// e2e 가 서버 이벤트를 흉내 낼 때 쓴다. 앱 코드는 이 핸들을 쓰지 않는다.
window.ashDebug = { handleMessage };

showQuote();
setInputEnabled(false);
connect('default');
restoreView();
loadShortcuts();

