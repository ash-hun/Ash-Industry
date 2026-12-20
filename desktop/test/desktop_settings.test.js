const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const { DEFAULTS, DesktopSettings, defaultHotkey, defaultsFor, normalize, normalizeBackendUrl } = require('../desktop_settings');

function tmpFile() {
  return path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'ash-industry-desktop-')), 'sub', 'settings.json');
}

test('normalizeBackendUrl keeps only loopback http origins', () => {
  assert.equal(normalizeBackendUrl('http://127.0.0.1:7777/path?q=1'), 'http://127.0.0.1:7777');
  assert.equal(normalizeBackendUrl('http://localhost:8000'), 'http://localhost:8000');
  assert.equal(normalizeBackendUrl('http://evil.example:7777'), null);
  assert.equal(normalizeBackendUrl('file:///etc/passwd'), null);
});

test('defaultHotkey picks the mac combo on darwin and the Ctrl+Alt combo elsewhere', () => {
  assert.equal(defaultHotkey('darwin'), 'Command+Control+Shift+Enter');
  assert.equal(defaultHotkey('win32'), 'Control+Alt+Shift+Enter');
  assert.equal(defaultHotkey('linux'), 'Control+Alt+Shift+Enter');
  assert.equal(defaultHotkey(undefined), 'Control+Alt+Shift+Enter');
  assert.equal(DEFAULTS.hotkey, defaultHotkey(process.platform));
});

test('normalize fills the injected platform default and keeps a user hotkey', () => {
  assert.equal(normalize({}, 'darwin').settings.hotkey, 'Command+Control+Shift+Enter');
  assert.equal(normalize({}, 'win32').settings.hotkey, 'Control+Alt+Shift+Enter');
  assert.equal(normalize({ hotkey: 'Alt+Space' }, 'darwin').settings.hotkey, 'Alt+Space');
  const bad = normalize({ hotkey: 'Ctrl+Shift+J; rm' }, 'linux');
  assert.deepEqual(bad.settings, defaultsFor('linux'));
  assert.match(bad.errors[0], /Control\+Alt\+Shift\+Enter/);
});

test('normalize drops unknown keys and reports bad values', () => {
  const { settings, errors } = normalize({ hotkey: 'Cmd+J; rm', autoLaunch: 'yes', extra: 1 });
  assert.deepEqual(settings, DEFAULTS);
  assert.equal(errors.length, 2);
});

test('save writes once, is idempotent, and rejects bad input without writing', () => {
  const file = tmpFile();
  const store = new DesktopSettings(file);

  assert.deepEqual(store.load(), DEFAULTS);
  assert.equal(store.save({ autoLaunch: true }).ok, true);
  const first = fs.statSync(file).mtimeMs;
  const text = fs.readFileSync(file, 'utf8');
  assert.equal(store.save({ autoLaunch: true }).ok, true);
  assert.equal(fs.readFileSync(file, 'utf8'), text);
  assert.equal(fs.statSync(file).mtimeMs, first);
  const bad = store.save({ backendUrl: 'http://10.0.0.5:7777' });
  assert.equal(bad.ok, false);
  assert.equal(store.load().autoLaunch, true);
  assert.equal(store.load().backendUrl, DEFAULTS.backendUrl);
});

test('load keeps valid keys from a partly broken file', () => {
  const file = tmpFile();
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify({ autoLaunch: true, hotkey: '!!' }));
  assert.deepEqual(new DesktopSettings(file).load(), { ...DEFAULTS, autoLaunch: true });
  fs.writeFileSync(file, '{not json');
  assert.deepEqual(new DesktopSettings(file).load(), DEFAULTS);
});

test('normalize accepts pet modes and integer positions per agent, rejects the rest', () => {
  assert.equal(normalize({ pet: 'always' }).settings.pet, 'always');
  const positions = normalize({ petPositions: { main: { x: 10, y: -5, z: 1 }, studio: { x: 0, y: 0 } } }).settings.petPositions;
  assert.deepEqual(positions, { main: { x: 10, y: -5 }, studio: { x: 0, y: 0 } });
  assert.deepEqual(normalize({ petPositions: {} }).settings.petPositions, {});
  const bad = normalize({ pet: 'on', petPositions: { main: { x: 1.5, y: 2 } } });
  assert.equal(bad.errors.length, 2);
  assert.deepEqual(bad.settings, DEFAULTS);
  assert.equal(normalize({ petPositions: { '../x': { x: 1, y: 2 } } }).errors.length, 1);
});

test('normalize keeps autoUpdate as a boolean', () => {
  assert.equal(normalize({ autoUpdate: false }).settings.autoUpdate, false);
  assert.equal(normalize({}).settings.autoUpdate, true);
  assert.equal(normalize({ autoUpdate: 'yes' }).errors.length, 1);
});

test('normalize keeps the dock spot and the detached list, deduplicated and validated', () => {
  assert.deepEqual(normalize({ petDock: { x: 5, y: 6 } }).settings.petDock, { x: 5, y: 6 });
  assert.equal(normalize({ petDock: null }).settings.petDock, null);
  assert.deepEqual(normalize({ petDetached: ['studio', 'studio', 'clerk'] }).settings.petDetached, ['studio', 'clerk']);
  const bad = normalize({ petDock: { x: 1 }, petDetached: ['Studio'] });
  assert.equal(bad.errors.length, 2);
  assert.deepEqual(bad.settings, DEFAULTS);
});
