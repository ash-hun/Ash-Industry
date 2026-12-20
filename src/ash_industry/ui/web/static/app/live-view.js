// Jarvis 가 조작하는 Mac 창을 LIVE 카드에 이어 보인다. 작업이 시작될 때부터 끝날 때까지만 한 장씩 받는다.
import { apiFetch } from './api.js';

const $card = document.getElementById('live-card');
const $app = document.getElementById('live-app');
const $image = document.getElementById('live-image');
const $note = document.getElementById('live-note');
const $open = document.getElementById('live-open');
const $dialog = document.getElementById('live-dialog');
const $large = document.getElementById('live-large');

const FRAME_MS = 200;
const WAIT_MS = 700;          // 승인을 기다리거나 그림이 없을 때
const START_WAIT_MS = 45_000; // 시작을 알린 뒤 승인까지 기다려 보는 시간
const LINGER_MS = 4000;       // 끝난 뒤 마지막 장면을 남겨 두는 시간
const MAX_ERRORS = 10;
const NOTES = {
  hidden: '허용 앱 목록에서 "HUD에 화면 보이기"를 켜면 여기에 보입니다',
  no_permission: '시스템 설정의 화면 기록에서 Ash Desktop Gateway를 켜면 여기에 보입니다',
  browser: '브라우저 화면은 아직 보여 주지 않습니다',
};

let _running = false;
let _waitUntil = 0;
let _hideTimer = null;

function show(frame) {
  clearTimeout(_hideTimer);
  $card.hidden = false;
  $card.classList.remove('ended');
  $app.textContent = frame.app;
  const note = NOTES[frame.state] || '';
  $note.textContent = note;
  $note.hidden = !note;
  $open.hidden = !frame.image;
  if (!frame.image) return;
  const src = `data:image/jpeg;base64,${frame.image}`;
  $image.src = src;
  if ($dialog.open) $large.src = src;
}

function hide() {
  $card.hidden = true;
  $dialog.close();
  // 끝난 작업의 화면을 페이지에 남기지 않는다
  $image.removeAttribute('src');
  $large.removeAttribute('src');
}

function end() {
  if ($card.hidden) return;
  $card.classList.add('ended');
  $app.textContent = '끝남';
  clearTimeout(_hideTimer);
  _hideTimer = setTimeout(hide, LINGER_MS);
}

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function visible() {
  if (!document.hidden) return Promise.resolve();
  return new Promise((done) => document.addEventListener('visibilitychange', done, { once: true }));
}

async function follow() {
  if (_running) return;
  _running = true;
  let errors = 0;
  let seen = false;
  try {
    while (true) {
      await visible();
      const asked = Date.now();
      let frame = { state: 'error' };
      try {
        const res = await apiFetch('/api/desktop/live');
        if (res.status === 401) break;
        if (res.ok) frame = await res.json();
      } catch { /* 백엔드 재시작. 아래에서 몇 번 더 해 본다 */ }
      if (frame.state === 'off') break;
      errors = frame.state === 'error' ? errors + 1 : 0;
      if (errors > MAX_ERRORS) break;
      if (frame.state === 'idle') {
        if (seen) { _waitUntil = 0; break; }
        if (Date.now() > _waitUntil) break;
      } else if (frame.state !== 'error') {
        seen = true;
        show(frame);
      }
      const gap = frame.state === 'live' ? FRAME_MS : WAIT_MS;
      await sleep(Math.max(0, gap - (Date.now() - asked)));
    }
  } finally {
    _running = false;
    end();
  }
}

export function onDesktopTask() {
  _waitUntil = Date.now() + START_WAIT_MS;
  follow();
}

// 페이지를 새로 열거나 다시 붙었을 때 도는 작업이 있으면 이어 보인다
document.addEventListener('session:connected', follow);
$open.addEventListener('click', () => { $large.src = $image.src; $dialog.showModal(); });
$dialog.addEventListener('click', () => $dialog.close());
