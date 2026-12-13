// 앱 업데이트의 순수 규칙: 버전 비교, Release 자산 고르기, 받아도 되는 호스트, 번들 경로. electron 없이 시험한다.
const UPDATE_REPO = 'ash-hun/Ash-Industry';
// Release 메타는 API 에서, 자산은 github.com 이 *.githubusercontent.com(objects, release-assets 등 바뀐다)으로 돌려 준다
const ALLOWED_HOSTS = Object.freeze(['api.github.com', 'github.com']);
const ALLOWED_SUFFIX = '.githubusercontent.com';

// "v0.10.0", "0.9.1-pet.4" → [0, 10, 0]. 뒤에 붙은 프리릴리즈 꼬리는 버린다. 모양이 아니면 null
function parseVersion(text) {
  const m = /^v?(\d+)\.(\d+)\.(\d+)/.exec(String(text || '').trim());
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}

function isNewer(current, latest) {
  const a = parseVersion(current);
  const b = parseVersion(latest);
  if (!a || !b) return false;
  for (let i = 0; i < 3; i += 1) {
    if (b[i] !== a[i]) return b[i] > a[i];
  }
  return false;
}

// 이 기계 아키텍처의 zip. 이름은 desktop/package.json 의 artifactName(AshIndustry-<버전>-<arch>.zip)
function pickAsset(assets, arch) {
  const want = new RegExp(`^AshIndustry-.+-${arch}\\.zip$`);
  const asset = (assets || []).find((a) => a && typeof a.name === 'string' && want.test(a.name));
  if (!asset || typeof asset.browser_download_url !== 'string' || !Number.isInteger(asset.size)) return null;
  return { name: asset.name, url: asset.browser_download_url, size: asset.size };
}

function allowedUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' && (ALLOWED_HOSTS.includes(u.hostname) || u.hostname.endsWith(ALLOWED_SUFFIX));
  } catch { return false; }
}

// 오류 줄에 쓸 주소. 자산 주소에는 서명과 토큰이 붙어 호스트만 남긴다
function hostOf(url) {
  try { return new URL(url).hostname; } catch { return String(url).slice(0, 40); }
}

// "/Applications/Ash Industry.app/Contents/MacOS/Ash Industry" → "/Applications/Ash Industry.app". 번들이 아니면 null
function bundlePathOf(exePath) {
  const m = /^(.*\.app)\/Contents\/MacOS\/[^/]+$/.exec(String(exePath || ''));
  return m ? m[1] : null;
}

module.exports = { UPDATE_REPO, ALLOWED_HOSTS, parseVersion, isNewer, pickAsset, allowedUrl, hostOf, bundlePathOf };
