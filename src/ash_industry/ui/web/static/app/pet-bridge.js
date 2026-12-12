// 데스크톱 펫 연결부. 에이전트마다 펫 창이 하나라, HUD 가 아는 것을 에이전트별 상태로 나눠 셸에 올리고
// 펫이 누른 것을 HUD 의 모듈로 실행한다. window.ashDesktop 이 없으면(브라우저) 아무것도 하지 않는다.
import { answerApproval } from './approval.js';
import { sendUserText, isTurnBusy } from './composer.js';
import { loadAgents, agentById } from './agents.js';
import { switchAgent } from './session.js';
import { appendMsg } from './messages.js';
import { escapeHtml } from './markdown.js';
import { lastLine } from './shell.js';
import { newQueueId } from './queue.js';
import { AGENT_ID } from './brand.js';
import { send } from './ws.js';

const bridge = window.ashDesktop;

if (bridge) {
  // 지금 보는 에이전트는 리액터와 승인과 캡션을 그대로, 다른 에이전트는 서버가 방송하는 것(일하는 중, 승인 대기, 뒤 작업, 온 말)만
  const snap = { agents: [], states: {}, connected: false };
  let _hudState = 'idle';
  let _approval = null;
  let _waiting = [];     // approval_waiting: 지금 세션이 아닌 것들
  let _tasks = [];       // background_tasks
  let _active = [];      // agent_activity: 일하는 에이전트 id
  let _caption = null;   // 지금 세션의 마지막 한 줄
  const _bubbles = {};   // 다른 에이전트 세션에 온 말. agentId → {text, seq}
  let _seq = 0;
  let _sent = '';

  // 같은 내용이면 보내지 않는다. 리액터 상태는 매 턴 여러 번 바뀌어도 펫에는 바뀐 것만 간다
  function push() {
    const json = JSON.stringify(snap);
    if (json === _sent) return;
    _sent = json;
    bridge.petState(snap);
  }

  function rebuild() {
    const states = {};
    for (const a of snap.agents) {
      const current = a.id === AGENT_ID;
      states[a.id] = {
        current,
        state: current ? _hudState : (_active.includes(a.id) ? 'thinking' : 'idle'),
        approval: current ? _approval : null,
        waiting: _waiting.filter((w) => w.agent === a.id).map((w) => ({ session_id: w.session_id, name: a.name, count: w.count })),
        tasks: _tasks.filter((t) => t.agent === a.id).length,
        bubble: current ? _caption : (_bubbles[a.id] || null),
      };
    }
    snap.states = states;
    push();
  }

  loadAgents().then((list) => {
    snap.agents = list.map((a) => ({ id: a.id, name: a.name, palette: a.palette || {}, pet: a.pet !== false }));
    rebuild();
  });

  window.addEventListener('ash:state', (e) => { _hudState = e.detail; rebuild(); });
  // 세션 에이전트가 바뀌었다. brand.js 가 AGENT_ID 를 바꾼 뒤 쏘므로 여기서 다시 나누면 된다
  window.addEventListener('ash:palette', rebuild);
  window.addEventListener('ash:approval', (e) => { _approval = e.detail; rebuild(); });
  window.addEventListener('ash:approval-waiting', (e) => { _waiting = e.detail || []; rebuild(); });
  window.addEventListener('ash:background-tasks', (e) => { _tasks = e.detail || []; rebuild(); });
  window.addEventListener('ash:activity', (e) => { _active = (e.detail && e.detail.active) || []; rebuild(); });
  window.addEventListener('ash:caption', (e) => { _caption = { text: e.detail, seq: ++_seq }; rebuild(); });
  window.addEventListener('ash:link', (e) => { snap.connected = !!e.detail; push(); });
  window.addEventListener('ash:session-message', (e) => {
    const msg = e.detail || {};
    if (!msg.agent || msg.agent === AGENT_ID) return;
    _bubbles[msg.agent] = { text: lastLine(msg.text || '') || msg.kind || '', seq: ++_seq };
    rebuild();
  });

  // 다른 에이전트의 펫에서 보낸 글. 그 에이전트로 전환하고 소켓이 열리면 대기 말로 보낸다.
  // 대기 말은 서버가 queue_delivered 로 돌려줘 이력을 다 그린 뒤 대화에 붙는다(바로 붙이면 이력 앞에 선다)
  async function sayTo(agentId, text) {
    if (agentId === AGENT_ID) {
      if (!isTurnBusy()) appendMsg('USER', 'user', escapeHtml(text));
      sendUserText(text);
      return;
    }
    if (!agentById(agentId) || !(await switchAgent(agentId))) return;
    window.addEventListener('ash:link', function once(e) {
      if (!e.detail) return;
      window.removeEventListener('ash:link', once);
      send({ type: 'user_message', text, id: newQueueId(), queued: true });
    });
  }

  bridge.onPetAction((action) => {
    const own = action.agent === AGENT_ID;
    switch (action.type) {
      case 'approve': if (own) answerApproval(true); break;
      case 'always': if (own) answerApproval(true, true); break;
      case 'deny': if (own) answerApproval(false); break;
      case 'say': sayTo(action.agent, action.text); break;
      case 'goto': document.dispatchEvent(new CustomEvent('session:open', { detail: action.session_id })); break;
      default: break;
    }
  });
  push();
}
