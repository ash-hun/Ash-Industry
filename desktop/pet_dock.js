// 펫 독 창: 독에 든 펫들을 한 선반에 모아 보이는 투명한 최상단 창. 칸 수에 맞춰 폭이 변한다.
const { screen } = require('electron');

const { PetWindow } = require('./pet_window');
const { dockSize, dockPlacement, dockSide } = require('./pet_rules');

class PetDock extends PetWindow {
  constructor({ preload, guardUrl, onMoved }) {
    super({ agentId: null, preload, guardUrl, onMoved, size: dockSize(1) });
  }

  // 칸 수가 바뀌면 왼쪽 위를 고정한 채 폭만 바꾼다
  setCount(count) {
    const size = dockSize(count);
    this._size = size;
    if (!this._win) return;
    const [x, y] = this._win.getPosition();
    this._win.setBounds({ x, y, ...size });
  }

  // 저장된 자리가 없으면 주 화면 위 가운데. PetWindow 의 오른쪽 아래 규칙 대신 여기서 자리를 정해 넘긴다
  open(url, savedPosition, count) {
    this._size = dockSize(count);
    const pos = dockPlacement(savedPosition, screen.getAllDisplays(), screen.getPrimaryDisplay(), this._size);
    super.open(url, pos, 0);
  }

  // 페이지는 제 창이 화면 어디에 있는지 모른다. 상태에 선반이 붙는 쪽을 얹어 주고, 옮겨 멈추면 다시 준다
  _send(state) {
    super._send({ ...state, side: dockSide(this._win.getBounds(), screen.getAllDisplays()) });
  }

  settle() {
    super.settle();
    if (this._win && this._ready && this._lastState) this._send(this._lastState);
  }
}

module.exports = { PetDock };
