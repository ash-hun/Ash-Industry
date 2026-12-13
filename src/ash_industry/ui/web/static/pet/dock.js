// 펫 독 페이지: 셸이 준 독 에이전트 목록대로 칸(iframe 펫 페이지)을 두고, 상태를 칸마다 postMessage 로 내려 주고,
// 칸의 행동은 에이전트 id 를 붙여 셸로 올린다. 손잡이의 클릭은 입력창, 더블클릭은 HUD, 끌기는 독에서 꺼내기.
const bridge = window.ashDesktop;
const $items = document.getElementById('items');

const DRAG_START_PX = 40;   // 이만큼 움직이면 끌기(독에서 꺼내기)로 본다
const ORIGIN = location.origin;

let cur = { agents: [], states: {}, connected: false, side: 'bottom' };
const _frames = new Map();   // agentId → {item, frame, ready}

function stateOf(agent) {
  return { agent, connected: cur.connected, side: cur.side, ...(cur.states[agent.id] || {}) };
}

function post(entry, agent) {
  if (entry.ready) entry.frame.contentWindow.postMessage({ type: 'pet-state', state: stateOf(agent) }, ORIGIN);
}

function act(action) {
  if (bridge) bridge.petAction(action);
}

function drag(phase, agent, e) {
  if (bridge) bridge.petDrag({ phase, agent, x: e.screenX, y: e.screenY });
}

// 손잡이: 누른 채 멀리 움직이면 끌기. 마우스를 누른 창이 커서 좌표를 계속 받으므로 창 밖에 나가도 이어진다
function bindHandle(handle, item, agentId) {
  let start = null;
  let dragging = false;
  handle.addEventListener('mousedown', (e) => {
    if (e.button !== 0) return;
    start = { x: e.screenX, y: e.screenY };
    dragging = false;
    const onMove = (ev) => {
      if (!start) return;
      // 버튼이 이미 떼어졌는데 mouseup 을 못 받았다(다른 창 위에서 놓음). 지금 자리를 끝으로 친다
      if (ev.buttons === 0) { onUp(ev); return; }
      if (!dragging && Math.hypot(ev.screenX - start.x, ev.screenY - start.y) >= DRAG_START_PX) {
        dragging = true;
        item.classList.add('dragging');
        drag('start', agentId, ev);
      }
      if (dragging) drag('move', agentId, ev);
    };
    const onUp = (ev) => {
      if (!start) return;
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      if (dragging) {
        item.classList.remove('dragging');
        drag('end', agentId, ev);
      } else {
        // 클릭. 더블클릭은 아래 dblclick 이 따로 받는다
        _frames.get(agentId)?.frame.contentWindow.postMessage({ type: 'pet-click' }, ORIGIN);
      }
      start = null;
      dragging = false;
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  });
  handle.addEventListener('dblclick', () => act({ type: 'open', agent: agentId }));
}

function makeItem(agent) {
  const item = document.createElement('div');
  item.className = 'item';
  item.dataset.agent = agent.id;
  const frame = document.createElement('iframe');
  frame.title = agent.name || agent.id;
  frame.src = `index.html?embed=1&agent=${encodeURIComponent(agent.id)}`;
  const handle = document.createElement('div');
  handle.className = 'handle';
  item.append(frame, handle);
  const entry = { item, frame, ready: false };
  bindHandle(handle, item, agent.id);
  return entry;
}

// 목록에 맞춘다. 있는 칸은 그대로 두고(iframe 을 다시 만들면 리액터가 깜빡인다) 순서만 맞춘다
function render() {
  // 선반이 붙는 쪽(셸이 창 자리로 정한다). 위면 칸이 선반에 매달리고 말풍선이 아래로 간다
  document.body.dataset.side = cur.side === 'top' ? 'top' : 'bottom';
  const ids = cur.agents.map((a) => a.id);
  for (const [id, entry] of _frames) {
    if (!ids.includes(id)) { entry.item.remove(); _frames.delete(id); }
  }
  for (const agent of cur.agents) {
    let entry = _frames.get(agent.id);
    if (!entry) { entry = makeItem(agent); _frames.set(agent.id, entry); }
    $items.appendChild(entry.item);
    entry.frame.title = agent.name || agent.id;
    post(entry, agent);
  }
}

// 칸 안의 펫이 올린 것. 어느 칸에서 왔는지는 보낸 창으로 안다.
// pet-ready: 펫 스크립트가 돌기 시작했다. iframe 의 load 는 three.js 와 글꼴까지 다 받은 뒤라 그때까지 칸이 기본 배치로 보인다
window.addEventListener('message', (e) => {
  if (e.origin !== ORIGIN || !e.data) return;
  for (const [id, entry] of _frames) {
    if (entry.frame.contentWindow !== e.source) continue;
    if (e.data.type === 'pet-action') act({ ...e.data.action, agent: id });
    else if (e.data.type === 'pet-ready') {
      entry.ready = true;
      const now = cur.agents.find((a) => a.id === id);
      if (now) post(entry, now);
    }
    return;
  }
});

const brand = window.BRAND || {};
const p = brand.palette || {};
const s = document.documentElement.style;
if (p.primary) s.setProperty('--primary', p.primary);
if (p.accent) s.setProperty('--accent', p.accent);
if (p.background) s.setProperty('--bg-0', p.background);

if (bridge) bridge.onPetState((next) => { cur = { agents: [], states: {}, connected: false, side: 'bottom', ...(next || {}) }; render(); });
// 브라우저로 열어 흉내 낼 때 쓴다. 앱 코드는 이 핸들을 쓰지 않는다
window.dockDebug = { apply: (next) => { cur = { ...cur, ...next }; render(); } };
