// 펫 창 하나(에이전트 하나): 투명한 최상단 작은 창에 백엔드의 펫 페이지를 띄우고, 끌어 놓은 자리를 알리고, 규칙대로 보이고 숨긴다.
const { BrowserWindow, screen } = require('electron');

const { PET_SIZE, petPlacement, petVisible } = require('./pet_rules');

// 끌기가 멈춘 뒤 이만큼 지나면 자리를 알린다. 끄는 동안 매 픽셀마다 쓰지 않게
const MOVE_SETTLE_MS = 400;

class PetWindow {
  // guardUrl: 백엔드 밖으로는 이동하지 않게 하는 판정. onMoved: 자리가 정해지면 {x, y}
  constructor({ agentId, preload, guardUrl, onMoved, size = PET_SIZE }) {
    this.agentId = agentId;
    this._preload = preload;
    this._guardUrl = guardUrl;
    this._onMoved = onMoved;
    this._size = size;
    this._win = null;
    this._moveTimer = null;
    this._lastState = null;
    // 페이지가 다 떴는가. webContents.isLoading() 은 iframe(독의 칸)이 로드되는 동안도 참이라 쓰지 않는다
    this._ready = false;
    // 독에서 끌려 나오는 동안은 셸이 커서를 따라 옮긴다. 그 사이의 moved 는 자리로 치지 않는다
    this._dragging = false;
  }

  get exists() { return this._win !== null; }

  isSender(webContents) { return this._win !== null && this._win.webContents === webContents; }

  bounds() { return this._win ? this._win.getBounds() : null; }

  // 이미 열려 있으면 아무것도 하지 않는다. index: 저장된 자리가 없을 때 오른쪽 아래에서 몇 번째 칸인지
  open(url, savedPosition, index = 0) {
    if (this._win) return;
    const pos = petPlacement(savedPosition, screen.getAllDisplays(), screen.getPrimaryDisplay(), index, this._size);
    const win = new BrowserWindow({
      ...this._size, ...pos,
      transparent: true, frame: false, hasShadow: false, resizable: false, minimizable: false, maximizable: false,
      fullscreenable: false, skipTaskbar: true, alwaysOnTop: true, show: false,
      webPreferences: { preload: this._preload, contextIsolation: true, nodeIntegration: false, sandbox: true },
    });
    // 전체 화면 앱 위에도, 어느 스페이스에서도 보인다. floating 단계는 macOS 전체 화면 스페이스 위에 오르지 않는다
    win.setAlwaysOnTop(true, 'screen-saver');
    win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
    win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    win.webContents.on('will-navigate', (event, target) => { if (!this._guardUrl(target)) event.preventDefault(); });
    // 창이 뜨기 전에 온 상태는 들고 있다가 페이지가 준비되면 준다
    win.webContents.on('did-finish-load', () => {
      this._ready = true;
      if (this._lastState) this._send(this._lastState);
    });
    win.on('moved', () => {
      if (this._dragging) return;
      clearTimeout(this._moveTimer);
      this._moveTimer = setTimeout(() => this.settle(), MOVE_SETTLE_MS);
    });
    win.on('closed', () => { this._win = null; });
    this._win = win;
    win.loadURL(url);
  }

  // 커서를 따라 옮긴다(독에서 끌려 나올 때). 창 가운데가 커서에 오게.
  // 끌리는 동안은 마우스를 통과시킨다. 커서 밑에 이 창이 있으면 mouseup 이 독 창이 아니라 여기로 와 독이 끌기를 못 끝낸다
  dragTo(x, y) {
    if (!this._win) return;
    if (!this._dragging) this._win.setIgnoreMouseEvents(true);
    this._dragging = true;
    this._win.setPosition(Math.round(x - this._size.width / 2), Math.round(y - this._size.height / 2));
  }

  // 지금 자리를 알린다. 끌기가 끝났을 때와 사용자가 창을 옮기고 멈췄을 때
  settle() {
    clearTimeout(this._moveTimer);
    if (this._dragging && this._win) this._win.setIgnoreMouseEvents(false);
    this._dragging = false;
    if (!this._win) return;
    const [x, y] = this._win.getPosition();
    this._onMoved({ x, y });
  }

  close() {
    clearTimeout(this._moveTimer);
    if (this._win) this._win.destroy();
    this._win = null;
    this._ready = false;
  }

  // 보여도 포커스는 가져오지 않는다. 사용자가 보던 앱이 뒤로 가지 않게
  apply(flags) {
    if (!this._win) return;
    if (petVisible(flags)) { if (!this._win.isVisible()) this._win.showInactive(); }
    else if (this._win.isVisible()) this._win.hide();
  }

  push(state) {
    this._lastState = state;
    if (this._win && this._ready) this._send(state);
  }

  _send(state) {
    this._win.webContents.send('desktop:pet-push', state);
  }
}

module.exports = { PetWindow };
