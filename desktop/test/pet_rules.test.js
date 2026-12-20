const test = require('node:test');
const assert = require('node:assert/strict');

const {
  PET_SIZE, DOCK_ITEM, DOCK_PAD, petVisible, petPlacement, dockSize, dockPlacement, dockSide, fleetPlan, validAction, validDrag, insideRect, centerOf,
} = require('../pet_rules');

const online = { hudFocused: true, hudShown: true, backendOnline: true };

test('petVisible: away shows only while the HUD window is not in front', () => {
  assert.equal(petVisible({ ...online, mode: 'away' }), false);
  assert.equal(petVisible({ ...online, mode: 'away', hudFocused: false }), true);
  assert.equal(petVisible({ ...online, mode: 'away', hudShown: false, hudFocused: false }), true);
});

test('petVisible: always and off ignore focus, no backend hides every mode', () => {
  assert.equal(petVisible({ ...online, mode: 'always' }), true);
  assert.equal(petVisible({ ...online, mode: 'off', hudFocused: false }), false);
  assert.equal(petVisible({ ...online, mode: 'always', backendOnline: false }), false);
  assert.equal(petVisible({ ...online, mode: 'bogus', hudFocused: false }), false);
});

const primary = { workArea: { x: 0, y: 25, width: 1440, height: 875 } };
const second = { workArea: { x: 1440, y: 0, width: 1920, height: 1080 } };

test('petPlacement keeps a saved spot that is still on a display', () => {
  assert.deepEqual(petPlacement({ x: 2000, y: 300 }, [primary, second], primary), { x: 2000, y: 300 });
  assert.deepEqual(petPlacement({ x: 100, y: 100 }, [primary], primary, 3), { x: 100, y: 100 });
});

test('petPlacement falls back to the primary bottom-right, one slot per window, when the spot is off screen or missing', () => {
  const corner = { x: 1440 - PET_SIZE.width - 24, y: 25 + 875 - PET_SIZE.height - 24 };
  assert.deepEqual(petPlacement({ x: 2000, y: 300 }, [primary], primary), corner);
  assert.deepEqual(petPlacement(null, [primary], primary), corner);
  assert.deepEqual(petPlacement({ x: 1.5, y: 'a' }, [primary], primary), corner);
  assert.deepEqual(petPlacement(null, [primary], primary, 1), { ...corner, x: corner.x - PET_SIZE.width - 8 });
  assert.equal(petPlacement(null, [primary], primary, 9).x, 0);
});

test('dockPlacement keeps a saved spot on a display, otherwise top center of the primary display', () => {
  const size = dockSize(5);
  assert.deepEqual(dockPlacement({ x: 300, y: 500 }, [primary], primary, size), { x: 300, y: 500 });
  assert.deepEqual(dockPlacement(null, [primary], primary, size), { x: Math.round((1440 - size.width) / 2), y: 25 });
  assert.deepEqual(dockPlacement({ x: 5000, y: 5000 }, [primary], primary, size), dockPlacement(null, [primary], primary, size));
});

test('dockSide hangs the shelf from the top while the dock sits in the upper half of its display', () => {
  const size = dockSize(2);
  assert.equal(dockSide({ x: 500, y: 25, ...size }, [primary, second]), 'top');
  assert.equal(dockSide({ x: 500, y: 900 - size.height, ...size }, [primary, second]), 'bottom');
  assert.equal(dockSide({ x: 1500, y: 700, ...size }, [primary, second]), 'bottom');
  assert.equal(dockSide({ x: 9000, y: 9000, ...size }, []), 'bottom');
});

test('dockSize grows with the number of docked pets', () => {
  assert.deepEqual(dockSize(0), { width: DOCK_PAD * 2, height: DOCK_ITEM.height });
  assert.equal(dockSize(3).width, DOCK_PAD * 2 + 3 * DOCK_ITEM.width);
  assert.equal(dockSize(-1).width, DOCK_PAD * 2);
});

test('fleetPlan docks every pet unless detached, opens and closes standalone windows to match', () => {
  const agents = [{ id: 'main' }, { id: 'studio', pet: true }, { id: 'ion', pet: false }, { id: 'clerk' }];
  assert.deepEqual(fleetPlan(agents, [], []), { wanted: ['main', 'studio', 'clerk'], docked: ['main', 'studio', 'clerk'], detached: [], open: [], close: [] });
  assert.deepEqual(fleetPlan(agents, ['main'], ['studio', 'ion', 'ghost']), {
    wanted: ['main', 'studio', 'clerk'], docked: ['main', 'clerk'], detached: ['studio'], open: ['studio'], close: ['main'],
  });
  assert.deepEqual(fleetPlan([], ['main'], ['main']).close, ['main']);
});

test('insideRect and centerOf', () => {
  const rect = { x: 100, y: 100, width: 200, height: 50 };
  assert.deepEqual(centerOf(rect), { x: 200, y: 125 });
  assert.equal(insideRect({ x: 150, y: 120 }, rect), true);
  assert.equal(insideRect({ x: 301, y: 120 }, rect), false);
});

test('validAction keeps known actions with their fields and an agent id, drops the rest', () => {
  assert.deepEqual(validAction({ type: 'approve', extra: 1 }), { type: 'approve' });
  assert.deepEqual(validAction({ type: 'approve', agent: 'studio' }), { type: 'approve', agent: 'studio' });
  assert.deepEqual(validAction({ type: 'say', text: '  계속해 ', agent: '../x' }), { type: 'say', text: '계속해' });
  assert.deepEqual(validAction({ type: 'goto', session_id: 'peer-a.b' }), { type: 'goto', session_id: 'peer-a.b' });
  assert.equal(validAction({ type: 'say', text: '' }), null);
  assert.equal(validAction({ type: 'say', text: 'x'.repeat(4001) }), null);
  assert.equal(validAction({ type: 'goto', session_id: '../etc' }), null);
  assert.equal(validAction({ type: 'reload' }), null);
  assert.equal(validAction('approve'), null);
});

test('validDrag keeps start, move, end with an agent and rounded cursor coordinates', () => {
  assert.deepEqual(validDrag({ phase: 'start', agent: 'studio', x: 10.6, y: 20.2 }), { phase: 'start', agent: 'studio', x: 11, y: 20 });
  assert.equal(validDrag({ phase: 'hover', agent: 'studio', x: 1, y: 1 }), null);
  assert.equal(validDrag({ phase: 'end', agent: 'Studio', x: 1, y: 1 }), null);
  assert.equal(validDrag({ phase: 'end', agent: 'studio', x: 'a', y: 1 }), null);
  assert.equal(validDrag(null), null);
});
