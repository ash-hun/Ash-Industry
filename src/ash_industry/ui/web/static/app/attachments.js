// 입력창 첨부 — 📎 버튼, 끌어다 놓기, 붙여넣기로 받은 파일을 /api/uploads 로 올리고, 보낼 때 그 id 를 메시지에 싣는다.
import { apiFetch } from './api.js';
import { escapeHtml } from './markdown.js';
import { showLive, CAPTION_HOLD_MS } from './shell.js';
import { appendAgentMsg } from './messages.js';

const MAX_BYTES = 50 * 1024 * 1024;

const $composer = document.getElementById('composer');
const $button   = document.getElementById('attach-btn');
const $picker   = document.getElementById('attach-input');
const $chips    = document.getElementById('attach-chips');

// 고른 순서대로 { key, name, state: 'uploading'|'ready'|'error', upload, promise, error, preview }. preview 는 이미지 썸네일의 blob 주소
let _items = [];
let _seq = 0;

function dropItems(items) {
  for (const { preview } of items) if (preview) URL.revokeObjectURL(preview);
  _items = _items.filter((x) => !items.includes(x));
  render();
}

function thumbnail(item) {
  const img = document.createElement('img');
  img.className = 'thumb';
  img.alt = '';
  img.src = item.preview;
  // 브라우저가 못 그리는 형식(HEIC 등)은 이름만 보인다
  img.addEventListener('error', () => img.remove());
  return img;
}

function render() {
  $chips.hidden = _items.length === 0;
  $chips.replaceChildren(..._items.map((item) => {
    const chip = document.createElement('span');
    chip.className = `attach-chip ${item.state}`;
    chip.title = item.error || item.upload?.path || item.name;
    const label = document.createElement('span');
    label.className = 'name';
    label.textContent = item.state === 'uploading' ? `${item.name} …` : item.name;
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'remove';
    remove.setAttribute('aria-label', `${item.name} 빼기`);
    remove.textContent = '✕';
    remove.addEventListener('click', () => dropItems([item]));
    if (item.preview) chip.append(thumbnail(item));
    chip.append(label, remove);
    return chip;
  }));
}

async function upload(item, file) {
  const form = new FormData();
  form.append('file', file, file.name);
  try {
    const res = await apiFetch('/api/uploads', { method: 'POST', body: form });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || `업로드 실패 (${res.status})`);
    item.upload = body;
    item.state = 'ready';
  } catch (err) {
    item.state = 'error';
    // fetch 가 응답을 못 받으면 TypeError 다. 브라우저의 영어 문구 대신 이유를 적는다
    item.error = err instanceof TypeError ? '서버에 연결하지 못했습니다' : err.message;
  }
  render();
}

// 실패를 에이전트가 먼저 말한다. 모델을 부르지 않는다. 서버가 고장 나 실패했을 때도 바로 나와야 한다
function tellFailure(items) {
  if (!items.length) return;
  const names = items.map((x) => `${x.name}(${x.error})`).join(', ');
  const text = `첨부에 실패했습니다: ${names}. ✕ 로 빼고 다시 첨부하거나, 뺀 채로 보내 주세요.`;
  appendAgentMsg(escapeHtml(text));
  showLive(text, CAPTION_HOLD_MS);
}

export async function addFiles(files) {
  const added = [];
  for (const file of files) {
    const item = { key: ++_seq, name: file.name, state: 'uploading' };
    if (file.type.startsWith('image/')) item.preview = URL.createObjectURL(file);
    if (file.size > MAX_BYTES) {
      item.state = 'error';
      item.error = '50MB 를 넘는 파일은 올릴 수 없습니다';
    } else {
      item.promise = upload(item, file);
    }
    _items.push(item);
    added.push(item);
  }
  render();
  // 한 번에 고른 파일은 모아서 한 번만 말한다. 그사이 사용자가 뺀 것은 말하지 않는다
  await Promise.all(added.map((x) => x.promise));
  tellFailure(added.filter((x) => x.state === 'error' && _items.includes(x)));
}

export function hasAttachments() { return _items.length > 0; }

// 올리는 중인 파일을 기다린 뒤 모두 꺼내고 비운다. 실패한 것이 있으면 아무것도 꺼내지 않고 null.
// 첨부가 빠진 채 글만 가면 에이전트가 엉뚱한 답을 한다
export async function takeAttachments() {
  const alreadyFailed = _items.filter((x) => x.state === 'error');
  await Promise.all(_items.map((x) => x.promise).filter(Boolean));
  if (_items.some((x) => x.state === 'error')) {
    // 방금 실패한 것은 addFiles 가 말한다. 전부터 실패해 있던 것은 왜 안 보내지는지 다시 말한다
    tellFailure(alreadyFailed.filter((x) => _items.includes(x)));
    return null;
  }
  const ready = _items;
  dropItems(ready);
  return ready.map((x) => x.upload);
}

$button?.addEventListener('click', () => $picker.click());
$picker?.addEventListener('change', () => {
  addFiles([...$picker.files]);
  $picker.value = '';
});

// 붙여넣기(Ctrl+V, Cmd+V). 캡처한 화면과 복사한 파일을 첨부로 받는다
$composer.addEventListener('paste', (e) => {
  const data = e.clipboardData;
  if (!data?.files.length) return;
  // 엑셀, 워드에서 복사한 글에는 그 모습을 찍은 그림이 따라온다. 글로 붙여 넣게 둔다
  if (data.types.includes('text/plain') && data.types.includes('text/html')) return;
  e.preventDefault();
  addFiles([...data.files]);
});

// 입력창 위로 끌어다 놓기
for (const type of ['dragenter', 'dragover']) {
  $composer.addEventListener(type, (e) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    $composer.classList.add('dropping');
  });
}
$composer.addEventListener('dragleave', () => $composer.classList.remove('dropping'));
$composer.addEventListener('drop', (e) => {
  if (!e.dataTransfer?.files?.length) return;
  e.preventDefault();
  $composer.classList.remove('dropping');
  addFiles([...e.dataTransfer.files]);
});
