// 앱 자동 업데이트: 공개 저장소의 최신 Release 를 보고, 이 아키텍처의 zip 을 받아 번들을 바꿔 끼운다.
// 서명이 없는 앱이라 electron-updater 의 macOS 경로(서명 검증)를 못 쓴다. 바꿔 끼운 뒤 재시작은 셸이 정한다.
const fs = require('node:fs');
const path = require('node:path');
const https = require('node:https');
const { execFile } = require('node:child_process');

const { UPDATE_REPO, isNewer, pickAsset, allowedUrl, hostOf } = require('./update_rules');

const CHECK_TIMEOUT_MS = 10_000;
const DOWNLOAD_TIMEOUT_MS = 10 * 60_000;
const MAX_REDIRECTS = 5;

function request(url, { timeoutMs, headers }) {
  return new Promise((resolve, reject) => {
    if (!allowedUrl(url)) { reject(new Error(`허용되지 않은 호스트: ${hostOf(url)}`)); return; }
    const req = https.get(url, { headers: { 'user-agent': 'ash-industry-desktop', ...headers } }, resolve);
    req.setTimeout(timeoutMs, () => req.destroy(new Error('시간 초과')));
    req.on('error', reject);
  });
}

class AppUpdater {
  // currentVersion: app.getVersion(), bundlePath: 바꿔 끼울 .app, cacheDir: 받은 zip 과 푼 번들을 두는 곳.
  // onState(state, info): idle, checking, available, downloading, ready, error 와 {version, error}
  constructor({ currentVersion, arch, bundlePath, cacheDir, onState, repo = UPDATE_REPO }) {
    this._version = currentVersion;
    this._arch = arch;
    this._bundlePath = bundlePath;
    this._cacheDir = cacheDir;
    this._onState = onState;
    this._repo = repo;
    this._busy = false;
    this.ready = null;  // 바꿔 끼운 버전. 재시작하면 이 버전이 뜬다
  }

  _set(state, info = {}) { this._onState(state, info); }

  async _json(url) {
    const res = await request(url, { timeoutMs: CHECK_TIMEOUT_MS, headers: { accept: 'application/vnd.github+json' } });
    const chunks = [];
    for await (const c of res) chunks.push(c);
    if (res.statusCode !== 200) throw new Error(`HTTP ${res.statusCode}`);
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  }

  // 최신 Release 가 지금보다 새로우면 {version, asset}, 아니면 null
  async check() {
    const release = await this._json(`https://api.github.com/repos/${this._repo}/releases/latest`);
    const version = String(release.tag_name || '');
    if (!isNewer(this._version, version)) return null;
    const asset = pickAsset(release.assets, this._arch);
    return asset ? { version, asset } : null;
  }

  // 같은 이름의 파일이 이미 그 크기면 다시 받지 않는다
  async download(asset) {
    fs.mkdirSync(this._cacheDir, { recursive: true });
    const file = path.join(this._cacheDir, asset.name);
    try { if (fs.statSync(file).size === asset.size) return file; } catch { /* 없으면 받는다 */ }
    let url = asset.url;
    let res = null;
    for (let i = 0; i <= MAX_REDIRECTS; i += 1) {
      res = await request(url, { timeoutMs: DOWNLOAD_TIMEOUT_MS, headers: {} });
      if ([301, 302, 303, 307, 308].includes(res.statusCode) && res.headers.location) {
        res.resume();
        url = new URL(res.headers.location, url).toString();
        continue;
      }
      break;
    }
    if (!res || res.statusCode !== 200) throw new Error(`HTTP ${res ? res.statusCode : '없음'}`);
    const tmp = `${file}.part`;
    await new Promise((resolve, reject) => {
      const out = fs.createWriteStream(tmp);
      res.pipe(out);
      res.on('error', reject);
      out.on('error', reject);
      out.on('finish', resolve);
    });
    if (fs.statSync(tmp).size !== asset.size) {
      fs.rmSync(tmp, { force: true });
      throw new Error('받은 크기가 Release 와 다르다');
    }
    fs.renameSync(tmp, file);
    return file;
  }

  // zip 을 풀어 .app 을 찾고, 지금 번들을 옆으로 밀고 새 것을 그 자리에 둔다. 실행 중인 프로세스는 그대로 돈다
  async install(zipFile, version) {
    const dir = path.join(this._cacheDir, version);
    fs.rmSync(dir, { recursive: true, force: true });
    fs.mkdirSync(dir, { recursive: true });
    await new Promise((resolve, reject) => {
      execFile('ditto', ['-x', '-k', zipFile, dir], (err) => (err ? reject(err) : resolve()));
    });
    const app = fs.readdirSync(dir).find((n) => n.endsWith('.app'));
    if (!app) throw new Error('zip 안에 앱이 없다');
    const old = `${this._bundlePath}.old`;
    fs.rmSync(old, { recursive: true, force: true });
    fs.renameSync(this._bundlePath, old);
    try {
      fs.renameSync(path.join(dir, app), this._bundlePath);
    } catch (err) {
      fs.renameSync(old, this._bundlePath);
      throw err;
    }
    fs.rmSync(old, { recursive: true, force: true });
    fs.rmSync(zipFile, { force: true });
    fs.rmSync(dir, { recursive: true, force: true });
  }

  // 한 바퀴: 확인하고, auto 면 받아서 바꿔 끼운다. 겹쳐 부르면 뒤의 것은 아무것도 하지 않는다
  async run({ auto }) {
    if (this._busy || this.ready) return;
    this._busy = true;
    try {
      this._set('checking');
      const found = await this.check();
      if (!found) { this._set('idle'); return; }
      this._set('available', { version: found.version });
      if (!auto) return;
      this._set('downloading', { version: found.version });
      const zip = await this.download(found.asset);
      await this.install(zip, found.version);
      this.ready = found.version;
      this._set('ready', { version: found.version });
    } catch (err) {
      this._set('error', { error: String(err && err.message ? err.message : err) });
    } finally {
      this._busy = false;
    }
  }
}

module.exports = { AppUpdater };
