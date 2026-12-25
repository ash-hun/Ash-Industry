// 양식 등록 창. 사용자가 등록을 시켜 detect_fields 가 돌면 열린다. 문서 창과 따로 뜨고 함께 떠 있을 수 있다.
import { logActivity } from './shell.js';
import { dockFrame, isDocked, showMedia } from './media.js';
import { hasEdits, pointAt } from './doc-edit.js';
import { loadSpots, setLayer, redraw, shownSource } from './doc-spots.js';
import { el, button, callApi, postJson, errorLines } from './doc-ui.js';

const TYPES = ['text', 'long_text', 'date', 'date_range', 'number', 'choice'];

const $overlay = document.getElementById('form-overlay');
const $title = document.getElementById('form-title');
const $body = document.getElementById('form-body');
const $close = document.getElementById('form-close');

let _source = '';            // 열린 양식(문서 폴더 기준). 닫혀 있으면 빈 글
let _seq = 0;

function closeForm() {
  _source = '';
  _seq++;
  setLayer('review', null);
  $overlay.classList.add('hidden');
  $body.replaceChildren();
}

function lines(texts, cls) {
  return texts.map((t) => el('p', { className: cls, textContent: t }));
}

function where(loc) {
  switch (loc.kind) {
    case 'table_cell': return `표 t${loc.table} r${loc.row} c${loc.col}`;
    case 'anchor_text': return `"${loc.after}" 뒤`;
    case 'sheet_cell': return `${loc.sheet}!${loc.cell}`;
    case 'shape_text': return `슬라이드 ${loc.slide + 1} 도형 ${loc.shape}`;
    case 'shape_line': return `슬라이드 ${Number(loc.paragraph.match(/^s(\d+)/)[1]) + 1} "${loc.label}" 뒤`;
    case 'form_field': return `폼 ${loc.name}`;
    case 'inline_slot': return `${loc.paragraph} "${loc.label}(  )"`;
    case 'checkbox': return `${loc.paragraph} □ ${loc.options.join(' / ')}`;
    case 'checkbox_row': return `${loc.boxes[0].paragraph} 줄 □ ${loc.boxes.map((b) => b.option).join(' / ')}`;
    case 'date_slot': return `${loc.paragraph} 년 월 일`;
    default: return loc.kind;
  }
}

// 후보를 쪽 그림에 얹는다. 자리를 누르면 표의 줄을, 표의 위치를 누르면 자리를 짚는다
async function reviewOnPicture(source, rows, note) {
  const seq = _seq;
  const { ok, status, body } = await loadSpots(source);
  if (seq !== _seq) return;
  if (!ok || !body.spots?.length || !body.document) {
    note.textContent = `그림에 표시하지 못했습니다: ${body.reason || body.error || `요청 실패 (${status})`}`;
    return;
  }
  const spots = new Map();
  for (const s of body.spots) spots.set(s.id, [...(spots.get(s.id) || []), s]);
  // HWPX 는 칸 안 문단의 자리를 찾지 못해 칸으로 대신한다
  for (const r of rows) r.spots = [...new Set(r.spots.map((id) => (spots.has(id) ? id : id.replace(/^(t\d+r\d+c\d+)p\d+$/, '$1'))))];
  const lost = rows.filter((r) => !r.spots.some((id) => spots.has(id))).length;
  note.textContent = lost ? `${lost}개는 그림에서 찾지 못해 표에만 있습니다` : '';
  setLayer('review', {
    source,
    marks: () => rows.flatMap((r) => r.spots.flatMap((id) => spots.get(id) || [])
      .map((s) => ({ ...s, cls: r.markClass(), title: r.label() }))),
    onPick: (mark) => pickRow(rows, mark.id),
  });
  const open = () => { if (shownSource() !== source) showMedia(body.document); };
  for (const r of rows) r.point = () => { open(); return pointAt(r.spots[0]); };
  // 좁은 화면에서는 문서 창이 이 창을 덮고, 고치던 문서가 있으면 고친 곳이 사라진다. 그때는 위치를 누를 때 띄운다
  if (isDocked() && !hasEdits()) open();
}

function pickRow(rows, id) {
  for (const r of rows) r.classList.toggle('picked', r.spots.includes(id));
  rows.find((r) => r.spots.includes(id))?.scrollIntoView({ block: 'center' });
}

function candidateRow(c) {
  const include = el('input', { type: 'checkbox', checked: true });
  const name = el('input', { className: 'doc-field-name', value: c.name, maxLength: 64 });
  const type = el('select');
  for (const t of TYPES) type.append(el('option', { value: t, textContent: t, selected: t === c.type }));
  const required = el('input', { type: 'checkbox', checked: !!c.required });
  const options = el('input', { className: 'doc-field-options', value: (c.options || []).join(', '), placeholder: 'choice 선택지' });
  const place = el('td', { className: 'doc-where', textContent: where(c.locator), title: '문서 그림에서 그 자리를 보여 줍니다' });
  place.addEventListener('click', () => {
    if (!tr.point?.()) logActivity('그림에서 이 자리를 찾지 못했습니다', 'warn');
  });
  const tr = el('tr', { className: c.confidence === 'low' ? 'low' : '' },
    el('td', {}, include), el('td', {}, name), el('td', { textContent: c.label }), el('td', {}, type),
    el('td', {}, required), el('td', {}, options), place,
  );
  if (c.confidence === 'low') tr.title = '확인이 필요한 후보';
  tr.spots = c.spots?.length ? c.spots : [c.spot];
  tr.label = () => `${name.value} (${c.label})`;
  tr.markClass = () => `review ${c.confidence === 'low' ? 'low' : ''} ${include.checked ? '' : 'off'}`;
  include.addEventListener('change', redraw);
  tr.read = () => include.checked ? {
    name: name.value.trim(), type: type.value, required: required.checked,
    options: type.value === 'choice' ? options.value.split(',').map((s) => s.trim()).filter(Boolean) : [],
    locator: c.locator,
  } : null;
  return tr;
}

// 같은 양식이 이미 열려 있으면 그대로 둔다. 고치던 표를 지우지 않는다
async function openForm(artifact) {
  const source = artifact?.source;
  if (!source || source === _source) return;
  _source = source;
  const seq = ++_seq;
  setLayer('review', null);
  dockFrame($overlay);
  $title.textContent = artifact.title || source;
  $body.replaceChildren(el('p', { className: 'media-loading', textContent: '채울 자리를 찾는 중…' }));
  $overlay.classList.remove('hidden');
  const { ok, status, body } = await callApi(`/api/docs/fields?path=${encodeURIComponent(source)}`);
  if (seq !== _seq) return;
  if (!ok) { $body.replaceChildren(...lines(errorLines(body, status), 'doc-error')); return; }
  const candidates = body.candidates || [];
  if (!candidates.length) {
    $body.replaceChildren(...lines(['채울 자리를 찾지 못했습니다. 채팅으로 위치를 말해 등록할 수 있습니다.'], 'doc-hint'));
    return;
  }
  const rows = candidates.map(candidateRow);
  const headRow = el('tr', {}, ...['포함', '이름', '라벨', '형식', '필수', '선택지', '위치'].map((t) => el('th', { textContent: t })));
  const table = el('table', { className: 'doc-fields' }, headRow, ...rows);
  const templateId = el('input', { className: 'doc-template-id', value: body.template_id || '', maxLength: 64 });
  const result = el('div', { className: 'doc-result' });
  const register = async () => {
    const fields = rows.map((r) => r.read()).filter(Boolean);
    if (!fields.length) { result.replaceChildren(el('p', { className: 'doc-error', textContent: '포함한 필드가 없습니다' })); return; }
    const res = await postJson('/api/docs/templates', { path: source, template_id: templateId.value.trim(), fields });
    if (res.ok) {
      const what = res.body.registered ? '등록했습니다' : '이미 같은 것이 등록돼 있습니다';
      result.replaceChildren(el('p', { className: 'doc-ok', textContent: `${res.body.template_id}: ${what} (필드 ${res.body.fields?.length ?? fields.length}개)` }));
      logActivity(`▤ 양식 등록 · ${res.body.template_id}`, 'ok');
    } else {
      result.replaceChildren(...errorLines(res.body, res.status).map((t) => el('p', { className: 'doc-error', textContent: t })));
    }
  };
  const note = el('p', { className: 'doc-hint', textContent: '그림에 후보를 표시하는 중…' });
  const extra = body.truncated ? lines([body.truncated], 'doc-hint') : [];
  $body.replaceChildren(
    ...lines(['주황 줄은 확인이 필요한 후보입니다.'], 'doc-hint'), note, ...extra, table,
    el('label', { className: 'doc-template' }, el('span', { textContent: '템플릿 id' }), templateId, button('등록', register)), result,
  );
  reviewOnPicture(source, rows, note);
}

$close?.addEventListener('click', closeForm);
document.addEventListener('form:open', (e) => openForm(e.detail));
