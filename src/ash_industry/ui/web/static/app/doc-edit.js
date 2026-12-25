// 문서 창의 편집. 쪽 그림에서 자리를 눌러 고치거나(기본), 흰 종이에 글로 옮긴 편집 보기에서 고친다. 구조는 /api/docs/* 로 받아 글자(textContent)로만 넣는다.
// 고친 곳은 [저장](plan_edit 뒤 apply_edit)으로 새 파일에 저장한다. 말로 맡기는 편집은 채팅에서 문서 에이전트가 받는다.
import { logActivity } from './shell.js';
import { el, button, callApi, postJson, errorLines } from './doc-ui.js';
import { loadSpots, setLayer, redraw, focusSpot, openInput } from './doc-spots.js';
import { showMedia, adoptDocument } from './media.js';

const EDITABLE = /\.(docx|hwpx|hwp|xlsx|pptx)$/i;
const GRID_MAX = 3000;       // 이보다 칸이 많은 표는 격자 대신 칸 목록으로 그린다

const $stage = document.getElementById('media-stage');
const $pager = document.getElementById('media-pager');
const $edit = document.getElementById('media-edit');

let _artifact = null;        // 문서 창에 띄운 문서 첨부. source 가 원본 경로다
let _edits = new Map();      // target id -> { before, text }
let _seq = 0;
let _acts = null;            // 지금 보기의 단추 자리
let _msg = null;             // 지금 보기의 알림 자리
let _mode = '';              // 'picture'(그림에서 고치기) | 'text'(편집 보기) | ''(보기만)

// 그림에서 고칠 때의 단추와 알림. 쪽을 넘겨도 남게 그림 자리 밖에 둔다
const $bar = el('div', { className: 'doc-bar', hidden: true });
$stage.before($bar);

function panel(title, ...children) {
  $pager.classList.add('hidden');
  $stage.classList.add('doc', 'doc-panel');
  const head = el('div', { className: 'doc-panel-head' }, title ? el('span', { textContent: title }) : el('span'));
  $stage.replaceChildren(el('div', { className: 'doc-panel-body' }, head, ...children));
  $stage.scrollTop = 0;
  return head;
}

function loading(text) {
  $stage.classList.add('doc', 'doc-panel');
  $stage.replaceChildren(el('p', { className: 'media-loading', textContent: text }));
}

// 머리의 [편집] 은 켜고 끄는 단추다. 다시 누르면 그림으로 돌아간다
function setMode(mode) {
  _mode = mode;
  $edit?.classList.toggle('active', !!mode);
  $bar.hidden = mode !== 'picture';
  if (mode !== 'picture') setLayer('edit', null);
}

function backToView() {
  _seq++;
  const wasPicture = _mode === 'picture';
  setMode('');
  if (wasPicture) return;
  $stage.classList.remove('doc-panel');
  if (_artifact) showMedia(_artifact);
}

// ── 편집 보기(에디터) ─────────────────────────────────────
// 흰 종이에 문서 순서대로(표는 anchor 자리에) 그리고, 문단과 칸을 그 자리에서 바로 고친다.
// 문단을 새로 만들거나 지우지는 못하므로 문단 안의 Enter 는 막고, 칸 안에서만 줄을 바꾼다

const PLAIN = (() => { try { const d = document.createElement('div'); d.contentEditable = 'plaintext-only'; return true; } catch { return false; } })();

function refreshActs() {
  if (!_acts) return;
  const n = _edits.size;
  _acts.replaceChildren(
    el('span', { className: 'doc-count', textContent: n ? `${n}곳 고침` : '편집 중' }),
    button('저장', () => saveEdits(), { disabled: !n, title: 'Ctrl+S' }),
    button('취소', () => { _edits.clear(); if (_mode === 'picture') { refreshActs(); redraw(); } else openEditor(); }, { disabled: !n }),
    _mode === 'picture'
      ? button('글로 고치기', () => openEditor(), { title: '그림에서 누를 수 없는 자리까지 글로 옮겨 고칩니다' })
      : button('그림에서 고치기', () => openPicture()),
  );
}

function showMessages(lines, kind = 'doc-error') {
  _msg?.replaceChildren(...lines.map((t) => el('p', { className: kind, textContent: t })));
}

function editableText(node) {
  return node.innerText.replace(/\n$/, '');
}

// 문단이나 칸 하나를 바로 고칠 수 있게 한다. Esc 는 그 자리를 원래 글로 되돌린다
function editable(node, id, text, { multiline = false } = {}) {
  node.dataset.id = id;
  node.classList.add('doc-editable');
  node.contentEditable = PLAIN ? 'plaintext-only' : 'true';
  node.spellcheck = false;
  const pending = _edits.get(id);
  node.textContent = pending ? pending.text : text;
  const mark = () => {
    const changed = _edits.has(id);
    node.classList.toggle('changed', changed);
    if (changed) node.title = `원래: ${text || '(빈 칸)'}`;
    else node.removeAttribute('title');
  };
  mark();
  node.addEventListener('input', () => {
    const now = editableText(node);
    if (now === text) _edits.delete(id);
    else _edits.set(id, { before: text, text: now });
    mark();
    refreshActs();
  });
  node.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      e.stopPropagation();
      node.textContent = text;
      _edits.delete(id);
      mark();
      refreshActs();
    } else if (e.key === 'Enter' && !multiline) {
      e.preventDefault();
    }
  });
}

// DOCX 는 스타일 이름(Title, Heading 1), PPTX 는 도형 이름(Title 1, Subtitle 2)이 온다
function blockTag(style = '') {
  if (/^(title(\s*\d+)?|제목)$/i.test(style)) return ['h1', 'doc-title'];
  if (/^subtitle/i.test(style)) return ['h3', 'doc-h2'];
  if (/heading\s*1|제목\s*1|개요\s*1/i.test(style)) return ['h2', 'doc-h1'];
  if (/heading\s*[2-9]|제목\s*[2-9]|개요\s*[2-9]/i.test(style)) return ['h3', 'doc-h2'];
  return ['p', 'doc-p'];
}

function paragraphBlock(p) {
  const [tag, cls] = blockTag(p.style);
  const node = el(tag, { className: cls });
  if (p.readonly) {
    node.textContent = p.text;
    node.classList.add('readonly');
    node.title = '읽기 전용(노트, 차트, PDF 글 줄)';
  } else {
    editable(node, p.id, p.text);
  }
  return node;
}

// 문단이 둘 이상인 칸은 문단마다 따로 고쳐 서식을 지킨다. 하나면 칸째 고치고 줄도 바꿀 수 있다
function cellContent(node, cell) {
  if (!cell.paragraphs) { editable(node, cell.id, cell.text, { multiline: true }); return; }
  node.dataset.id = cell.id;
  for (const p of cell.paragraphs) {
    const line = el('div', { className: 'doc-cell-p' });
    editable(line, p.id, p.text);
    node.append(line);
  }
}

// 병합 폭(row_span, col_span)을 rowspan, colspan 으로. 병합에 덮인 자리는 칸을 만들지 않는다
function tableGrid(table) {
  const wrap = el('div', { className: 'doc-table' });
  if (table.name) wrap.append(el('div', { className: 'doc-sheet', textContent: table.name }));
  if (table.rows * table.cols > GRID_MAX) {
    for (const c of table.cells) {
      const row = el('div', { className: 'doc-cell-line' });
      if (c.address) row.append(el('span', { className: 'doc-id', textContent: c.address }));
      const body = el('div', { className: 'doc-p' });
      cellContent(body, c);
      row.append(body);
      wrap.append(row);
    }
    return wrap;
  }
  const byPos = new Map(table.cells.map((c) => [`${c.row},${c.col}`, c]));
  const covered = new Set();
  for (const c of table.cells) {
    for (let r = c.row; r < c.row + (c.row_span || 1); r++) {
      for (let k = c.col; k < c.col + (c.col_span || 1); k++) if (r !== c.row || k !== c.col) covered.add(`${r},${k}`);
    }
  }
  const grid = el('table', { className: 'doc-grid' });
  for (let r = 0; r < table.rows; r++) {
    const tr = el('tr');
    for (let k = 0; k < table.cols; k++) {
      const key = `${r},${k}`;
      if (covered.has(key)) continue;
      const c = byPos.get(key);
      const td = el('td');
      if (c) {
        if ((c.row_span || 1) > 1) td.rowSpan = c.row_span;
        if ((c.col_span || 1) > 1) td.colSpan = c.col_span;
        cellContent(td, c);
      } else {
        // XLSX 의 값 없는 칸은 구조에 없어 고칠 대상이 아니다
        td.className = 'doc-void';
      }
      tr.append(td);
    }
    grid.append(tr);
  }
  wrap.dataset.table = table.name || table.id;
  wrap.append(grid);
  return wrap;
}

// 본문 문단(p0, p1…) 사이에 표를 anchor 자리에 끼운다. anchor 가 없는 표는 끝에 둔다
function bodyBlocks(paragraphs, tables) {
  const placed = tables.filter((t) => Number.isInteger(t.anchor)).sort((a, b) => a.anchor - b.anchor);
  const rest = tables.filter((t) => !Number.isInteger(t.anchor));
  const out = [];
  let ti = 0;
  paragraphs.forEach((p, i) => {
    const at = /^p(\d+)$/.exec(p.id) ? Number(p.id.slice(1)) : i;
    while (ti < placed.length && placed[ti].anchor <= at) out.push(tableGrid(placed[ti++]));
    out.push(paragraphBlock(p));
  });
  while (ti < placed.length) out.push(tableGrid(placed[ti++]));
  return [...out, ...rest.map(tableGrid)];
}

// PPTX 는 슬라이드마다 종이 한 장(도형 글, 표, 차트, 노트 순)
function slidePages(paragraphs, tables) {
  const slides = new Map();
  const page = (n) => {
    if (!slides.has(n)) slides.set(n, { body: [], tables: [] });
    return slides.get(n);
  };
  for (const p of paragraphs) {
    const m = /^s(\d+)/.exec(p.id);
    if (m) page(Number(m[1])).body.push(p);
  }
  for (const t of tables) {
    const m = /(\d+)\s*$/.exec(t.name || '');
    if (m) page(Number(m[1]) - 1).tables.push({ ...t, name: '' });
  }
  return [...slides.keys()].sort((a, b) => a - b).map((n) => {
    const { body, tables: ts } = slides.get(n);
    const notes = body.filter((p) => /^s\d+np/.test(p.id));
    const main = body.filter((p) => !/^s\d+np/.test(p.id));
    return el('div', { className: 'doc-paper doc-slide' },
      el('div', { className: 'doc-sheet', textContent: `슬라이드 ${n + 1}` }),
      ...main.map(paragraphBlock), ...ts.map(tableGrid),
      ...(notes.length ? [el('div', { className: 'doc-notes' }, ...notes.map(paragraphBlock))] : []),
    );
  });
}

function pages(body) {
  const paragraphs = body.paragraphs || [];
  const tables = body.tables || [];
  if (body.format === 'pptx') return slidePages(paragraphs, tables);
  if (body.format === 'xlsx') return tables.map((t) => el('div', { className: 'doc-paper doc-sheet-page' }, tableGrid(t)));
  return [el('div', { className: 'doc-paper' }, ...bodyBlocks(paragraphs, tables))];
}

// ── 그림에서 고치기 ─────────────────────────────────────
// 구조의 글(id 마다)과 그림의 자리를 맞춘다. 문단이 여럿인 칸은 문단마다 자리를 두고, 문단 자리를 못 찾은 칸은
// 누르면 편집 보기의 그 칸으로 보낸다
function pictureTargets(body, spots) {
  const found = new Set(spots.map((s) => s.id));
  const targets = new Map();
  for (const p of body.paragraphs || []) if (!p.readonly) targets.set(p.id, { text: p.text, multiline: false });
  for (const cell of (body.tables || []).flatMap((t) => t.cells)) {
    if (!cell.paragraphs) { targets.set(cell.id, { text: cell.text, multiline: true }); continue; }
    for (const p of cell.paragraphs) targets.set(p.id, { text: p.text, multiline: false });
    if (cell.paragraphs.some((p) => !found.has(p.id))) targets.set(cell.id, { text: cell.text, viaText: true });
  }
  return targets;
}

function pictureMark(spot, target) {
  const edit = _edits.get(spot.id);
  if (edit) return { ...spot, cls: 'changed', text: edit.text, title: `원래: ${edit.before || '(빈 칸)'}` };
  return { ...spot, cls: '', title: target.viaText ? '문단이 여럿인 칸입니다. 누르면 글로 고칩니다' : target.text || '(빈 칸)' };
}

function pickTarget(mark, node, target) {
  if (target.viaText) { openEditor(mark.id); return; }
  openInput(mark, node, {
    text: _edits.get(mark.id)?.text ?? target.text,
    original: target.text,
    multiline: target.multiline,
    onInput: (text) => {
      if (text === target.text) _edits.delete(mark.id);
      else _edits.set(mark.id, { before: target.text, text });
      refreshActs();
    },
  });
}

// 자리를 찾지 못하는 문서(HWP 원본 같은)는 편집 보기로 연다
async function openPicture() {
  const source = _artifact?.source;
  if (!source) return;
  const fromText = _mode === 'text';
  setMode('picture');
  const seq = ++_seq;
  _acts = null;
  $bar.replaceChildren(el('span', { className: 'doc-count', textContent: '고칠 자리를 찾는 중…' }));
  const [structure, located] = await Promise.all([
    callApi(`/api/docs/structure?path=${encodeURIComponent(source)}`), loadSpots(source),
  ]);
  if (seq !== _seq) return;
  const spots = located.ok ? located.body.spots || [] : [];
  if (!structure.ok || !spots.length || !located.body.document) {
    const why = located.body.reason || located.body.error;
    await openEditor();
    if (why) showMessages([`그림에서 고칠 수 없어 글로 옮겼습니다: ${why}`], 'doc-hint');
    return;
  }
  // 편집 보기에서 왔거나 떠 있는 것이 이 그림이 아니면(PDF 렌더 같은) 그림을 띄운다. 고친 곳은 원본이 같아 남는다
  const doc = located.body.document;
  if (fromText || _artifact.pages?.[0] !== doc.pages[0]) { showMedia(doc); setMode('picture'); }
  const targets = pictureTargets(structure.body, spots);
  const shown = spots.filter((s) => targets.has(s.id));
  _acts = el('div', { className: 'doc-acts' });
  _msg = el('div', { className: 'doc-msg' });
  $bar.replaceChildren(_acts, _msg);
  refreshActs();
  setLayer('edit', {
    source,
    marks: () => shown.map((s) => pictureMark(s, targets.get(s.id))),
    onPick: (mark, node) => pickTarget(mark, node, targets.get(mark.id)),
  });
}

async function openEditor(focusId = '') {
  if (!_artifact?.source) return;
  setMode('text');
  const seq = ++_seq;
  loading('문서를 여는 중…');
  const { ok, status, body } = await callApi(`/api/docs/structure?path=${encodeURIComponent(_artifact.source)}`);
  if (seq !== _seq) return;
  if (!ok) { panel('', ...errorLines(body, status).map((t) => el('p', { className: 'doc-error', textContent: t }))); return; }
  _acts = el('div', { className: 'doc-acts' });
  _msg = el('div', { className: 'doc-msg' });
  const omitted = (body.tables_omitted || []).map((stub) =>
    el('p', { className: 'doc-hint', textContent: `${stub.name || '표'}: 칸 ${stub.cells_total}개라 여기서는 빼고 보입니다` }));
  const head = panel('', _msg, ...omitted, el('div', { className: 'doc-desk' }, ...pages(body)));
  head.classList.add('doc-toolbar');
  head.append(_acts);
  refreshActs();
  if (focusId) highlight(focusId);
}

function highlight(id) {
  // 문단이 하나인 칸의 문단(t0r1c2p0)은 칸(t0r1c2)으로 보인다
  const ids = [id, id.replace(/^(t\d+r\d+c\d+)p\d+$/, '$1')];
  const target = ids.map((i) => $stage.querySelector(`[data-id="${CSS.escape(i)}"]`)).find(Boolean);
  if (!target) return;
  $stage.querySelectorAll('.doc-focus').forEach((n) => n.classList.remove('doc-focus'));
  target.classList.add('doc-focus');
  target.scrollIntoView({ block: 'center' });
}

function editList() {
  return [..._edits].map(([target, e]) => ({ target, text: e.text }));
}

// 미리보기(plan)에 문제가 없으면 바로 적용(apply)하고, 새 파일을 그대로 편집 보기로 다시 연다.
// 문제가 있으면 고친 곳을 그대로 두고 문제만 보인다
async function saveEdits() {
  if (!_edits.size) return;
  const seq = ++_seq;
  _acts?.replaceChildren(el('span', { className: 'doc-count', textContent: '저장하는 중…' }));
  showMessages([]);
  const plan = await postJson('/api/docs/plan', { path: _artifact.source, replacements: editList() });
  if (seq !== _seq) return;
  if (!plan.ok || !plan.body.ok) {
    showMessages(plan.ok ? (plan.body.issues || ['저장할 수 없습니다']) : errorLines(plan.body, plan.status));
    refreshActs();
    return;
  }
  const { ok, status, body } = await postJson('/api/docs/apply', { plan_id: plan.body.plan_id });
  if (seq !== _seq) return;
  if (!ok) { showMessages(errorLines(body, status)); refreshActs(); return; }
  _edits.clear();
  const inPicture = _mode === 'picture';
  const verify = body.verify?.ok ? '검증 통과' : `검증 문제 ${(body.verify?.issues || []).length}건`;
  logActivity(`▤ 저장 · ${body.output} (${verify})`, body.verify?.ok ? 'ok' : 'warn');
  if (body.document && inPicture) { showMedia(body.document); await openPicture(); }
  else {
    if (body.document) { _artifact = body.document; adoptDocument(body.document); }
    else _artifact = { ..._artifact, source: body.output };
    await openEditor();
  }
  showMessages([`${body.output} 에 저장했습니다 (${verify})`], body.verify?.ok ? 'doc-ok' : 'doc-error');
}

// media.js 가 문서를 띄우거나 닫을 때 알린다. 원본 경로가 있을 때만 버튼을 보인다
document.addEventListener('media:document', (e) => {
  _seq++;
  const source = e.detail?.source || '';
  // 다른 문서로 바뀌면 고친 곳을 버린다. 그 문서의 id 가 아니다
  if (source !== (_artifact?.source || '')) _edits.clear();
  _artifact = e.detail;
  setMode('');
  $edit.hidden = !EDITABLE.test(source);
});

// 편집 보기에서 Ctrl+S(⌘S)는 브라우저 저장 대신 문서 저장
document.addEventListener('keydown', (e) => {
  if (_mode && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault();
    saveEdits();
  }
});

$edit?.addEventListener('click', () => (_mode ? backToView() : openPicture()));

export function hasEdits() {
  return _edits.size > 0;
}

// 양식 등록 창이 후보의 자리를 짚는다. 떠 있는 보기에 맞춰 편집 보기나 쪽 그림에서. 짚지 못하면 false
export function pointAt(id) {
  if (_mode !== 'text') return focusSpot(id);
  highlight(id);
  return true;
}
