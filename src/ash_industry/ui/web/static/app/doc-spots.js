// 문서 창의 쪽 그림 위에 문단, 칸, 폼 필드의 자리를 테두리로 얹는다. 자리(쪽 크기 대비 0에서 1)는 /api/docs/spots 가 준다.
// 고치기(doc-edit.js)와 양식 검토(form-register.js)가 층을 하나씩 갖고, 둘 다 있으면 고치기만 보인다.
import { el, callApi } from './doc-ui.js';
import { goToPage } from './media.js';

const _layers = { edit: null, review: null };   // { source, marks() -> [{id, page, x, y, w, h, cls, text, title}], onPick(mark, node) }
let _source = '';            // 문서 창에 떠 있는 문서의 원본 경로
let _page = { index: 0, img: null };
let _focus = '';             // 짚을 자리. 그 자리가 있는 쪽을 그린 뒤 테두리를 굵게 한다

export function loadSpots(source) {
  return callApi(`/api/docs/spots?path=${encodeURIComponent(source)}`);
}

export function shownSource() {
  return _source;
}

export function setLayer(name, layer) {
  _layers[name] = layer;
  redraw();
}

function active() {
  return [_layers.edit, _layers.review].find((l) => l && l.source === _source) || null;
}

function percent(v) {
  return `${(v * 100).toFixed(2)}%`;
}

function place(node, mark) {
  Object.assign(node.style, { left: percent(mark.x), top: percent(mark.y), width: percent(mark.w), height: percent(mark.h) });
}

export function redraw() {
  const { index, img } = _page;
  if (!img?.isConnected) return;
  let sheet = img.closest('.spot-sheet');
  const layer = active();
  if (!layer) { sheet?.querySelectorAll('.spot').forEach((n) => n.remove()); return; }
  if (!sheet) {
    sheet = el('div', { className: 'spot-sheet' });
    img.replaceWith(sheet);
    sheet.append(img);
  }
  sheet.querySelectorAll('.spot').forEach((n) => n.remove());
  // 넓은 것부터 얹어야 칸 안의 문단이 칸 위에 온다
  const marks = layer.marks().filter((m) => m.page === index + 1).sort((a, b) => b.w * b.h - a.w * a.h);
  for (const mark of marks) {
    const node = el('button', { type: 'button', className: `spot ${mark.cls || ''}`, title: mark.title || '', textContent: mark.text || '' });
    node.setAttribute('aria-label', mark.title || '고칠 자리');
    place(node, mark);
    node.addEventListener('click', () => layer.onPick(mark, node));
    sheet.append(node);
    if (mark.id === _focus) {
      node.classList.add('doc-focus');
      node.scrollIntoView({ block: 'center' });
    }
  }
}

// 자리를 짚는다. 다른 쪽에 있으면 그 쪽으로 넘긴다. 그림에 없는 자리면 false
export function focusSpot(id) {
  const mark = active()?.marks().find((m) => m.id === id);
  if (!mark) return false;
  _focus = id;
  if (mark.page === _page.index + 1) redraw();
  else goToPage(mark.page - 1);
  return true;
}

// 그 자리에 입력 칸을 띄운다. 글자를 칠 때마다 onInput 으로 넘기고, 벗어나면 닫는다. Esc 는 원래 글로
export function openInput(mark, node, { text, original, multiline, onInput }) {
  const input = el('textarea', { className: 'spot-input', value: text, rows: 1, spellcheck: false });
  place(input, mark);
  input.style.minHeight = percent(mark.h);
  const grow = () => { input.style.height = 'auto'; input.style.height = `${input.scrollHeight + 2}px`; };
  input.addEventListener('input', () => { onInput(input.value); grow(); });
  input.addEventListener('keydown', (e) => {
    if (e.isComposing) return;
    if (e.key === 'Escape') {
      e.stopPropagation();
      onInput(original);
      input.blur();
    } else if (e.key === 'Enter' && (!multiline || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      input.blur();
    }
  });
  input.addEventListener('paste', (e) => {
    if (multiline) return;
    // 문단 하나에는 줄바꿈을 넣지 않는다
    e.preventDefault();
    const flat = e.clipboardData.getData('text/plain').replace(/\s*\n\s*/g, ' ');
    input.setRangeText(flat, input.selectionStart, input.selectionEnd, 'end');
    input.dispatchEvent(new Event('input'));
  });
  input.addEventListener('blur', () => { input.remove(); redraw(); }, { once: true });
  node.parentElement.append(input);
  grow();
  input.focus();
}

document.addEventListener('media:document', (e) => {
  _source = e.detail?.source || '';
  _page = { index: 0, img: null };
  _focus = '';
});

document.addEventListener('media:page', (e) => {
  _page = e.detail;
  redraw();
});
