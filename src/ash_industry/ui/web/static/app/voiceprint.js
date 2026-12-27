// 설정 화면의 "내 목소리" — 문장 다섯 개를 녹음해 서버에 등록하고, 등록을 지운다. 녹음은 보낸 뒤 버린다.
import { apiFetch } from './api.js';
import { voice } from './voice-ui.js';

const API = '/api/voice/voiceprint';
const RECORD_MS = 5000;
const READY_MS = 900;   // 다음 문장을 눈으로 읽을 틈
const LINES = [
  '오늘 오후 일정이랑 새로 온 메일을 알려줘.',
  '어제 만든 보고서를 찾아서 세 줄로 요약해줘.',
  '내일 아침 일곱 시 반에 알람을 맞춰줘.',
  '이번 주말에 비가 오는지 날씨를 확인해줘.',
  '방금 한 작업을 정리해서 문서로 저장해줘.',
];

const $card = document.getElementById('voiceprint-card');
const $state = document.getElementById('voiceprint-state');
const $line = document.getElementById('voiceprint-line');
const $status = document.getElementById('voiceprint-status');
const $enroll = document.getElementById('voiceprint-enroll');
const $forget = document.getElementById('voiceprint-forget');

const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

function report(text, cls = '') {
  $status.textContent = text;
  $status.className = `settings-status ${cls}`.trim();
}

function render({ available, enrolled }) {
  $card.hidden = !available;
  $state.textContent = enrolled ? '등록됨' : '등록 안 됨';
  $enroll.textContent = enrolled ? '다시 등록' : '등록';
  $forget.hidden = !enrolled;
}

function toBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve(String(reader.result).split(',')[1] || '');
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

async function record(stream) {
  const chunks = [];
  const recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
  const stopped = new Promise((resolve) => { recorder.onstop = resolve; });
  recorder.start();
  await wait(RECORD_MS);
  recorder.stop();
  await stopped;
  return toBase64(new Blob(chunks, { type: recorder.mimeType }));
}

async function request(method, body) {
  const res = await apiFetch(API, {
    method, ...(body && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  render(data);
}

// 설정 화면이 열릴 때마다 부른다
export function loadVoiceprint() {
  return request('GET').catch(() => { $card.hidden = true; });
}

async function enroll() {
  if (voice.state !== 'idle') { report('듣거나 읽는 중에는 등록할 수 없습니다', 'warn'); return; }
  $enroll.disabled = true;
  $forget.disabled = true;
  report('');
  let stream = null;
  try {
    // 대화할 때 녹음하는 것과 같은 조건으로 받아야 비교가 맞는다
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const samples = [];
    for (const [i, line] of LINES.entries()) {
      $line.textContent = `${i + 1}/${LINES.length} 준비 · ${line}`;
      await wait(READY_MS);
      $line.textContent = `${i + 1}/${LINES.length} 지금 읽어 주세요 · ${line}`;
      samples.push(await record(stream));
    }
    $line.textContent = '확인하는 중';
    await request('PUT', { samples });
    report('등록했습니다', 'ok');
  } catch (e) {
    report(`등록하지 못했습니다: ${e.message}`, 'err');
  } finally {
    stream?.getTracks().forEach((t) => t.stop());
    $line.textContent = '';
    $enroll.disabled = false;
    $forget.disabled = false;
  }
}

$enroll.addEventListener('click', enroll);
$forget.addEventListener('click', () => {
  request('DELETE').then(() => report('등록을 지웠습니다', 'ok')).catch((e) => report(`지우지 못했습니다: ${e.message}`, 'err'));
});
