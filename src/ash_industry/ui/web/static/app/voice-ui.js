// 음성 입출력 배선 — 구체 클릭으로 켜고, 전사는 입력창과 같은 길로 보낸다. 말로 시작한 대화는 읽은 뒤 다시 듣는다.
import { sendUserText, setInputEnabled, updateHighlight, isTurnBusy, endAwaitingReply } from './composer.js';
import { setStatus, currentStatus, logActivity } from './shell.js';
import { answerApprovalByVoice, isApprovalOpen } from './approval.js';
import { escapeHtml } from './markdown.js';
import { isAgentBusy } from './events.js';
import { appendMsg } from './messages.js';
import { focusCommandFromSpeech, isFocusOn } from './focus.js';
import { hasPhrase, phraseWav } from './phrases.js';
import { onShortcut } from './shortcuts.js';
import { setView } from './view.js';
import { send } from './ws.js';

// TTS 꼬리가 마이크에 들어가지 않게 읽기가 끝난 뒤 잠깐 쉬고 듣는다
const LISTEN_AFTER_SPEECH_MS = 250;
// 음성 승인 대기 중 다시 듣는 횟수 상한. 인식은 몇 초 말이 없으면 끝나므로 승인 시한(120초) 동안 이어 듣는다
const APPROVAL_LISTEN_MAX = 20;
const SILENT_LISTEN_MAX = 3;   // 소음만 녹음되는 일이 이어지면 이만큼 다시 듣고 대화를 끝낸다
const UNSUPPORTED_MSG = 'Web Speech API를 지원하지 않는 브라우저입니다. Chrome을 사용해 주세요.';

const $sphereWrap = document.querySelector('.sphere-wrap');
const $sphereHit  = document.getElementById('sphere-hit');
const $input      = document.getElementById('chat-input');

let _voiceMode = false;    // 현재 요청이 음성으로 시작됐는지 — 응답을 읽어줄지 정한다
// 말로 주고받는 중인지. 말로 요청하면 켜지고, 들었는데 말이 없거나, 타이핑하거나, 읽기를 멈추면 꺼진다.
// 켜져 있는 동안 답을 읽은 뒤 다시 듣고, 먼저 건네는 말(🔔)도 읽는다
let _conversing = false;
let _listenPending = false; // 듣기를 시작했고 아직 전사를 받지 못했다
let _thenListen = null;    // 마지막 읽기 요청이 끝났을 때 다시 들을지 묻는 함수
let _speechSeq = 0;
const _awaitingSpeech = new Set();  // 보냈지만 아직 오디오가 오지 않은 읽기 요청 id
let _approvalListens = 0;  // 음성 승인 답을 기다리며 남은 듣기 횟수
let _silentListens = 0;    // 소음만 녹음된 결과 뒤 연달아 다시 들은 횟수
// 답을 읽고 스스로 이어 듣는 중인지. 그때 들린 말만 서버가 에이전트에게 한 말인지 가린다
let _followup = false;
let _autoStart = false;   // 다음 듣기가 스스로 여는 것인지. 듣기가 열릴 때 _followup 으로 옮긴다
let _held = null;          // 사용자가 말하거나 듣는 중이라 미뤄 둔 먼저 건네는 말 { text, opts }

// "조용히 해" 를 들었다. 이름을 부르거나 듣기를 직접 켤 때까지 아무것도 읽지 않고 스스로 듣지도 않는다
let _hushed = false;

export function isHushed() { return _hushed; }
export function isVoiceMode() { return _voiceMode; }
export function clearVoiceMode() { _voiceMode = false; }
export function isConversing() { return _conversing; }

function endConversation() {
  _conversing = false;
  _listenPending = false;
  _silentListens = 0;
}

// 접속할 때와 서버가 hush_changed 를 보낼 때마다 부른다. 몇 번 불러도 같은 상태로 맞춘다
export function setHushed(on) {
  _hushed = !!on;
  HUD.setHushed(_hushed);
  if (!_hushed) return;
  // 이제 이름만이 깨우는 길이다. 주변 대화 뒤 쉬던 웨이크워드를 다시 켠다
  document.dispatchEvent(new CustomEvent('voice:heard'));
  clearVoiceMode();
  voice.cancel();
  stopSpeech();
  if (isAgentBusy()) return;  // 하던 일은 이어 하고 답은 화면에만 보인다
  endAwaitingReply();
  setStatus('READY');
  HUD.setState('idle');
  setInputEnabled(true);
}

// 멈추라는 말을 서버가 알아들었다. 대화에는 사용자의 말만 남고, 조용해지는 것은 hush_changed 가 한다
export function onHushSpeech(heard) {
  showUser(heard);
  logActivity('◎ voice · 조용히', 'sys');
}

function showUser(text) {
  $input.value = text;   // 인식된 텍스트를 잠깐 입력창에 비춘다
  updateHighlight();
  appendMsg('USER', 'user', escapeHtml(text));
  $input.value = '';
  updateHighlight();
}

export const voice = new VoiceManager({
  async onTranscript(transcript, alternatives = []) {
    if (!transcript.trim()) return;
    _listenPending = false;
    _silentListens = 0;
    // 승인 모달이 열려 있으면 이 답은 승인이다. 메시지로 보내지 않는다.
    if (isApprovalOpen()) {
      showUser(transcript);
      const heard = await answerApprovalByVoice(transcript);
      if (!heard) { voice.setIdle(); return; }  // 분류 중에 클릭이나 다른 창이 먼저 답했다
      appendMsg('SYS', 'sys', escapeHtml(heard));
      logActivity(`⚡ approval · 음성 · ${heard}`, 'tool');
      requestSpeech(heard, { source: 'approval_answer' });
      return;
    }
    _voiceMode = true;
    _conversing = true;
    // 새로 말을 걸었다. 앞 요청의 미뤄 둔 답을 뒤늦게 읽지 않는다. 화면에는 남아 있다
    if (_held?.opts.source === 'reply') _held = null;
    // 진짜 요청이 들어왔다. 웨이크워드의 주변 대화 쉼을 푼다
    document.dispatchEvent(new CustomEvent('voice:heard'));
    // 일하는 중이면 대기 말이 되어 건네질 때 대화에 붙는다. 여기서 붙이면 두 번 보인다
    if (!isTurnBusy()) showUser(transcript);
    // "포커스 모드 <작업>", "포커스 모드 종료" 는 /focus 명령으로 보낸다
    const command = [transcript, ...alternatives].map(focusCommandFromSpeech).find(Boolean);
    sendUserText(command || transcript, [], { spoken: true });
  },
  onStateChange(state) {
    $sphereWrap.classList.remove('voice-listening', 'voice-speaking', 'voice-processing');
    if (state !== 'idle') $sphereWrap.classList.add(`voice-${state}`);

    if (state === 'listening') {
      _listenPending = true;
      _followup = _autoStart;
      _autoStart = false;
      setStatus('LISTENING', 'listening');
      HUD.setState('listening');
    } else if (state === 'speaking') {
      setStatus('SPEAKING', 'speaking');
      HUD.setState('speaking');
    } else if (state === 'processing') {
      // 에이전트 처리 중 — 기존 UI가 담당
    } else {
      // 들었는데 말이 없었다(무음, 못 알아들음, 다시 눌러 취소). 대화를 끝낸다. 음성 승인을 기다리는 중이면 이어 듣는다
      if (_listenPending && !isApprovalOpen()) endConversation();
      // idle: TTS 종료 or 오류. 에이전트가 아직 일하는 중이면(승인 되읽기 등) 입력을 열지 않는다.
      if (isAgentBusy()) {
        setStatus('THINKING', 'thinking');
        HUD.setState('thinking');
      } else {
        if (currentStatus() === 'LISTENING' || currentStatus() === 'SPEAKING') {
          setStatus('READY');
          HUD.setState('idle');
        }
        setInputEnabled(true);
      }
      // 말을 끊지 않으려고 미뤄 둔 말이 있으면 지금 한다. 그 말의 thenListen 이 다음 듣기를 정한다
      if (_held && !isAgentBusy()) {
        const { text, opts } = _held;
        _held = null;
        requestSpeech(text, opts);
        return;
      }
      const thenListen = _thenListen;
      _thenListen = null;
      if (thenListen && thenListen()) setTimeout(() => listenOn(true), LISTEN_AFTER_SPEECH_MS);
      else listenAgainForApproval();
    }
  },
  onError(msg) {
    _approvalListens = 0;  // 권한 거부 같은 인식 오류에서 듣기를 되풀이하지 않는다
    appendMsg('SYS', 'err', escapeHtml(msg));
  },
  onFallback(reason) {
    logActivity(`voice · 브라우저 인식 불가(${reason}) → 서버 인식`, 'sys');
  },
  onAudioCaptured(base64, mime) {
    // 서버 STT 모드: 녹음된 오디오를 백엔드로 전송 → voice_stt_result 수신
    // stop_taken: 승인이나 Focus 중의 "그만" 은 거부와 Focus 종료다
    const stop_taken = isApprovalOpen() || isFocusOn();
    const followup = _followup && !stop_taken;
    send({ type: 'voice_stt_submit', data: base64, mime, sample_rate: 16000, stop_taken, followup, unasked: followup && !_conversing });
  },
});
window.voiceManager = voice;

// 듣기를 연다. auto 는 부르거나 누르지 않았는데 스스로 이어 듣는 것
export function listenOn(auto = false) {
  if (voice.state !== 'idle') return;
  _autoStart = auto;
  voice.start();
}

// 미리 녹음한 문구를 읽는다. 말로 주고받는 중일 때만, always 면 늘.
// 문구가 없거나 받지 못하면 false 를 돌려 부른 쪽이 원래대로(합성) 하게 한다
export async function cue(name, { always = false } = {}) {
  if (!hasPhrase(name) || !(always || _conversing || _voiceMode)) return false;
  const wav = await phraseWav(name);
  if (!wav) return false;
  send({ type: 'voice_spoken', phrase: name });  // 서버가 이 문구의 문장을 밖에 알린다
  await voice.playWav(wav);
  return true;
}

// 텍스트를 읽어 달라고 서버에 요청한다. 응답은 voice_tts_audio 로 온다.
// thenListen 은 읽기가 끝난 시점에 평가한다. 그사이 모달이 닫혔으면 듣지 않는다.
// source 는 무엇을 읽는지(reply, filler, proactive, reminder, approval, approval_answer)다.
// 서버가 읽는 말을 밖(디스코드)에도 알릴 때 이미 따로 보낸 🔔, ⏰ 을 거른다
export function requestSpeech(text, { thenListen = null, source = '' } = {}) {
  if (_hushed) {
    if (voice.state === 'processing') voice.setIdle();
    return;
  }
  _thenListen = thenListen;
  voice.setProcessing();
  const id = ++_speechSeq;
  _awaitingSpeech.add(id);
  // stream: 서버가 문장마다 합성해 보낸다. 첫 문장을 읽는 동안 다음 문장을 합성해 첫 소리가 빨라진다
  send({ type: 'voice_tts_request', text, id, source, stream: true });
}

// 먼저 건네는 말을 읽는다. 사용자가 말하거나 듣거나 다른 말을 읽는 중이면 끊지 않고 끝날 때까지 미룬다.
// 미뤄 둔 말은 하나만 둔다. 더 새 말이 오면 그것으로 바꾼다
export function speakWhenFree(text, opts = {}) {
  if (voice.state === 'idle' && !isSpeechActive() && !isAgentBusy()) requestSpeech(text, opts);
  else _held = { text, opts };
}

// 곁에서 듣다가 건네는 말. 지금 못 읽으면 미루지 않는다. 때를 놓친 말은 방해다. 읽은 뒤 한 번만 답을 듣는다
export function speakOverheard(text) {
  if (voice.state !== 'idle' || isSpeechActive() || isAgentBusy()) return;
  requestSpeech(text, { thenListen: () => true, source: 'overheard' });
}

// 서버가 녹음에서 문장을 하나도 못 만들었다(소음만 들어옴). 오류가 아니므로 말로 주고받던 대화를 끝내지 않고
// 다시 듣는다. 소음이 이어지면 SILENT_LISTEN_MAX 번 뒤 여느 무음처럼 대화를 끝낸다. 승인 대기 중이면 승인 듣기가 잇는다
export function onSilentRecording() { listenAgain(_followup); }

// 이어 듣다가 들린 말이 에이전트에게 한 말이 아니었다. 답하지 않고 다시 듣는다
export function onAsideSpeech(heard, why) {
  const reason = why === 'voice' ? '다른 사람 목소리' : '나에게 한 말이 아님';
  logActivity(`◎ voice · ${reason}, 무시 · ${heard.slice(0, 40)}`, 'sys');
  document.dispatchEvent(new CustomEvent('voice:heard'));
  listenAgain(true);
}

function listenAgain(auto) {
  if (_conversing && !isApprovalOpen() && _silentListens < SILENT_LISTEN_MAX) {
    _silentListens += 1;
    _listenPending = false;  // idle 전환이 대화를 끝내지 않게
    voice.setIdle();
    setTimeout(() => { if (_conversing) listenOn(auto); }, LISTEN_AFTER_SPEECH_MS);
    return;
  }
  voice.setIdle();
}

// 서버가 녹음을 에이전트에게 한 말이 아닌 주변 대화(너무 긴 말)로 봤다. 아무 말도 하지 않고 대화를 끝내며 다시 듣지 않는다.
// 웨이크워드는 이 신호를 받아 한동안 쉰다(회의 중에 거듭 깨어나지 않게)
export function onAmbientSpeech(heard) {
  logActivity(`◎ voice · 주변 대화로 보고 무시 · ${heard.slice(0, 40)}`, 'sys');
  // 곁에서 듣다가 건넨 말 뒤에는 하던 대화가 이어지는 것이 당연하다. 이름은 계속 들어야 한다
  const afterOverheard = _followup && !_conversing;
  endConversation();
  _approvalListens = 0;
  voice.setIdle();
  if (!afterOverheard) document.dispatchEvent(new CustomEvent('voice:ambient'));
}

// 음성 승인 답을 기다린다. 질문이나 다른 읽기가 끝날 때, 인식이 말 없이 끝날 때마다 다시 듣는다.
// 한 번만 들으면 늦게 말하거나 다른 읽기가 끼어든 답을 놓쳐 120초 뒤 거부된다
export function listenForApproval() { _approvalListens = APPROVAL_LISTEN_MAX; }

function listenAgainForApproval() {
  if (_approvalListens <= 0) return;
  if (!isApprovalOpen()) { _approvalListens = 0; return; }
  if (isSpeechActive()) return;  // 읽는 동안 들으면 질문 자체를 답으로 듣는다
  _approvalListens -= 1;
  setTimeout(() => {
    if (isApprovalOpen() && !isSpeechActive()) voice.start();
  }, LISTEN_AFTER_SPEECH_MS);
}

// 도착한 합성 결과를 읽을지. 멈춘 뒤에 늦게 온 결과는 버린다. id 없는 결과(옛 서버)는 읽는다.
// more 면 같은 읽기의 문장이 더 온다. 마지막 문장에서 기다림을 끝낸다
export function takeSpeech(id, more = false) {
  if (id === null || id === undefined) return true;
  return more ? _awaitingSpeech.has(id) : _awaitingSpeech.delete(id);
}

export function isSpeechActive() {
  return voice.state === 'speaking' || _awaitingSpeech.size > 0;
}

// 읽던 것과 기다리던 읽기를 모두 멈춘다. 멈추면 말로 주고받던 대화도 끝나 다시 듣지 않는다
export function stopSpeech() {
  endConversation();
  _held = null;
  _awaitingSpeech.clear();
  _thenListen = null;
  _approvalListens = 0;
  voice.stopSpeaking();
}

// 읽기 멈춤 단축키(기본 Esc). 읽는 중이 아니면 키를 쓰지 않아 다른 Esc 처리로 간다
onShortcut('voice_stop', () => {
  if (!isSpeechActive()) return false;
  stopSpeech();
  return true;
});

// 구체 클릭과 데스크톱 전역 단축키 → 듣기 토글. 읽는 중이면 멈춘다
export function listenNow() {
  if (isSpeechActive()) { stopSpeech(); return; }
  if (_hushed) {
    setHushed(false);
    send({ type: 'voice_hush', on: false });
  }
  if (!voice.supported) {
    appendMsg('SYS', 'err', UNSUPPORTED_MSG);
    return;
  }
  _autoStart = false;
  voice.toggle();
}

$sphereHit.addEventListener('click', listenNow);
// 듣기 단축키(기본 Ctrl+Shift+Enter)는 데스크톱 전역 단축키와 같다. HUD 로 돌아가 듣기 토글
onShortcut('voice_start', () => {
  setView('hud');
  listenNow();
  return true;
});

// 타이핑해서 보내면 말로 주고받던 대화는 끝난다. 답은 화면에만 보인다
document.getElementById('composer').addEventListener('submit', endConversation);
