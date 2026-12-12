// 렌더러(HUD 페이지, 펫 페이지, 부팅 화면)에 window.ashDesktop 만 연다. Node 와 ipcRenderer 자체는 넘기지 않는다.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('ashDesktop', {
  platform: process.platform,
  getSettings: () => ipcRenderer.invoke('desktop:get-settings'),
  setSettings: (next) => ipcRenderer.invoke('desktop:set-settings', next),
  onHotkey: (callback) => {
    ipcRenderer.on('desktop:hotkey', () => callback());
  },
  // 앱 업데이트 진행. HUD 가 ACTIVITY 에 한 줄 남긴다
  onUpdate: (callback) => {
    ipcRenderer.on('desktop:update', (_event, payload) => callback({ state: String(payload?.state || ''), version: String(payload?.version || ''), error: String(payload?.error || '') }));
  },
  // 펫. HUD 페이지는 상태를 올리고 행동을 받는다. 펫 페이지는 상태를 받고 행동을 올린다. 메인이 보낸 창을 보고 가른다
  petState: (state) => ipcRenderer.send('desktop:pet-state', state),
  onPetAction: (callback) => {
    ipcRenderer.on('desktop:pet-action', (_event, action) => callback(action));
  },
  petAction: (action) => ipcRenderer.send('desktop:pet-action', action),
  // 독 페이지만. 칸을 끌어 낼 때 start, move, end 와 커서의 화면 좌표
  petDrag: (payload) => ipcRenderer.send('desktop:pet-drag', payload),
  onPetState: (callback) => {
    ipcRenderer.on('desktop:pet-push', (_event, state) => callback(state));
  },
  // 부팅 화면 전용. 메인은 부팅 화면(file://)이 아닌 곳의 동기화 요청에 null 을 돌려준다
  syncBoot: (hello) => ipcRenderer.invoke('desktop:boot-sync', { reducedMotion: hello?.reducedMotion === true }),
  onBootStage: (callback) => {
    ipcRenderer.on('desktop:boot-stage', (_event, payload) => callback({ stage: String(payload?.stage || ''), detail: String(payload?.detail || '') }));
  },
});
