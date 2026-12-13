const test = require('node:test');
const assert = require('node:assert/strict');

const { parseVersion, isNewer, pickAsset, allowedUrl, hostOf, bundlePathOf } = require('../update_rules');

test('parseVersion reads a semver triple with or without v and drops a prerelease tail', () => {
  assert.deepEqual(parseVersion('v0.10.0'), [0, 10, 0]);
  assert.deepEqual(parseVersion('0.9.1-pet.4'), [0, 9, 1]);
  assert.equal(parseVersion('latest'), null);
  assert.equal(parseVersion(''), null);
});

test('isNewer compares numerically, so 0.10.0 beats 0.9.1 and a local prerelease build updates to its release', () => {
  assert.equal(isNewer('0.9.1-pet.4', 'v0.10.0'), true);
  assert.equal(isNewer('0.10.0', 'v0.10.0'), false);
  assert.equal(isNewer('0.10.1', 'v0.10.0'), false);
  assert.equal(isNewer('0.1.0', 'v0.9.0'), true);
  assert.equal(isNewer('bogus', 'v1.0.0'), false);
});

test('pickAsset returns the zip for this architecture with its url and size', () => {
  const assets = [
    { name: 'AshIndustry-0.10.0-arm64.dmg', browser_download_url: 'https://github.com/x/a.dmg', size: 1 },
    { name: 'AshIndustry-0.10.0-x64.zip', browser_download_url: 'https://github.com/x/x64.zip', size: 2 },
    { name: 'AshIndustry-0.10.0-arm64.zip', browser_download_url: 'https://github.com/x/arm.zip', size: 3 },
  ];
  assert.deepEqual(pickAsset(assets, 'arm64'), { name: 'AshIndustry-0.10.0-arm64.zip', url: 'https://github.com/x/arm.zip', size: 3 });
  assert.equal(pickAsset(assets, 'ia32'), null);
  assert.equal(pickAsset([{ name: 'AshIndustry-1-arm64.zip' }], 'arm64'), null);
});

test('allowedUrl accepts only https on the release hosts', () => {
  assert.equal(allowedUrl('https://api.github.com/repos/ash-hun/Ash-Industry/releases/latest'), true);
  assert.equal(allowedUrl('https://objects.githubusercontent.com/x'), true);
  assert.equal(allowedUrl('https://release-assets.githubusercontent.com/github-production-release-asset/1/2?sig=x'), true);
  assert.equal(allowedUrl('https://githubusercontent.com.evil.example/x'), false);
  assert.equal(hostOf('https://release-assets.githubusercontent.com/a?jwt=secret'), 'release-assets.githubusercontent.com');
  assert.equal(allowedUrl('http://github.com/x'), false);
  assert.equal(allowedUrl('https://evil.example/x'), false);
  assert.equal(allowedUrl('not a url'), false);
});

test('bundlePathOf finds the .app from the executable path', () => {
  assert.equal(bundlePathOf('/Applications/Ash Industry.app/Contents/MacOS/Ash Industry'), '/Applications/Ash Industry.app');
  assert.equal(bundlePathOf('/usr/local/bin/electron'), null);
});
