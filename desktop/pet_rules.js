// 펫의 순수 규칙: 언제 보일지, 어디에 둘지, 독에 둘지 독립 창으로 둘지, 펫이 보낸 행동이 올바른지. electron 없이 시험한다.
const PET_MODES = Object.freeze(['off', 'away', 'always']);
const PET_SIZE = Object.freeze({ width: 260, height: 330 });
// 독의 칸 하나(리액터 96px 와 말풍선 자리)와 선반 좌우 여백
const DOCK_ITEM = Object.freeze({ width: 116, height: 236 });
const DOCK_PAD = 12;
// 처음 자리: 주 화면 작업 영역의 오른쪽 아래에서 이만큼 띄우고, 독립 창은 순서대로 왼쪽으로 나란히
const EDGE_MARGIN = 24;
const PET_GAP = 8;
const SAY_MAX = 4000;
const SESSION_ID = /^[\w.-]{1,128}$/;
const AGENT_ID = /^[a-z][a-z0-9_-]{0,63}$/;

// away: HUD 창을 보고 있지 않을 때만. always: 항상. off: 안 띄움. 백엔드가 없으면 어느 모드든 숨긴다
function petVisible({ mode, hudFocused, hudShown, backendOnline }) {
  if (!backendOnline || !PET_MODES.includes(mode) || mode === 'off') return false;
  if (mode === 'always') return true;
  return !(hudShown && hudFocused);
}

function insideRect(point, rect) {
  return point.x >= rect.x && point.x <= rect.x + rect.width && point.y >= rect.y && point.y <= rect.y + rect.height;
}

function centerOf(rect) {
  return { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
}

// 저장된 자리의 가운데가 어느 화면 안에 있으면 그대로, 아니면(모니터를 뺐거나 처음) 주 화면 오른쪽 아래에서 index 번째 자리.
// 왼쪽 끝을 넘으면 화면 왼쪽 가장자리에 붙인다
function petPlacement(saved, displays, primary, index = 0, size = PET_SIZE) {
  const ok = saved && Number.isInteger(saved.x) && Number.isInteger(saved.y)
    && displays.some((d) => insideRect(centerOf({ ...saved, ...size }), d.workArea));
  if (ok) return { x: saved.x, y: saved.y };
  const a = primary.workArea;
  const x = a.x + a.width - size.width - EDGE_MARGIN - index * (size.width + PET_GAP);
  return { x: Math.max(a.x, x), y: a.y + a.height - size.height - EDGE_MARGIN };
}

// 독 창 크기. 칸 수에 맞춰 폭만 변한다
function dockSize(count) {
  return { width: DOCK_PAD * 2 + Math.max(0, count) * DOCK_ITEM.width, height: DOCK_ITEM.height };
}

// 독의 자리. 저장된 자리의 가운데가 어느 화면 안에 있으면 그대로, 아니면 주 화면 위 가운데, 메뉴 막대에 붙여서
function dockPlacement(saved, displays, primary, size) {
  const ok = saved && Number.isInteger(saved.x) && Number.isInteger(saved.y)
    && displays.some((d) => insideRect(centerOf({ ...saved, ...size }), d.workArea));
  if (ok) return { x: saved.x, y: saved.y };
  const a = primary.workArea;
  return { x: Math.round(a.x + (a.width - size.width) / 2), y: a.y };
}

// 선반이 창의 어느 쪽에 붙는가. 독 가운데가 그 화면 위 절반에 있으면 위(펫이 선반에 매달리고 말풍선은 아래), 아니면 아래.
// 화면 위에 두면 말풍선 자리가 메뉴 막대와 선반 사이를 벌려 놓기 때문이다
function dockSide(bounds, displays) {
  const c = centerOf(bounds);
  const d = displays.find((x) => insideRect(c, x.workArea)) || displays[0];
  if (!d) return 'bottom';
  return c.y < d.workArea.y + d.workArea.height / 2 ? 'top' : 'bottom';
}

// 에이전트 목록을 독에 둘 것과 독립 창으로 둘 것으로 나누고, 독립 창은 열린 것에 맞춘다. 같은 입력이면 같은 계획
function fleetPlan(agents, openIds, detachedIds = []) {
  const wanted = agents.filter((a) => a.pet !== false).map((a) => a.id);
  const detached = wanted.filter((id) => detachedIds.includes(id));
  return {
    wanted,
    docked: wanted.filter((id) => !detached.includes(id)),
    detached,
    open: detached.filter((id) => !openIds.includes(id)),
    close: openIds.filter((id) => !detached.includes(id)),
  };
}

// 펫 창(렌더러)이 보낸 행동. 아는 종류와 맞는 필드만 남기고 나머지는 null.
// agent 는 독 페이지가 보낼 때만 실려 오고, 독립 창은 셸이 창을 보고 붙인다
function validAction(payload) {
  const type = payload && typeof payload === 'object' ? payload.type : null;
  const agent = typeof payload?.agent === 'string' && AGENT_ID.test(payload.agent) ? { agent: payload.agent } : {};
  switch (type) {
    case 'approve':
    case 'always':
    case 'deny':
    case 'open':
      return { type, ...agent };
    case 'say': {
      const text = typeof payload.text === 'string' ? payload.text.trim() : '';
      return text && text.length <= SAY_MAX ? { type, text, ...agent } : null;
    }
    case 'goto':
      return typeof payload.session_id === 'string' && SESSION_ID.test(payload.session_id)
        ? { type, session_id: payload.session_id, ...agent } : null;
    default:
      return null;
  }
}

// 독 페이지가 보낸 끌기 단계. start, move, end 와 에이전트 id, 커서의 화면 좌표
function validDrag(payload) {
  if (!payload || typeof payload !== 'object') return null;
  const { phase, agent, x, y } = payload;
  if (!['start', 'move', 'end'].includes(phase) || typeof agent !== 'string' || !AGENT_ID.test(agent)) return null;
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  return { phase, agent, x: Math.round(x), y: Math.round(y) };
}

module.exports = {
  PET_MODES, PET_SIZE, DOCK_ITEM, DOCK_PAD, AGENT_ID,
  petVisible, petPlacement, dockSize, dockPlacement, dockSide, fleetPlan, validAction, validDrag, insideRect, centerOf,
};
