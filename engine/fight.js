// FIGHT: a fight written as PHRASES (face-off, exchange, bind, pause, reset, finish) and compiled into ordinary keys
// for both fighters, plus the clash windows, the duel window, the body impacts and the two-hand windows (docs/FIGHT.md).
// Pure module (no three.js). tools/fight.mjs runs it on a film and writes the result into the film, every generated
// key tagged with "note": "fight:<id> ...", so compiling again replaces exactly what it made.
//
//   "fights": [{ "id": "duel", "a": "hero", "b": "target", "t": 2.0, "phrases": [
//       { "do": "face-off", "dur": 2.4, "gap": 3.0, "circle": 0.5 },
//       { "do": "exchange", "by": "b", "attack": "kesa-giri", "result": "clash" },
//       { "do": "exchange", "by": "a", "attack": "tsuki", "result": "miss" },
//       { "do": "bind", "dur": 1.6, "winner": "a" },
//       { "do": "finish", "by": "a", "attack": "kiri-oroshi", "fall": "kneel", "zanshin": 1.5 } ] }]
//
// The spacing is MEASURED, not guessed: library/fight-reach.json (tools/fight_reach.mjs) has every move's blade at its
// key beat, so a clash puts the two blades across each other at the contact, a hit puts the cutting part (75% of the
// blade) at the body, a dodge is checked to clear the blade. The timing: the attack's contact beat lands at a time, the
// block is set `lead` before it, a reaction starts on the contact frame.
import { expandMoves } from './moves.js';

export const TAG = 'fight:';
const r3 = (v) => +v.toFixed(3);
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/** closest points of segments p1-q1 and p2-q2: { d, s (on the first), t (on the second) } */
export function segSeg(p1, q1, p2, q2) {
  const d1 = sub(q1, p1), d2 = sub(q2, p2), r = sub(p1, p2);
  const a = dot(d1, d1), e = dot(d2, d2), f = dot(d2, r), c = dot(d1, r), b = dot(d1, d2);
  const den = a * e - b * b;
  let s = den > 1e-9 ? clamp((b * f - c * e) / den, 0, 1) : 0, t = (b * s + f) / e;
  if (t < 0) { t = 0; s = clamp(-c / a, 0, 1); } else if (t > 1) { t = 1; s = clamp((b - c) / a, 0, 1); }
  const c1 = add(p1, mul(d1, s)), c2 = add(p2, mul(d2, t));
  return { d: Math.hypot(...sub(c1, c2)), s, t };
}
function pointSeg(p, a, b) {
  const ab = sub(b, a), u = clamp(dot(sub(p, a), ab) / Math.max(1e-9, dot(ab, ab)), 0, 1);
  return Math.hypot(...sub(p, add(a, mul(ab, u))));
}

const faceRy = (a, b) => Math.atan2(b.x - a.x, b.z - a.z);
const dist = (a, b) => Math.hypot(b.x - a.x, b.z - a.z);

/** where a fighter stands and faces at time t (after the keys before it), and its last pose name */
export function stateAt(keys, t, moves, clips) {
  const ex = expandMoves([...keys].sort((p, q) => p.t - q.t), moves, clips);
  let x = 0, z = 0, ry = 0, pose = 'chudan', last = -Infinity;
  for (const k of ex) {
    if (k.t > t + 1e-6) break;
    if (k.x !== undefined) x = k.x;
    if (k.z !== undefined) z = k.z;
    if (k.ry !== undefined) ry = k.ry;
    if (k.pose) pose = k.pose;
    last = k.t;
  }
  return { x, z, ry, pose, last };
}

/** compile every film.fights entry into the film (returns { film, plans }); libs = { moves, fight, reach, clips } */
export function compileFights(film, libs) {
  const out = JSON.parse(JSON.stringify(film));
  const plans = [];
  for (const F of out.fights ?? []) plans.push(compileOne(out, F, libs));
  return { film: out, plans };
}

/** remove everything an earlier compile of fight `id` wrote */
export function stripFight(film, id, F = null) {
  const mine = (n) => typeof n === 'string' && n.startsWith(TAG + id + ' ');
  for (const [pid, p] of Object.entries(film.performances ?? {})) {
    p.keys = (p.keys ?? []).filter((k) => !mine(k.note));
    // the two-hand windows this fight wrote last time (a window must stay [start, end]: they are listed in F._twoHand)
    const made = F?._twoHand?.[pid] ?? [];
    if (p.twoHand) p.twoHand = p.twoHand.filter((w) => !made.some((m) => m[0] === w[0] && m[1] === w[1]));
    if (p.twoHand && !p.twoHand.length) delete p.twoHand;
  }
  for (const f of ['clashes', 'duels', 'impacts', 'ramps']) {
    if (!film[f]) continue;
    film[f] = film[f].filter((c) => !mine(c.note));
    if (!film[f].length) delete film[f];
  }
}

function compileOne(film, F, { moves, fight, reach, clips }) {
  const R = { lead: 0.083, react: 0.12, setup: 0.3, minGap: 0.75, stepSpeed: 1.4, clashS: 0.6, hitDepth: 0.04, dodgeClear: 0.28, ...fight.rules };
  const id = F.id ?? 'fight';
  stripFight(film, id, F);
  const ids = { a: F.a, b: F.b };
  const P = film.performances;
  if (!P[F.a] || !P[F.b]) throw new Error(`fight ${id}: a and b must name performances (got ${F.a}, ${F.b})`);
  const note = (s) => `${TAG}${id} ${s}`;
  const FPS = film.fps ?? 24, FR = 1 / FPS;

  // ---- fighter state
  const S = {};
  for (const side of ['a', 'b']) {
    const st = stateAt(P[ids[side]].keys ?? [], F.t, moves, clips);
    const at = F.at?.[side];
    S[side] = { id: ids[side], x: at ? at[0] : st.x, z: at ? at[1] : st.z, ry: st.ry, pose: st.pose, free: F.t, keys: [], one: [] };
  }
  const other = (s) => (s === 'a' ? 'b' : 'a');
  const face = () => { S.a.ry = faceRy(S.a, S.b); S.b.ry = faceRy(S.b, S.a); };
  const key = (s, t, pose, extra = {}, what = '') => {
    S[s].keys.push({ t: r3(t), pose, x: r3(S[s].x), z: r3(S[s].z), ry: r3(S[s].ry), ...extra, note: note(what) });
    S[s].pose = pose;
  };
  const hold = (s, t, what = 'hold') => key(s, t, S[s].pose, {}, what);
  /** the beats of a move as plain keys (positions from the fighter's state); returns the keys and the end time */
  const play = (s, name, t, { speed = 1, cutAfter = null } = {}) => {
    if (!Array.isArray(moves[name])) throw new Error(`fight ${id}: "${name}" is not a beat move in library/moves.json`);
    let ex = expandMoves([{ t, move: name, x: S[s].x, z: S[s].z, ry: S[s].ry, speed }], moves, clips);
    if (cutAfter !== null) ex = ex.slice(0, cutAfter + 1);
    ex.forEach((k, i) => S[s].keys.push({ ...k, t: r3(k.t), x: r3(k.x), z: r3(k.z), ry: r3(k.ry), note: note(i === 0 ? `${name}` : `${name} beat ${i}`) }));
    const last = ex[ex.length - 1];
    S[s].x = last.x; S[s].z = last.z; S[s].ry = last.ry; S[s].pose = last.pose ?? S[s].pose;
    if ((fight.moves[name]?.hands ?? 2) === 1) S[s].one.push([t, last.t]);
    return last.t;
  };
  const info = (name, role) => {
    const m = fight.moves[name];
    if (!m) throw new Error(`fight ${id}: "${name}" is not in library/fight.json`);
    if (role && m.role !== role && !(role === 'answer' && ['parry', 'dodge', 'react'].includes(m.role)))
      throw new Error(`fight ${id}: "${name}" is a ${m.role}, not a${role === 'attack' ? 'n' : ''} ${role}`);
    const r = reach.moves[name];
    if (!r || r.error) throw new Error(`fight ${id}: no measurement for "${name}": node tools/fight_reach.mjs`);
    return { ...m, ...r };
  };
  // a point of the defender's own frame (x = his left, z forward) in the attacker's start frame, the defender at gap g
  const toA = (p, g) => [-p[0], p[1], g - p[2]];
  const bladeA = (r) => [r.blade.b20, r.blade.tip];
  const bladeD = (r, g) => [toA(r.blade.b20, g), toA(r.blade.tip, g)];

  /** the gap (start to start) that makes the result happen, and how well */
  function solveGap(att, ans, result) {
    if (result === 'clash') {
      // the block meets the SWING: over the measured sweep into the contact (fight-reach.json), the step where the
      // attacker's blade passes closest to the set block, for every gap; the best gap crosses them square, around
      // clashS of the attacker's blade, as late in the swing as possible (the blade at full speed)
      const sweep = att.sweep ?? [{ dt: att.t, b20: att.blade.b20, tip: att.blade.tip }];
      let best = null;
      for (let g = 0.8; g <= 4.0; g += 0.005) {
        const [b0, b1] = bladeD(ans, g);
        sweep.forEach((st, k) => {
          const c = segSeg(st.b20, st.tip, b0, b1);
          const sOnA = 0.2 + 0.8 * c.s;                     // fraction of the WHOLE blade (the segment starts at 20%)
          const late = (sweep.length - 1 - k) / Math.max(1, sweep.length - 1);
          const cost = c.d + 0.05 * Math.abs(sOnA - R.clashS) + 0.03 * late + (sOnA < 0.3 || sOnA > 0.92 ? 1 : 0);
          if (!best || cost < best.cost) best = { cost, g, d: c.d, s: sOnA, dt: st.dt };
        });
      }
      return best;
    }
    const g = att.blade.b75[2] + R.hitDepth;                   // the cutting part of the blade at the defender's middle
    return { g, d: 0, s: 0.75, dt: att.t };
  }

  const plan = [];
  let t = F.t;
  face();
  hold('a', t, 'start'); hold('b', t, 'start');
  for (const [pi, ph] of F.phrases.entries()) {
    const row = { i: pi, do: ph.do, t: r3(t), at: { a: [r3(S.a.x), r3(S.a.z)], b: [r3(S.b.x), r3(S.b.z)] } };
    if (ph.do === 'face-off' || ph.do === 'reset') {
      // both take their guard and settle at the gap, circling the middle by `circle` radians
      const dur = ph.dur ?? 2, g0 = dist(S.a, S.b), g1 = ph.gap ?? g0, circ = ph.circle ?? 0;
      const guard = (s) => (typeof ph.guard === 'object' ? ph.guard?.[s] : ph.guard) ?? (ph.do === 'reset' ? S[s].pose : 'chudan');
      const mx = (S.a.x + S.b.x) / 2, mz = (S.a.z + S.b.z) / 2, th0 = Math.atan2(S.a.x - mx, S.a.z - mz);
      const n = Math.max(1, Math.ceil(dur / 0.6));
      for (let i = 1; i <= n; i++) {
        const u = i / n, th = th0 + circ * u, rr = (g0 + (g1 - g0) * u) / 2;
        S.a.x = mx + Math.sin(th) * rr; S.a.z = mz + Math.cos(th) * rr;
        S.b.x = mx - Math.sin(th) * rr; S.b.z = mz - Math.cos(th) * rr;
        face();
        key('a', t + dur * u, guard('a'), {}, `${ph.do} ${i}/${n}`);
        key('b', t + dur * u, guard('b'), {}, `${ph.do} ${i}/${n}`);
      }
      t += dur;
      Object.assign(row, { gap: r3(dist(S.a, S.b)), end: r3(t) });
    } else if (ph.do === 'pause') {
      t += ph.dur ?? 1;
      hold('a', t, 'pause'); hold('b', t, 'pause');
      row.end = r3(t);
    } else if (ph.do === 'exchange' || ph.do === 'finish') {
      const X = ph.by, Y = other(X);
      const att = info(ph.attack, 'attack');
      const result = ph.do === 'finish' ? 'hit' : (ph.result ?? 'clash');
      let ansName = ph.answer && ph.answer !== 'auto' ? ph.answer : null;
      if (!ansName) {
        const role = result === 'clash' ? 'parry' : result === 'miss' ? 'dodge' : 'react';
        ansName = role === 'react' ? 'stagger-back'
          : Object.entries(fight.moves).find(([, m]) => m.role === role && (m.covers ?? []).includes(att.line))?.[0];
        if (!ansName) throw new Error(`fight ${id} phrase ${pi}: no ${role} in library/fight.json covers the line "${att.line}" of ${ph.attack}`);
      }
      const ans = info(ansName, 'answer');
      if (result === 'clash' && ans.role !== 'parry') throw new Error(`fight ${id} phrase ${pi}: a clash needs a parry (got ${ansName})`);
      const sol = solveGap(att, ans, result);
      const g = Math.max(sol.g, R.minGap);
      // set-up: close (or open) the distance and take the attack's own first guard; `retreat` = the defender gives ground
      const d0 = dist(S[X], S[Y]), dd = g - d0, mover = ph.retreat ? Y : X;
      const setup = Math.max(R.setup, Math.abs(dd) / R.stepSpeed + 0.2);
      const t0 = Math.max(t, S[X].free, S[Y].free);
      hold(X, t0, 'set'); hold(Y, t0, 'set');
      if (Math.abs(dd) > 0.02) {
        const ux = (S[mover].x - S[other(mover)].x) / d0, uz = (S[mover].z - S[other(mover)].z) / d0;
        S[mover].x += ux * dd; S[mover].z += uz * dd;
      }
      face();
      const from = moves[ph.attack][0].pose;
      key(X, t0 + setup, from, {}, `set ${ph.attack}`);
      key(Y, t0 + setup, S[Y].pose === 'stagger' ? 'chudan' : S[Y].pose, {}, 'set');
      const speed = ph.speed ?? 1;
      let T = t0 + setup + (ph.pause ?? 0.25);
      let tc = T + (result === 'clash' ? sol.dt : att.t) / speed;
      let ta = result === 'hit' ? tc : tc - ans.t - R.lead;
      const ready = t0 + setup + 0.05;
      if (result !== 'hit' && ta < ready) { T += ready - ta; tc += ready - ta; ta = ready; }
      hold(X, T - 0.01, 'still');
      const endX = play(X, ph.attack, T, { speed, cutAfter: ph.do === 'finish' ? moves[ph.attack].length - 2 : null });
      let endY;
      if (result === 'hit') {
        hold(Y, tc - FR, 'struck');
        if (ph.do === 'finish') {
          // the struck fighter: snaps back on the contact frame, folds to his knees, stays down
          key(Y, tc + 0.08, 'stagger', { ease: 'snap', drag: 0 }, 'hit');
          key(Y, tc + 0.5, 'stagger', { crouch: 0.2 }, 'reel');
          key(Y, tc + 1.0, 'kneel-collapse', { settle: 0.6 }, 'falls');
          endY = tc + 1.0;
          if ((ph.fall ?? 'kneel') === 'down') endY = play(Y, 'fall-back', tc + 1.1);
          S[Y].one.push([tc, Infinity]);                   // the sword hangs in one hand from here on
        } else {
          endY = play(Y, ansName, tc);
        }
        const part = att.line === 'shomen' ? 'head' : att.line === 'yoko' ? 'belly' : 'chest';
        (film.impacts ??= []).push({ t: r3(tc), at: `${S[Y].id}.${part}`, intensity: ph.do === 'finish' ? 1.0 : 0.7, ink: ph.do === 'finish', note: note(`hit ${ph.attack}`) });
      } else {
        hold(Y, ta - 0.01, 'reads it');
        endY = play(Y, ansName, ta);
      }
      if (result === 'clash') {
        // the clash aim turns the defender's wrist the last centimetres; 35 deg (the default) left the bench's overhead
        // block 4.7 cm short of the cut at the planned instant, so a tight plan gets more turn (the validator warns past 60)
        (film.clashes ??= []).push({ t: r3(tc), until: r3(tc + (ph.hold ?? 0.12)), attacker: S[X].id, defender: S[Y].id, s: r3(sol.s),
          ...(sol.d > 0.04 ? { maxDeg: 50 } : {}), note: note(`clash ${ph.attack} / ${ansName}`) });
      }
      // checks on the measured poses at the contact: the bodies apart, a dodge clear of the blade
      const rootX = att.root, rootY = toA([ans.root[0], 0, ans.root[1]], g);
      const apart = Math.hypot(rootY[0] - rootX[0], rootY[2] - rootX[1]);
      const warn = [];
      if (apart < R.minGap) warn.push(`bodies ${apart.toFixed(2)} m apart at the contact (min ${R.minGap})`);
      if (result === 'clash' && sol.d > 0.15) warn.push(`blades ${(sol.d * 100).toFixed(0)} cm apart before the clash aim (it turns the wrist up to 35 deg)`);
      if (result === 'miss') {
        const arc = [...(att.sweep ?? []), { b20: att.blade.b20, tip: att.blade.tip }];
        const clear = Math.min(...arc.flatMap((st) => [pointSeg(toA(ans.body.chest, g), st.b20, st.tip), pointSeg(toA(ans.body.head, g), st.b20, st.tip)]));
        row.clear = r3(clear);
        if (clear < R.dodgeClear) warn.push(`the dodge clears the blade by ${(clear * 100).toFixed(0)} cm only (want ${R.dodgeClear * 100})`);
      }
      S[X].free = endX; S[Y].free = endY;
      t = Math.max(endX, ph.do === 'finish' ? tc + 0.3 : endY);
      if (ph.do === 'finish') {
        const z = ph.zanshin ?? 1.5;
        hold(X, endX + z, 'zanshin');
        t = endX + z;
        if (ph.chiburi) t = play(X, 'chiburi', t + 0.05);
        S[X].free = t;
        hold(Y, Math.max(t, endY + 0.5), 'down');
      }
      Object.assign(row, { by: S[X].id, attack: ph.attack, answer: ansName, result, gap: r3(g), contact: r3(tc), s: r3(sol.s),
        bladeGap: r3(sol.d), apart: r3(apart), end: r3(t), ...(warn.length ? { warn } : {}) });
    } else if (ph.do === 'bind') {
      // tsubazeriai: both step in, blades locked near the guards, a push, the loser is shoved back
      const b = info('bind', 'bind');
      let best = null;
      for (let g = 1.0; g <= 3.0; g += 0.005) {
        const c = segSeg(...bladeA(b), ...bladeD(b, g));
        const cost = c.d + 0.1 * Math.abs(0.2 + 0.8 * c.s - 0.3);
        if (!best || cost < best.cost) best = { cost, g, d: c.d, s: 0.2 + 0.8 * c.s };
      }
      const t0 = Math.max(t, S.a.free, S.b.free);
      const d0 = dist(S.a, S.b), dd = best.g - d0;
      hold('a', t0, 'set'); hold('b', t0, 'set');
      const ux = (S.a.x - S.b.x) / d0, uz = (S.a.z - S.b.z) / d0;
      S.a.x += ux * dd / 2; S.a.z += uz * dd / 2; S.b.x -= ux * dd / 2; S.b.z -= uz * dd / 2;
      face();
      const setup = Math.max(R.setup, Math.abs(dd) / R.stepSpeed + 0.2);
      key('a', t0 + setup, 'chudan', {}, 'set bind'); key('b', t0 + setup, 'chudan', {}, 'set bind');
      const T = t0 + setup + 0.1, dur = Math.max(1.2, ph.dur ?? 1.6);
      play('a', 'bind', T); play('b', 'bind', T);
      const W = ph.winner ?? 'a', L = other(W);
      // the struggle: a push and a give, then the winner's shove
      key(W, T + dur - 0.35, 'bind', { tx: 0.32, crouch: 0.24 }, 'bind push');
      key(L, T + dur - 0.35, 'bind', { tx: 0.12, crouch: 0.16 }, 'bind give');
      (film.clashes ??= []).push({ t: r3(T + 0.25), until: r3(T + dur), attacker: S[W].id, defender: S[L].id, s: r3(best.s), note: note('bind') });
      const endL = play(L, 'stagger-back', T + dur);
      const endW = play(W, 'step-in', T + dur + 0.05);
      S[W].free = endW; S[L].free = endL;
      t = Math.max(endW, endL);
      Object.assign(row, { winner: S[W].id, gap: r3(best.g), contact: r3(T + 0.25), s: r3(best.s), bladeGap: r3(best.d), end: r3(t) });
    } else {
      throw new Error(`fight ${id} phrase ${pi}: unknown "do": ${ph.do} (face-off, exchange, bind, pause, reset, finish)`);
    }
    plan.push(row);
  }
  const tEnd = t;
  // write: keys, the duel window, two-hand windows (the whole fight minus the one-handed moves)
  for (const s of ['a', 'b']) {
    const p = P[S[s].id];
    const later = (p.keys ?? []).filter((k) => k.t > F.t + 1e-6 && k.t < tEnd - 1e-6 && !(typeof k.note === 'string' && k.note.startsWith(TAG)));
    if (later.length) throw new Error(`fight ${id}: ${S[s].id} has hand-written keys inside the fight (${F.t}-${r3(tEnd)} s): ${later.map((k) => k.t).join(', ')}`);
    // one key per instant: where a phrase starts on the very time the last one ended, the later-written key wins
    const gen = [];
    for (const k of S[s].keys.map((k, i) => ({ k, i })).sort((u, v) => u.k.t - v.k.t || u.i - v.i).map((o) => o.k)) {
      if (gen.length && k.t - gen[gen.length - 1].t < 0.004) gen[gen.length - 1] = k;
      else gen.push(k);
    }
    // the fighter's last hand-written key at the fight's start time is replaced by the fight's own first key
    const before = (p.keys ?? []).filter((k) => !(Math.abs(k.t - gen[0].t) < 0.004 && !(typeof k.note === 'string' && k.note.startsWith(TAG))));
    p.keys = [...before, ...gen].sort((u, v) => u.t - v.t);
    let wins = [[F.t, tEnd]];
    for (const [o0, o1] of S[s].one) {
      wins = wins.flatMap(([w0, w1]) => (o1 <= w0 || o0 >= w1 ? [[w0, w1]] : [[w0, o0 - 0.1], [o1 + 0.1, w1]]).filter(([u, v]) => v - u > 0.2));
    }
    const made = wins.map(([u, v]) => [r3(u), r3(Math.min(v, tEnd))]);
    p.twoHand = [...(p.twoHand ?? []), ...made].sort((u, v) => u[0] - v[0]);
    (F._twoHand ??= {})[S[s].id] = made;
  }
  (film.duels ??= []).push({ a: F.a, b: F.b, from: r3(F.t), to: r3(tEnd), note: note('duel') });
  F._plan = plan;
  F._end = r3(tEnd);
  if (F.camera === 'auto') fightCamera(film, F, plan, ids, note);
  return { id, end: tEnd, plan };
}

// ---------------------------------------------------------------------------------------------------------------------
// THE FIGHT CAMERA (fight "camera": "auto"): the shots come from the compiled plan, by duel grammar (docs/FIGHT.md):
// - one side of the line between the fighters for the whole fight (the 180-degree rule: screen direction never flips);
//   the side is F.cameraSide (1 | -1) or the one with the more open sky in the stage's light (1 by default)
// - face-off: a wide two-shot, side-on, a slow orbit; a later face-off: lower, tighter (tension)
// - exchange: the wind-up as a medium of the attacker over the defender's shoulder (he faces the lens), then, 0.22 s
//   before the contact, a cut to the side-on two-shot where the blades meet mid-frame; the impact punch, hit-stop and
//   sparks are the engine's, from the detected contact
// - bind: low and side-on, pushing in; pause: the defender's eyes over the attacker's shoulder
// - finish: the attacker's eyes; a low wide for the cut with a slow-motion ramp on the contact; the aftermath wide
// Every beat is in BODY time ("tb"), so the hit-stops and the ramp can never push a cut off its contact.
function fightCamera(film, F, plan, ids, note) {
  const deg = 180 / Math.PI;
  const wrap = (a) => ((a + 540) % 360) - 180;
  const side = F.cameraSide ?? 1;
  const lineAz = (row) => {                                   // world az of the side-on camera for this phrase
    const [ax, az] = row.at.a, [bx, bz] = row.at.b, dx = bx - ax, dz = bz - az;
    return Math.atan2(side * dz, -side * dx) * deg;
  };
  const towards = (row, who) => {                             // world az from `who` to the other fighter
    const [ax, az] = row.at.a, [bx, bz] = row.at.b;
    return (who === 'a' ? Math.atan2(bx - ax, bz - az) : Math.atan2(ax - bx, az - bz)) * deg;
  };
  // the over-the-shoulder offset (basis "target", az near 0 = from the target's side) that stays on our side of the line
  const ots = (row, who, mag) => Math.sign(wrap(lineAz(row) - towards(row, who)) || 1) * mag;
  const W = { rig: 'compose', fov: 34, feel: 'dolly', guard: false };
  // a vertical frame is narrow: a side-on two-shot of fighters 2-3 m apart cannot hold both (measured 29 Nov: 17 of 18
  // shots of the first draft lost a fighter). Turn the camera off the side-on position, towards the line between them,
  // until the two fit across the frame: the apparent gap is gap * sin(theta); theta = 90 is side-on.
  const aspect = (film.width ?? 1080) / (film.height ?? 1920);
  const wideTurn = (row, size, mag = 1, fit = F.fit ?? 0.95) => {
    const a = row.at.a, b = row.at.b, g = Math.max(row.gap ?? 0, Math.hypot(b[0] - a[0], b[1] - a[1]));
    const frameW = (1.8 / size) * aspect;                      // metres across the frame at the fighters
    const th = Math.asin(Math.min(1, fit * frameW / Math.max(g, 0.5))) * deg;
    return th >= 90 ? 0 : mag * (90 - Math.max(25, th));
  };
  const both = [ids.a, ids.b];
  const beats = [], ramps = [];
  let faceoffs = 0;
  let curRow = null;
  const push = (b) => {
    if (b.subjects?.length === 2 && !b.basis) {               // a two-shot: turn it so both fit the narrow frame
      const sz = Math.min(...['size', 'size0', 'size1'].map((k) => b[k]).filter((v) => v));
      const d = wideTurn(curRow, sz, F.cameraSide ?? 1, b.fit);
      delete b.fit;
      for (const k of ['az', 'az0', 'az1']) if (b[k] !== undefined) b[k] = r3(b[k] + d);
    }
    if (!beats.length || b.tb > beats[beats.length - 1].tb + 0.05) beats.push(b); };
  for (const r of plan) {
    curRow = r;
    const L = lineAz(r);
    if (r.do === 'face-off' || r.do === 'reset') {
      const later = faceoffs++ > 0;
      push({ ...W, tb: r3(r.t + 0.05), cut: beats.length > 0, subjects: both, az0: r3(L - 8), az1: r3(L + 8), elev: later ? -4 : 5,
        size: later ? 0.5 : 0.4, screen: [0.5, 0.56], note: note(later ? 'camera: face-off again, lower and tighter' : 'camera: wide face-off, side-on') });
    } else if (r.do === 'exchange' || r.do === 'finish') {
      const X = r.by === ids.a ? 'a' : 'b', Y = X === 'a' ? 'b' : 'a';
      if (r.do === 'finish') {
        push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: [ids[X]], basis: 'target', target: ids[Y], az: r3(ots(r, X, 14)), elev: 1,
          aim: 'head', size: 2.2, screen: [0.5, 0.5], fov: 30, feel: 'locked', note: note('camera: the attacker\'s eyes before the last cut') });
        push({ ...W, tb: r3(r.contact - 0.35), cut: true, subjects: [ids[X], ids[Y]], az0: r3(L + 18), az1: r3(L + 8), elev: -9,
          size0: 0.46, size1: 0.56, screen: [0.5, 0.58], fit: 1.6, note: note('camera: the last cut, low and wide, slow motion on the contact') });
        ramps.push({ tb: r3(r.contact - 0.06), rate: 0.25, in: 0.04, hold: 0.7, out: 0.25, note: note('the last cut') });
        push({ ...W, tb: r3(r.contact + 0.9), cut: true, subjects: [ids[X], ids[Y]], az0: r3(L - 24), az1: r3(L - 32), elev: 7,
          size0: 0.36, size1: 0.44, screen: [0.5, 0.56], feel: 'crane', note: note('camera: the aftermath, wide') });
      } else {
        push({ ...W, tb: r3(r.t + 0.1), cut: true, subjects: [ids[X]], basis: 'target', target: ids[Y], az: r3(ots(r, X, 24)), elev: 3,
          size: 1.0, screen: [0.5, 0.55], fov: 32, note: note(`camera: ${ids[X]} winds up (${r.attack}) over ${ids[Y]}'s shoulder`) });
        push({ ...W, tb: r3(r.contact - 0.22), cut: true, subjects: [ids[X], ids[Y]], az0: r3(L + (X === 'a' ? 10 : -10)), az1: r3(L), elev: 2,
          size: 0.56, screen: [0.5, 0.56], feel: 'handheld', note: note(`camera: the ${r.result}, side-on`) });
      }
    } else if (r.do === 'bind') {
      push({ ...W, tb: r3(r.t + 0.15), cut: true, subjects: both, az: r3(L + 28), elev: -8, size0: 0.5, size1: 0.72, screen: [0.5, 0.6], fit: 1.5,
        note: note('camera: the bind, low, pushing in') });
    } else if (r.do === 'pause' && (r.end - r.t) >= 0.6) {
      const prev = plan[r.i - 1], X = prev?.by === ids.b ? 'b' : 'a', Y = X === 'a' ? 'b' : 'a';
      push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: [ids[Y]], basis: 'target', target: ids[X], az: r3(ots(r, Y, 16)), elev: 1,
        aim: 'head', size: 2.0, screen: [0.5, 0.5], fov: 30, feel: 'locked', note: note(`camera: ${ids[Y]}'s eyes`) });
    }
  }
  // replace what an earlier compile of this fight wrote; keep the film's own beats outside the fight
  const mine = (n) => typeof n === 'string' && n.startsWith(TAG + (F.id ?? 'fight') + ' ');
  const keep = (film.camera ?? []).filter((b) => !mine(b.note) && ((b.tb ?? b.act ?? b.t) < F.t - 1e-6 || (b.tb ?? b.act ?? b.t) > F._end + 1e-6));
  if (!keep.length && beats.length) beats[0] = { ...beats[0], tb: 0 };   // nothing before the fight: its first shot opens the film
  film.camera = [...keep, ...beats].sort((u, v) => (u.tb ?? u.act ?? u.t) - (v.tb ?? v.act ?? v.t));
  if (!film.camera.length || (film.camera[0].tb ?? film.camera[0].act ?? film.camera[0].t) > 0) film.camera[0] = { ...film.camera[0], cut: false };
  film.ramps = [...(film.ramps ?? []).filter((x) => !mine(x.note)), ...ramps].sort((u, v) => (u.tb ?? u.t) - (v.tb ?? v.t));
  if (!film.ramps.length) delete film.ramps;
  (film.cameraOpts ??= {}).solver = 2;
}
