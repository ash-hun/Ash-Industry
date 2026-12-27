// 곁에서 듣기 시험 운전 카드. 하려던 말을 보이고, 맞음과 틀림을 서버에 적는다.
import { apiFetch } from './api.js';
import { logActivity } from './shell.js';

const API = '/api/voice/overhear';
const MARKS = [['right', '맞음'], ['wrong', '틀림']];

const $card = document.getElementById('overhear-card');
const $count = document.getElementById('overhear-count');
const $list = document.getElementById('overhear-list');
const $speak = document.getElementById('overhear-speak');
const $rules = document.getElementById('overhear-rules');
const $off = document.getElementById('overhear-off');

function when(ms) {
  const d = new Date(ms);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getMonth() + 1}/${d.getDate()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function itemRow(item) {
  const li = document.createElement('li');
  li.className = 'overhear-item';
  const line = document.createElement('div');
  line.textContent = item.line;
  const fact = document.createElement('div');
  fact.className = 'fact';
  fact.textContent = `${when(item.at_ms)} ${item.fact}${item.spoken ? ', 말함' : ''}`;
  const acts = document.createElement('div');
  acts.className = 'acts';
  for (const [mark, label] of MARKS) {
    // 누른 것을 다시 누르면 표시를 지운다
    const button = actButton(label, () => save(item.id, item.mark === mark ? null : mark));
    button.setAttribute('aria-pressed', String(item.mark === mark));
    acts.appendChild(button);
  }
  li.append(line, fact, acts);
  return li;
}

function actButton(label, onClick) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = label;
  button.addEventListener('click', onClick);
  return button;
}

// 틀림 표시에서 만든 규칙. 승인해야 쓴다
function ruleRow(rule) {
  const li = document.createElement('li');
  li.className = 'overhear-item';
  const line = document.createElement('div');
  const waiting = rule.state === 'proposed';
  line.textContent = waiting ? `제안: "${rule.text}" 은 말하지 않기` : `말하지 않는 중: "${rule.text}"`;
  const fact = document.createElement('div');
  fact.className = 'fact';
  fact.textContent = `틀림 ${rule.wrong_total}개 중 ${rule.wrong_covered}개를 막고, 맞음 ${rule.right_total}개는 그대로`;
  const acts = document.createElement('div');
  acts.className = 'acts';
  if (waiting) acts.append(actButton('적용', () => decide(rule.id, 'active')), actButton('버리기', () => decide(rule.id, 'off')));
  else acts.append(actButton('되돌리기', () => decide(rule.id, 'off')));
  li.append(line, fact, acts);
  return li;
}

function decide(id, state) {
  load(`${API}/rules/${encodeURIComponent(id)}`, putJson({ state }))
    .catch((e) => logActivity(`곁에서 듣기 · 규칙을 바꾸지 못함 · ${e.message}`, 'err'));
}

function speakState(s) {
  if (!s.unlocked) return `먼저 말하기 잠김: 최근 표시 ${s.marked}/${s.marks_needed}개, 맞음 ${s.right}/${s.right_needed}개`;
  if (!s.enabled) return '먼저 말하기 꺼짐: 조건을 채웠습니다. SET 에서 켤 수 있습니다';
  return `먼저 말하기 켜짐: 오늘 ${s.spoken_today}/${s.daily_max}번`;
}

function render(body) {
  $card.hidden = !body.enabled;
  const { right, wrong } = body.counts;
  $count.textContent = right + wrong ? `맞음 ${right}/${right + wrong}` : '시험 운전';
  $speak.textContent = speakState(body.speak);
  $rules.replaceChildren(...body.rules.map(ruleRow));
  $list.replaceChildren(...body.items.map(itemRow));
}

async function load(path = API, opts = {}) {
  const res = await apiFetch(path, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  render(await res.json());
}

function putJson(body) {
  return { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

function save(id, mark) {
  load(`${API}/${encodeURIComponent(id)}`, putJson({ mark }))
    .catch((e) => logActivity(`곁에서 듣기 · 표시 실패 · ${e.message}`, 'err'));
}

// 접속할 때마다 부른다. 꺼져 있으면 카드를 숨긴다
export function setOverhear(on) {
  $card.hidden = !on;
  if (on) load().catch(() => {});
}

// 서버가 하려던 말을 하나 남겼다. 소리 내어 말할지는 overhear_speak 가 따로 온다
export function onOverhearSuggestion() {
  logActivity('◌ 곁에서 듣기 · 하려던 말을 남김', 'sys');
  load().catch(() => {});
}

$off.addEventListener('click', async () => {
  const res = await apiFetch('/api/settings', putJson({ voice: { overhear_enabled: false } })).catch(() => null);
  if (!res?.ok) logActivity('곁에서 듣기 · 끄지 못했습니다', 'err');
});
