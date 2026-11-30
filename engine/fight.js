// FIGHT: a fight written as PHRASES (face-off, exchange, flurry, feint via result, bind, pause, reset, dash-through, get-up, finish) and compiled into ordinary keys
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
    if (p.life && F?._life?.[pid]) p.life = p.life.filter((e) => !F._life[pid].includes(e.join(',')));
    if (p.life && !p.life.length) delete p.life;
  }
  for (const f of ['clashes', 'duels', 'impacts', 'ramps', 'cameraMoves']) {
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
  // the facing keeps its turns: a spin leaves a fighter at ry + 2 pi, and the next face() must not unwind it
  const unwrap = (a, ref) => a + 2 * Math.PI * Math.round((ref - a) / (2 * Math.PI));
  const face = () => { S.a.ry = unwrap(faceRy(S.a, S.b), S.a.ry); S.b.ry = unwrap(faceRy(S.b, S.a), S.b.ry); };
  const key = (s, t, pose, extra = {}, what = '') => {
    S[s].keys.push({ t: r3(t), pose, x: r3(S[s].x), z: r3(S[s].z), ry: r3(S[s].ry), ...extra, note: note(what) });
    S[s].pose = pose;
  };
  const hold = (s, t, what = 'hold') => key(s, t, S[s].pose, {}, what);
  /** the beats of a move as plain keys (positions from the fighter's state); returns the keys and the end time */
  const play = (s, name, t, { speed = 1, cutAfter = null, until = null } = {}) => {
    if (!Array.isArray(moves[name])) throw new Error(`fight ${id}: "${name}" is not a beat move in library/moves.json`);
    let ex = expandMoves([{ t, move: name, x: S[s].x, z: S[s].z, ry: S[s].ry, speed }], moves, clips);
    if (cutAfter !== null) ex = ex.slice(0, cutAfter + 1);
    if (until !== null) ex = ex.filter((k) => k.t < until);   // a move stopped short (a block that is too late)
    ex.forEach((k, i) => S[s].keys.push({ ...k, t: r3(k.t), x: r3(k.x), z: r3(k.z), ry: r3(k.ry), note: note(i === 0 ? `${name}` : `${name} beat ${i}`) }));
    const last = ex[ex.length - 1];
    if (!last) return t;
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
  const lifeWins = [];                      // where the life layer (breath, hand drift) is damped: it moved a clash 5 cm off
  let t = F.t;
  face();
  hold('a', t, 'start'); hold('b', t, 'start');
  // a flurry is a run of quick exchanges: every blow cut off after its follow-through, no held beat, the next one at once
  const phrases = F.phrases.flatMap((ph) => ph.do !== 'flurry' ? [ph]
    : ph.blows.map((b, k) => ({ do: 'exchange', quick: true, pause: 0.02, setup: ph.setup ?? 0.12, result: 'clash', ...b, flurry: k, ...(k === 0 && ph.pause !== undefined ? { pause: ph.pause } : {}) })));
  for (const [pi, ph] of phrases.entries()) {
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
        const role = ['clash', 'late', 'feint'].includes(result) ? 'parry' : result === 'miss' ? 'dodge' : 'react';
        ansName = role === 'react' ? 'stagger-back'
          : Object.entries(fight.moves).find(([, m]) => m.role === role && (m.covers ?? []).includes(att.line))?.[0];
        if (!ansName) throw new Error(`fight ${id} phrase ${pi}: no ${role} in library/fight.json covers the line "${att.line}" of ${ph.attack}`);
      }
      const ans = info(ansName, 'answer');
      if (['clash', 'late', 'feint'].includes(result) && ans.role !== 'parry') throw new Error(`fight ${id} phrase ${pi}: a clash needs a parry (got ${ansName})`);
      const sol = solveGap(att, ans, result === 'feint' ? 'clash' : result);   // a feint is spaced like the clash it baits
      const g = Math.max(sol.g, R.minGap);
      // set-up: close (or open) the distance and take the attack's own first guard; `retreat` = the defender gives ground
      const d0 = dist(S[X], S[Y]), dd = g - d0, mover = ph.retreat ? Y : X;
      const setup = ph.setup !== undefined ? Math.max(ph.setup, Math.abs(dd) / 3.2 + 0.04) : Math.max(R.setup, Math.abs(dd) / R.stepSpeed + 0.2);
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
      let tc = T + (['clash', 'feint'].includes(result) ? sol.dt : att.t) / speed;
      let ta = result === 'hit' ? tc : result === 'late' ? tc - ans.t + (ph.late ?? 0.1) : tc - ans.t - R.lead;
      const ready = ph.quick ? t0 + 0.03 : t0 + setup + 0.05;   // a quick blow: the answer may start while the attacker closes
      if (result !== 'hit' && ta < ready) { T += ready - ta; tc += ready - ta; ta = ready; }
      hold(X, T - 0.01, 'still');
      const cutX = ph.do === 'finish' ? moves[ph.attack].length - 2 : result === 'feint' ? Math.max(1, att.key - 1) : ph.quick ? att.key + 1 : null;
      let endX = play(X, ph.attack, T, { speed, cutAfter: cutX });
      if (result === 'feint') { key(X, endX + 0.22, from, { ease: 'out' }, 'feint drawn back'); endX += 0.22; }
      let endY;
      if (result === 'late') {
        // the block comes late: it is still rising when the cut lands, and the hit goes through it
        hold(Y, ta - 0.01, 'reads it (late)');
        play(Y, ansName, ta, { until: tc - FR });
        key(Y, tc + 0.06, 'stagger', { ease: 'snap', drag: 0 }, 'hit through the block');
        endY = play(Y, 'stagger-back', tc + 0.1);
        const part = att.line === 'shomen' ? 'head' : att.line === 'yoko' ? 'belly' : 'chest';
        (film.impacts ??= []).push({ t: r3(tc), at: `${S[Y].id}.${part}`, intensity: 0.85, ink: !!ph.ink, note: note(`late parry ${ph.attack}`) });
      } else if (result === 'hit') {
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
        endY = play(Y, ansName, ta, { cutAfter: ph.quick && ans.key !== undefined ? ans.key + 1 : null });
      }
      if (result === 'clash') {
        // the clash aim turns the defender's wrist the last centimetres; 35 deg (the default) left the bench's overhead
        // block 4.7 cm short of the cut at the planned instant, so a tight plan gets more turn (the validator warns past 60)
        (film.clashes ??= []).push({ t: r3(tc), until: r3(tc + (ph.hold ?? 0.12)), attacker: S[X].id, defender: S[Y].id, s: r3(sol.s),
          ...(sol.d > 0.04 ? { maxDeg: 60 } : {}), note: note(`clash ${ph.attack} / ${ansName}`) });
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
      lifeWins.push([T - 1.2, tc + 0.5]);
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
      Object.assign(row, { by: S[X].id, attack: ph.attack, answer: ansName, result, gap: r3(g), s: r3(sol.s),
        ...(result === 'feint' ? { bait: r3(tc) } : { contact: r3(tc) }), ...(ph.quick ? { quick: true } : {}),
        ...(ph.flurry !== undefined ? { flurry: ph.flurry } : {}), bladeGap: r3(sol.d), apart: r3(apart), end: r3(t), ...(warn.length ? { warn } : {}) });
    } else if (ph.do === 'get-up') {
      // the fighter on the ground rises; the other holds his ground
      const W = ph.who ?? 'b', t0 = Math.max(t, S[W].free);
      hold('a', t0, 'set'); hold('b', t0, 'set');
      const end = play(W, ph.move ?? 'get-up', t0 + 0.05);
      S[W].free = end;
      hold(other(W), end, 'waits');
      t = end;
      row.end = r3(t); row.who = S[W].id;
    } else if (ph.do === 'dash-through') {
      // THE DASH-THROUGH CUT (docs/ANIME-FIGHTS.md): both charge, cut as they pass, run on and stop back to back; a
      // still beat of `hold` s with nothing happening (the loser stands, unmarked); then he is struck down
      const X = ph.by ?? 'a', Y = other(X);
      const t0 = Math.max(t, S.a.free, S.b.free), g0 = dist(S.a, S.b);
      const ux = (S[Y].x - S[X].x) / g0, uz = (S[Y].z - S[X].z) / g0, px = uz, pz = -ux;   // along the line, and the left of X
      const off = ph.lateral ?? 0.3, run = ph.run ?? 1.0;
      const mx = (S.a.x + S.b.x) / 2, mz = (S.a.z + S.b.z) / 2;
      hold('a', t0, 'set'); hold('b', t0, 'set');
      const T = t0 + (ph.pause ?? 0.9), charge = ph.charge ?? 0.42, tc = T + charge, tf = tc + (ph.hold ?? 1.1);
      // d = how far a fighter has come from his start towards the other's; he passes the middle at d = g0 / 2
      const start = { a: [S.a.x, S.a.z], b: [S.b.x, S.b.z] };
      const place = (s, d) => {
        const sg = s === X ? 1 : -1, st = start[s];
        S[s].x = st[0] + sg * ux * d + sg * px * off; S[s].z = st[1] + sg * uz * d + sg * pz * off;
      };
      const aPose = ph.attack ?? 'yoko-contact', dPose = ph.counter ?? 'kesa-contact';
      const wind = (s) => (s === X ? 'waki-right' : 'kesa-windup');
      key(X, T - 0.01, S[X].pose, {}, 'dash still'); key(Y, T - 0.01, S[Y].pose, {}, 'dash still');
      for (const s of [X, Y]) {
        S[s].ry = unwrap(faceRy(S[s], S[other(s)]), S[s].ry);
        place(s, g0 / 2 - 0.9);                                 // the load: a step in, the blade drawn back
        key(s, T + charge * 0.45, wind(s), { ease: 'antic', crouch: 0.2 }, 'dash load');
        place(s, g0 / 2);                                       // the pass: side by side, mid-way
        key(s, tc, s === X ? aPose : dPose, { ease: 'snap', drag: 0 }, 'dash cut');
        place(s, g0 / 2 + run * 0.55);
        key(s, tc + 0.12, s === X ? 'yoko-finish' : 'kesa-finish', { settle: 0.8 }, 'dash through');
        place(s, g0 / 2 + run);
        key(s, tc + 0.45, s === X ? 'yoko-finish' : 'kesa-finish', { ease: 'out', settle: 0.6 }, 'dash stops');
      }
      // the stillness: the winner holds his follow-through (the blade out), the loser stands with his back to him
      hold(X, tf, 'zanshin'); hold(Y, tf - 0.02, 'stands');
      // the delayed hit: he is cut now, folds, falls
      key(Y, tf + 0.1, 'stagger', { ease: 'snap', drag: 0 }, 'cut lands');
      key(Y, tf + 0.55, 'stagger', { crouch: 0.2 }, 'reel');
      key(Y, tf + 1.05, 'kneel-collapse', { settle: 0.6 }, 'falls');
      let endY = tf + 1.05;
      if ((ph.fall ?? 'kneel') === 'down') endY = play(Y, 'fall-back', tf + 1.15);
      S[Y].one.push([tf, Infinity]);
      (film.impacts ??= []).push({ t: r3(tf + 0.1), at: `${S[Y].id}.${ph.part ?? 'chest'}`, intensity: 1.0, ink: true, note: note('dash-through: the cut lands') });
      // the blades meet once, as they pass: a clash window so the engine shows sparks on the pass
      (film.clashes ??= []).push({ t: r3(tc), until: r3(tc + 0.1), attacker: S[X].id, defender: S[Y].id, s: 0.5, maxDeg: 60, note: note('dash-through: the blades touch') });
      lifeWins.push([T - 0.3, tc + 0.6]);
      S[X].free = tf + 0.5; S[Y].free = endY;
      t = Math.max(S[X].free, endY) + (ph.after ?? 0.2);
      hold(X, t, 'after'); hold(Y, t, 'down');
      Object.assign(row, { by: S[X].id, pass: r3(tc), contact: r3(tc), delayed: r3(tf + 0.1), end: r3(t), gap: r3(g0) });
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
      lifeWins.push([T - 0.2, T + dur]);
      (film.clashes ??= []).push({ t: r3(T + 0.25), until: r3(T + dur), attacker: S[W].id, defender: S[L].id, s: r3(best.s), note: note('bind') });
      const endL = play(L, 'stagger-back', T + dur);
      const endW = play(W, 'step-in', T + dur + 0.05);
      S[W].free = endW; S[L].free = endL;
      t = Math.max(endW, endL);
      Object.assign(row, { winner: S[W].id, gap: r3(best.g), contact: r3(T + 0.25), s: r3(best.s), bladeGap: r3(best.d), end: r3(t) });
    } else {
      throw new Error(`fight ${id} phrase ${pi}: unknown "do": ${ph.do} (face-off, exchange, flurry, feint via result, bind, pause, reset, dash-through, get-up, finish)`);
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
    // a key in a ONE-HANDED POSE (library/fight.json "poses": the sword hangs in one hand, e.g. stand-easy) frees the
    // left hand from the key before it to the next key in another pose: a reset after a get-up kept stand-easy for
    // 1.2 s inside a two-hand window, and the grip solver dragged the left hand across the belly to the low handle
    // (the forearm 8-14 cm into the hips and thigh, anime duel, 30 Nov)
    const oneP = (k) => (fight.poses?.[k.pose]?.hands ?? 2) === 1;
    for (let i = 0; i < gen.length; i++) {
      if (!oneP(gen[i])) continue;
      let j = i;
      while (j + 1 < gen.length && oneP(gen[j + 1])) j++;
      S[s].one.push([i > 0 ? gen[i - 1].t : gen[i].t, j + 1 < gen.length ? gen[j + 1].t : tEnd]);
      i = j;
    }
    let wins = [[F.t, tEnd]];
    for (const [o0, o1] of S[s].one) {
      wins = wins.flatMap(([w0, w1]) => (o1 <= w0 || o0 >= w1 ? [[w0, w1]] : [[w0, o0 - 0.1], [o1 + 0.1, w1]]).filter(([u, v]) => v - u > 0.2));
    }
    const made = wins.map(([u, v]) => [r3(u), r3(Math.min(v, tEnd))]);
    p.twoHand = [...(p.twoHand ?? []), ...made].sort((u, v) => u[0] - v[0]);
    // the life envelope: 1 in the stillnesses, damped to 0 around every blade contact (a held pause let the hand drift
    // bring a planned clash 5 cm off the block: measured 29 Nov, the verify found no contact)
    const lwins = lifeWins.map((w) => [...w]).sort((u, v) => u[0] - v[0]).reduce((m, w) => (m.length && w[0] - m[m.length - 1][1] < 0.9 ? (m[m.length - 1][1] = Math.max(m[m.length - 1][1], w[1]), m) : [...m, w]), []);
    const env = lwins.flatMap(([a, b]) => [[r3(a - 0.35), 1], [r3(a), 0], [r3(b), 0], [r3(b + 0.5), 1]]);
    const madeLife = env.map((e) => e.join(','));
    const old = (p.life ?? []).filter((e) => !(F._life?.[S[s].id] ?? []).includes(e.join(',')));
    p.life = [...old, ...env].sort((u, v) => u[0] - v[0]);
    (F._life ??= {})[S[s].id] = madeLife;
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
  // pair: two-shots frame both bodies (engine/motion.js); the prop guard stays ON (the motion page's default): with it off a
  // pulled-back two-shot put a pine branch across the lens (anime duel, f222-225, 29 Nov)
  // minY: the lens at least 0.55 m over the ground: a low angle at the default 0.14 m sat INSIDE the beach grass for the
  // flurry's low shots (anime duel re-render, f223-225, 29 Nov); the prop guard knows trees and rocks, not grass
  const W = { rig: 'compose', fov: 34, feel: 'dolly', pair: true, minY: 0.55 };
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
  const MINCUT = F.minCut ?? 0.5;                               // no two cuts closer than this (a flurry would strobe)
  const push = (b) => {
    if (b.subjects?.length === 2 && !b.basis) {               // a two-shot: turn it so both fit the narrow frame
      const sz = Math.min(...['size', 'size0', 'size1'].map((k) => b[k]).filter((v) => v));
      const d = wideTurn(curRow, sz, F.cameraSide ?? 1, b.fit);
      delete b.fit;
      for (const k of ['az', 'az0', 'az1']) if (b[k] !== undefined) b[k] = r3(b[k] + d);
    }
    const force = b.force; delete b.force;
    if (!beats.length || b.tb >= beats[beats.length - 1].tb + (force ? 0.05 : MINCUT)) beats.push(b);
  };
  for (const r of plan) {
    curRow = r;
    const L = lineAz(r);
    if (r.do === 'face-off' || r.do === 'reset') {
      const later = faceoffs++ > 0;
      // 9:16 holds a side-on pair only small (the duel opened with both at ~15% of the frame height): a bigger size lets
      // wideTurn swing the shot toward the line, the two fighters overlapping in depth, both still in frame
      const next = plan[plan.indexOf(r) + 1];
      if (r.do === 'face-off' && later && next && (next.do === 'dash-through' || next.do === 'finish')) {
        // the stillness before the decisive move: the two faces, the attacker first (the first render held ~3 s of small
        // wide shots here); each over the other fighter's shoulder, on our side of the line
        const X = next.by === ids.a ? 'a' : 'b', Y = X === 'a' ? 'b' : 'a', dur = Math.max(0.6, r.end - r.t);
        push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: [ids[X]], basis: 'target', target: ids[Y], az: r3(ots(r, X, 16)), elev: 1,
          aim: 'eyes', size: 2.2, screen: [0.5, 0.46], fov: 30, feel: 'locked', note: note(`camera: ${ids[X]}'s eyes, the stillness`) });
        if (dur > 1.1) push({ ...W, tb: r3(r.t + dur / 2), cut: true, subjects: [ids[Y]], basis: 'target', target: ids[X], az: r3(ots(r, Y, 16)), elev: 1,
          aim: 'eyes', size: 2.2, screen: [0.5, 0.46], fov: 30, feel: 'locked', note: note(`camera: ${ids[Y]}'s eyes`) });
      } else {
        push({ ...W, tb: r3(r.t + 0.05), cut: beats.length > 0, subjects: both, az0: r3(L - 8), az1: r3(L + 8), elev: later ? -4 : 5,
          size: later ? 0.62 : 0.56, screen: [0.5, 0.56], note: note(later ? 'camera: face-off again, lower and tighter' : 'camera: the face-off, both fighters, along the line') });
      }
    } else if (r.do === 'exchange' || r.do === 'finish') {
      const X = r.by === ids.a ? 'a' : 'b', Y = X === 'a' ? 'b' : 'a';
      if (r.do === 'finish') {
        push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: [ids[X]], basis: 'target', target: ids[Y], az: r3(ots(r, X, 14)), elev: 1,
          aim: 'eyes', size: 2.2, screen: [0.5, 0.46], fov: 30, feel: 'locked', note: note('camera: the attacker\'s eyes before the last cut') });
        push({ ...W, tb: r3(r.contact - 0.35), cut: true, subjects: [ids[X], ids[Y]], az0: r3(L + 18), az1: r3(L + 8), elev: -9,
          size0: 0.46, size1: 0.56, screen: [0.5, 0.58], fit: 1.6, note: note('camera: the last cut, low and wide, slow motion on the contact') });
        ramps.push({ tb: r3(r.contact - 0.06), rate: 0.25, in: 0.04, hold: 0.7, out: 0.25, note: note('the last cut') });
        push({ ...W, tb: r3(r.contact + 0.9), cut: true, subjects: [ids[X], ids[Y]], az0: r3(L - 24), az1: r3(L - 32), elev: 7,
          size0: 0.36, size1: 0.44, screen: [0.5, 0.56], feel: 'crane', note: note('camera: the aftermath, wide') });
      } else {
        const c = r.contact ?? r.bait, k = r.flurry ?? 0;
        if (!r.quick) push({ ...W, tb: r3(r.t + 0.1), cut: true, subjects: [ids[X]], basis: 'target', target: ids[Y], az: r3(ots(r, X, 24)), elev: 3,
          size: 1.0, screen: [0.5, 0.55], fov: 32, note: note(`camera: ${ids[X]} winds up (${r.attack}) over ${ids[Y]}'s shoulder`) });
        // a flurry alternates its angles blow by blow (low, high, close): the cuts keep the rhythm of the blows
        push({ ...W, tb: r3(c - (r.quick ? 0.12 : 0.22)), cut: true, subjects: [ids[X], ids[Y]], az0: r3(L + (X === 'a' ? 10 : -10) + (r.quick ? 14 * (k % 2 ? 1 : -1) : 0)), az1: r3(L), elev: r.quick ? (k % 2 ? 7 : -6) : 2,
          size: r.quick ? 0.5 + 0.08 * (k % 3) : 0.56, screen: [0.5, 0.56], feel: 'handheld', note: note(`camera: the ${r.result}, side-on`) });
        if (r.result === 'late') ramps.push({ tb: r3(c - 0.1), rate: 0.4, in: 0.05, hold: 0.25, out: 0.15, note: note('the late block: the hit goes through') });
      }
    } else if (r.do === 'dash-through') {
      const X = r.by === ids.a ? 'a' : 'b', Y = X === 'a' ? 'b' : 'a';
      // the stillness before the dash: the two faces, then the two of them with the gap between, pushing in (it was ~3 s of
      // one small wide shot on the first render). Each close-up is over the other fighter's shoulder, on our side of the line.
      push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: both, az0: r3(L - 6), az1: r3(L + 6), elev: 2, size0: 0.5, size1: 0.6,
        screen: [0.5, 0.56], feel: 'locked', note: note('camera: the two of them and the gap, a slow push') });
      push({ ...W, tb: r3(r.pass - 0.34), cut: true, subjects: both, az0: r3(L + 20), az1: r3(L + 10), elev: -10, size0: 0.5, size1: 0.56, screen: [0.5, 0.58],
        fit: 0.3, feel: 'torpedo', force: true, note: note('camera: the charge, low') });
      ramps.push({ tb: r3(r.pass - 0.1), rate: 0.3, in: 0.04, hold: 0.45, out: 0.25, note: note('the pass') });
      (film.cameraMoves ??= []).push({ move: 'whip', tb: r3(r.pass - 0.34), dur: 0.14, deg: 35, dir: X === 'a' ? 1 : -1, note: note('whip into the charge') });   // tb: body time, like every fight beat
      push({ ...W, tb: r3(r.pass + 0.62), cut: true, subjects: both, az0: r3(L - 20), az1: r3(L - 24), elev: 8, size0: 0.34, size1: 0.36, screen: [0.5, 0.56],
        feel: 'locked', note: note('camera: after the pass, wide and still: nothing has happened yet') });
      push({ ...W, tb: r3(r.delayed - 0.5), cut: true, subjects: [ids[Y]], basis: 'target', target: ids[X], az: r3(ots(r, Y, 20)), elev: 0,
        aim: 'eyes', size: 2.2, screen: [0.5, 0.46], fov: 28, feel: 'locked', force: true, note: note(`camera: ${ids[Y]}'s face as the cut is realised`) });
      ramps.push({ tb: r3(r.delayed - 0.05), rate: 0.25, in: 0.04, hold: 0.8, out: 0.3, note: note('the delayed cut lands') });
      (film.cameraMoves ??= []).push({ move: 'dutch', tb: r3(r.delayed - 0.02), deg: 6, in: 0.08, hold: 0.4, out: 0.3, note: note('dutch on the delayed hit') });
      push({ ...W, tb: r3(r.delayed + 0.9), cut: true, subjects: both, az0: r3(L + 10), az1: r3(L), elev: 4, size0: 0.4, size1: 0.44, screen: [0.5, 0.56],
        feel: 'crane', note: note('camera: he falls, wide') });
    } else if (r.do === 'get-up') {
      // the fallen fighter rises, full figure, 55 deg off the line on our side (the other one out of the lens): the side-on
      // two-shot it replaces held the 4.4 m gap after the knock-down, both figures ~15% of a 9:16 frame and a sand bank
      // filling its lower half (anime duel re-render, 30 Nov)
      const Y = r.who === ids.a ? 'a' : 'b', X = Y === 'a' ? 'b' : 'a';
      push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: [ids[Y]], basis: 'target', target: ids[X], az: r3(ots(r, Y, 55)), elev: 3,
        size0: 0.58, size1: 0.66, screen: [0.5, 0.56], note: note(`camera: ${ids[Y]} gets up`) });
    } else if (r.do === 'bind') {
      push({ ...W, tb: r3(r.t + 0.15), cut: true, subjects: both, az: r3(L + 28), elev: -8, size0: 0.5, size1: 0.72, screen: [0.5, 0.6], fit: 1.5,
        note: note('camera: the bind, low, pushing in') });
    } else if (r.do === 'pause' && (r.end - r.t) >= 0.6) {
      const prev = plan[r.i - 1], X = prev?.by === ids.b ? 'b' : 'a', Y = X === 'a' ? 'b' : 'a';
      push({ ...W, tb: r3(r.t + 0.05), cut: true, subjects: [ids[Y]], basis: 'target', target: ids[X], az: r3(ots(r, Y, 16)), elev: 1,
        aim: 'eyes', size: 2.0, screen: [0.5, 0.46], fov: 30, feel: 'locked', note: note(`camera: ${ids[Y]}'s eyes`) });
    }
  }
  // replace what an earlier compile of this fight wrote; keep the film's own beats outside the fight
  const mine = (n) => typeof n === 'string' && n.startsWith(TAG + (F.id ?? 'fight') + ' ');
  const keep = (film.camera ?? []).filter((b) => !mine(b.note) && ((b.tb ?? b.act ?? b.t) < F.t - 1e-6 || (b.tb ?? b.act ?? b.t) > F._end + 1e-6));
  if (!keep.length && beats.length) beats[0] = { ...beats[0], tb: 0 };   // nothing before the fight: its first shot opens the film
  film.camera = [...keep, ...beats].sort((u, v) => (u.tb ?? u.act ?? u.t) - (v.tb ?? v.act ?? v.t));
  if (!film.camera.length || (film.camera[0].tb ?? film.camera[0].act ?? film.camera[0].t) > 0) film.camera[0] = { ...film.camera[0], cut: false };
  if (film.cameraMoves) film.cameraMoves = film.cameraMoves.sort((u, v) => (u.tb ?? u.t) - (v.tb ?? v.t));
  film.ramps = [...(film.ramps ?? []).filter((x) => !mine(x.note)), ...ramps].sort((u, v) => (u.tb ?? u.t) - (v.tb ?? v.t));
  if (!film.ramps.length) delete film.ramps;
  (film.cameraOpts ??= {}).solver = 2;
}
