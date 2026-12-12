// 펫 창 묶음: 독(선반) 하나와 끌어 낸 에이전트의 독립 창들. 에이전트 목록에 맞춰 열고 닫고, 에이전트별 상태를 제 창에 넣는다.
const { PetWindow } = require('./pet_window');
const { PetDock } = require('./pet_dock');
const { fleetPlan, insideRect, centerOf } = require('./pet_rules');

class PetFleet {
  // onMoved(agentId, {x, y}): 독립 창의 끌기가 멈추면. onDockMoved({x, y}): 독의 끌기가 멈추면
  constructor({ preload, guardUrl, onMoved, onDockMoved }) {
    this._preload = preload;
    this._guardUrl = guardUrl;
    this._onMoved = onMoved;
    this._dock = new PetDock({ preload, guardUrl, onMoved: onDockMoved });
    this._windows = new Map();  // agentId → PetWindow(독립)
    this._docked = [];
    this._last = null;          // HUD 가 마지막으로 올린 묶음. 새로 연 창이 다음 변화를 기다리지 않게
  }

  agentOf(webContents) {
    for (const [id, win] of this._windows) if (win.isSender(webContents)) return id;
    return null;
  }

  isDock(webContents) { return this._dock.isSender(webContents); }

  isDocked(agentId) { return this._docked.includes(agentId); }

  // 화면 좌표의 점이 독 선반 위에 있는가. 독이 없으면 아니다
  inDock(point) {
    const bounds = this._dock.bounds();
    return !!bounds && insideRect(point, bounds);
  }

  // 독립 창의 가운데가 독 위에 있는가(사용자가 창을 끌어다 놓았을 때)
  windowOnDock(agentId) {
    const bounds = this._windows.get(agentId)?.bounds();
    return !!bounds && this.inDock(centerOf(bounds));
  }

  // 목록에 맞춘다. 두 번 불러도 창은 그대로다. positions: agentId → 저장된 자리, detached: 독립 창으로 둘 에이전트
  sync({ agents, dockUrl, petUrl, positions, dockPosition, detached, flags }) {
    const plan = fleetPlan(agents, [...this._windows.keys()], detached);
    this._docked = plan.docked;
    for (const id of plan.close) {
      this._windows.get(id).close();
      this._windows.delete(id);
    }
    for (const id of plan.open) {
      const win = new PetWindow({
        agentId: id, preload: this._preload, guardUrl: this._guardUrl, onMoved: (pos) => this._onMoved(id, pos),
      });
      this._windows.set(id, win);
      win.open(petUrl, positions[id] || null, plan.detached.indexOf(id));
    }
    if (plan.docked.length) {
      if (this._dock.exists) this._dock.setCount(plan.docked.length);
      else this._dock.open(dockUrl, dockPosition, plan.docked.length);
    } else {
      this._dock.close();
    }
    this._dock.apply(flags);
    for (const win of this._windows.values()) win.apply(flags);
    // 새로 연 창(끌어 낸 펫, 다시 연 독)에 마지막 상태를 준다. HUD 는 바뀔 때만 올린다
    if (this._last && (plan.open.length || plan.docked.length)) this.push(this._last);
  }

  // HUD 가 올린 묶음({agents, states, connected})을 독에는 독에 든 것만, 독립 창에는 제 에이전트 것만 나눠 준다
  push({ agents, states, connected }) {
    this._last = { agents, states, connected };
    const docked = agents.filter((a) => this._docked.includes(a.id));
    this._dock.push({ agents: docked, states, connected: !!connected });
    for (const [id, win] of this._windows) {
      const agent = agents.find((a) => a.id === id);
      if (!agent) continue;
      win.push({ agent, connected: !!connected, ...(states[id] || {}) });
    }
  }

  // 독에서 끌려 나온 창을 커서에 맞춰 옮긴다. 아직 창이 없으면(동기화 전) 아무것도 하지 않는다
  drag(agentId, x, y) { this._windows.get(agentId)?.dragTo(x, y); }

  // 끌기가 끝났다. 자리를 알린다
  settle(agentId) { this._windows.get(agentId)?.settle(); }

  closeAll() {
    this._dock.close();
    for (const win of this._windows.values()) win.close();
    this._windows.clear();
    this._docked = [];
  }
}

module.exports = { PetFleet };
