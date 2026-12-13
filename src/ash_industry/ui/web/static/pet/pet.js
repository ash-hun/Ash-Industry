// 펫 페이지: 셸이 중계한 HUD 상태를 리액터와 말풍선에 그리고, 누른 것을 셸로 올린다.
// 리액터 자체는 HUD 와 같은 /hud.js, /sphere.js 가 그린다. 독의 칸(iframe) 안이면 부모 페이지와 postMessage 로 주고받고,
// 브리지도 부모도 없으면(브라우저로 열면) 그림만 보인다.
const bridge = window.ashDesktop;
const embedded = window.parent !== window;
const ORIGIN = location.origin;

const $wrap = document.querySelector('.sphere-wrap');
const $wordmark = document.getElementById('wordmark');
const $name = document.getElementById('pet-name');
const $status = document.getElementById('reactor-status');
const $tasks = document.getElementById('tasks');
const $bubble = document.getElementById('bubble');
const $text = document.getElementById('bubble-text');
const $btns = document.getElementById('bubble-btns');
const $always = document.getElementById('btn-always');
const $allow = document.getElementById('btn-allow');
const $deny = document.getElementById('btn-deny');
const $form = document.getElementById('bubble-form');
const $input = document.getElementById('bubble-input');
const $hit = document.getElementById('sphere-hit');

const BUBBLE_MS = 8000;   // 응답 한 줄이 머무는 시간
const FLASH_MS = 600;
const BUSY = new Set(['thinking', 'tool_running']);

let cur = { state: 'idle', agent: null, approval: null, waiting: [], tasks: 0, bubble: null, connected: false };
let _liveText = '';       // 잠시 보이는 마지막 한 줄
let _liveTimer = null;
let _liveSeq = 0;
let _inputOpen = false;

function act(action) {
  if (embedded) window.parent.postMessage({ type: 'pet-action', action }, ORIGIN);
  else if (bridge) bridge.petAction(action);
}

function paintAgent(agent) {
  const p = agent.palette || {};
  const s = document.documentElement.style;
  if (p.primary) s.setProperty('--primary', p.primary);
  if (p.accent) s.setProperty('--accent', p.accent);
  if (p.background) s.setProperty('--bg-0', p.background);
  $wordmark.textContent = agent.name || '';
  $name.textContent = agent.name || '';
  // 링(hud.js)과 구체(sphere.js)가 이 이벤트로 색을 섞는다. HUD 의 app/brand.js 와 같다
  window.dispatchEvent(new CustomEvent('ash:palette', { detail: p }));
}

function showBubble(kind, text) {
  $bubble.dataset.kind = kind;
  $text.textContent = text;
  $bubble.classList.add('show');
}

// 우선순위: 지금 세션의 승인 → 다른 세션의 승인 대기 → 열어 둔 입력창 → 잠시 보이는 한 줄
function renderBubble() {
  $btns.hidden = true;
  $form.hidden = !_inputOpen;
  if (cur.approval) {
    const a = cur.approval;
    showBubble('approval', a.command || a.reason || '승인이 필요합니다');
    $always.hidden = !a.always_pattern;
    $always.textContent = `ALWAYS · ${a.always_pattern || ''}`;
    $btns.hidden = false;
    $form.hidden = true;
    return;
  }
  if (cur.waiting.length) {
    const total = cur.waiting.reduce((n, w) => n + (w.count || 0), 0);
    const names = cur.waiting.map((w) => w.name).join(', ');
    showBubble('waiting', `⚡ ${names} 승인 대기${total > 1 ? ` ${total}건` : ''} · 이동`);
    return;
  }
  if (_inputOpen) { showBubble('input', ''); return; }
  if (_liveText) { showBubble('live', _liveText); return; }
  $bubble.classList.remove('show');
}

function setInput(open) {
  _inputOpen = open;
  renderBubble();
  if (open) $input.focus();
  else $input.value = '';
}

function toggleInput() {
  if (!cur.approval) setInput(!_inputOpen);
}

function flash() {
  $wrap.classList.remove('flash');
  void $wrap.offsetWidth;  // 애니메이션을 처음부터 다시
  $wrap.classList.add('flash');
  setTimeout(() => $wrap.classList.remove('flash'), FLASH_MS);
}

export function apply(next) {
  const prev = cur;
  cur = { ...cur, ...(next || {}) };
  if (cur.agent && cur.agent.id !== prev.agent?.id) paintAgent(cur.agent);
  document.body.dataset.link = cur.connected ? 'online' : 'offline';
  window.HUD.setState(cur.connected ? cur.state : 'idle');
  if (!cur.connected) { $status.textContent = 'OFFLINE'; $status.dataset.state = 'error'; }
  document.body.classList.toggle('waiting', !!cur.approval || cur.waiting.length > 0);
  if (cur.connected && BUSY.has(prev.state) && cur.state === 'idle') flash();
  $tasks.hidden = !cur.tasks;
  $tasks.textContent = `✦ ${cur.tasks}`;
  if (cur.bubble && cur.bubble.seq !== _liveSeq) {
    _liveSeq = cur.bubble.seq;
    _liveText = cur.bubble.text || '';
    clearTimeout(_liveTimer);
    _liveTimer = setTimeout(() => { _liveText = ''; renderBubble(); }, BUBBLE_MS);
  }
  renderBubble();
}

$allow.addEventListener('click', () => { act({ type: 'approve' }); apply({ approval: null }); });
$always.addEventListener('click', () => { act({ type: 'always' }); apply({ approval: null }); });
$deny.addEventListener('click', () => { act({ type: 'deny' }); apply({ approval: null }); });
$text.addEventListener('click', () => {
  if ($bubble.dataset.kind === 'waiting') act({ type: 'goto', session_id: cur.waiting[0].session_id });
  else if ($bubble.dataset.kind === 'live') setInput(true);
});
$hit.addEventListener('click', toggleInput);
$hit.addEventListener('dblclick', () => { setInput(false); act({ type: 'open' }); });
$form.addEventListener('submit', (e) => {
  e.preventDefault();
  const text = $input.value.trim();
  if (text) act({ type: 'say', text });
  setInput(false);
});
$input.addEventListener('keydown', (e) => { if (e.key === 'Escape') setInput(false); });

const brand = window.BRAND || {};
paintAgent({ id: 'main', name: brand.name || '', palette: brand.palette || {} });
window.HUD.setState('idle');
apply({});
if (embedded) {
  // 독의 칸. 손잡이는 부모가 쥐고 있어 클릭과 더블클릭도 메시지로 온다
  document.body.dataset.embed = '1';
  $name.hidden = false;
  window.addEventListener('message', (e) => {
    if (e.origin !== ORIGIN || !e.data) return;
    if (e.data.type === 'pet-state') {
      document.body.dataset.side = e.data.state?.side === 'top' ? 'top' : 'bottom';
      apply(e.data.state);
    } else if (e.data.type === 'pet-click') toggleInput();
  });
  window.parent.postMessage({ type: 'pet-ready' }, ORIGIN);
  // 상태가 sphere.js(three.js 뒤에 온다)보다 먼저 오면 그 ash:palette 를 받을 귀가 아직 없다. 다 뜬 뒤 한 번 더 칠한다
  window.addEventListener('load', () => { if (cur.agent) paintAgent(cur.agent); });
} else if (bridge) {
  bridge.onPetState(apply);
}
// 브라우저로 열어 상태를 흉내 낼 때 쓴다. 앱 코드는 이 핸들을 쓰지 않는다
window.petDebug = { apply };
