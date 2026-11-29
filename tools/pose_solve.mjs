// POSE SOLVE: a sword pose from what it must DO, on the engine's own figure (engine/figure.js): where the guard (tsuba)
// is, where the blade points, which way the edge faces, and whether the left hand can close on the handle.
//
//   node tools/pose_solve.mjs --show chudan,uke-high        guard, blade, edge and left-hand reach of named poses
//   node tools/pose_solve.mjs [--only uke-roof] [--write]   solve library/pose-specs.json (--write: into library/poses.json)
//
// Why: a block only works if its blade CROSSES the incoming cut. Measured 29 Nov (tools/fight_reach.mjs): the old
// uke-high held the blade pointing BACKWARD over the head, parallel to a vertical cut, so the two blades could never
// cross. Hand-tuning seven arm angles to fix that is guesswork; this states the goal and searches the joint angles
// (inside engine/limits.js) for it.
//
// Fighter frame: the figure at the origin facing +z; x = his LEFT, y up, z forward; metres. The blade runs along the
// sword's local +x (guard 0 -> tip 0.91), the edge is the sword's local -y (the convex side of the curve), the left
// hand grips the handle 27 cm behind the guard (engine/motion.js).
// A spec (library/pose-specs.json):
//   "uke-roof": { "base": "chudan", "vary": ["rsx", "rsz", ...], "guard": [x, y, z], "dir": [x, y, z],
//                 "edge": [x, y, z], "twoHand": true, "keep": {"stance": 0.6}, "note": "..." }
// base = the pose it starts from and keeps (body, legs); vary = the channels the search may move; keep = channels set
// as given; weights (optional): {"guard": 30, "dir": 2, "edge": 1, "grip": 40, "stay": 0.02}.
import fs from 'node:fs';

const ctx = new Proxy({}, { get: (_, k) => (k === 'getImageData' ? (x, y, w, h) => ({ data: new Uint8ClampedArray(w * h * 4) })
  : k === 'createLinearGradient' || k === 'createRadialGradient' ? () => ({ addColorStop() {} }) : k === 'measureText' ? () => ({ width: 1 }) : () => {}), set: () => true });
globalThis.document = { createElement: () => ({ width: 1, height: 1, getContext: () => ctx, style: {} }) };
const THREE = await import('three');
const { makeFigure, applyPose, holdInHand, solveArm, BASE_POSE } = await import('../engine/figure.js');
const { LIMITS, clampCh } = await import('../engine/limits.js');

const argv = process.argv.slice(2);
const opt = (n) => (argv.includes('--' + n) ? argv[argv.indexOf('--' + n) + 1] : null);
const POSES_F = 'library/poses.json', SPECS_F = 'library/pose-specs.json';
const POSES = JSON.parse(fs.readFileSync(POSES_F, 'utf8'));
const BLADE = 0.91, YOFF = -0.012, GRIP = -0.27;

const fig = makeFigure({});
const sword = new THREE.Group();
holdInHand(fig.rH, sword, -0.06);
const W = (o, x = 0, y = 0, z = 0) => o.localToWorld(new THREE.Vector3(x, y, z));
const V = (a) => new THREE.Vector3(...a);

/** pose the figure; returns the guard, blade direction, edge direction, the handle end and the left hand's miss */
function measure(p, twoHand = true) {
  applyPose(fig, { ...BASE_POSE, ...p, x: 0, z: 0, ry: 0 });
  sword.quaternion.identity();
  fig.root.updateMatrixWorld(true);
  const guard = W(sword, 0, YOFF, 0), tip = W(sword, BLADE, YOFF, 0);
  const dir = tip.clone().sub(guard).normalize();
  const edge = W(sword, 0, -1, 0).sub(W(sword)).normalize();
  const handle = W(sword, GRIP, -0.018, 0);
  let miss = 0;
  if (twoHand) {                                 // the engine's own two-hand grip: can the left hand get there?
    solveArm(fig, 'l', handle.clone(), null, 1);
    fig.root.updateMatrixWorld(true);
    miss = W(fig.lH).distanceTo(handle);
  }
  return { guard, tip, dir, edge, handle, miss, head: W(fig.head), chest: W(fig.upper) };
}

const fmt = (v) => `(${v.x.toFixed(2)}, ${v.y.toFixed(2)}, ${v.z.toFixed(2)})`;
function show(name, p) {
  const m = measure(p);
  console.log(`${name.padEnd(22)} guard ${fmt(m.guard)}  blade ${fmt(m.dir)}  edge ${fmt(m.edge)}  tip ${fmt(m.tip)}  head ${fmt(m.head)}  left hand misses the grip by ${(m.miss * 100).toFixed(1)} cm`);
}

if (opt('show')) {
  for (const n of opt('show').split(',')) {
    if (!POSES[n]) { console.error(`no pose "${n}"`); continue; }
    show(n, POSES[n]);
  }
  process.exit(0);
}

const SPECS = JSON.parse(fs.readFileSync(SPECS_F, 'utf8'));
const only = opt('only')?.split(',');
// a seeded random (the same answer every run)
let seed = 12345;
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

function solve(name, s) {
  const base = { ...(POSES[s.base] ?? {}), ...(s.keep ?? {}) };
  const w = { guard: 30, dir: 2, edge: 1, grip: 40, stay: 0.02, ...(s.weights ?? {}) };
  const G = V(s.guard), D = V(s.dir).normalize(), E = s.edge ? V(s.edge).normalize() : null;
  const twoHand = s.twoHand !== false;
  const energy = (p) => {
    const m = measure(p, twoHand);
    let e = w.guard * m.guard.distanceToSquared(G) + w.dir * (1 - m.dir.dot(D));
    if (E) e += w.edge * (1 - m.edge.dot(E));
    if (twoHand) e += w.grip * Math.max(0, m.miss - 0.005) ** 2;
    for (const c of s.vary) e += w.stay * ((p[c] ?? 0) - (base[c] ?? 0)) ** 2;
    return e;
  };
  let best = null;
  for (let r = 0; r < (s.restarts ?? 16); r++) {
    const p = { ...base };
    if (r > 0) for (const c of s.vary) p[c] = clampCh(c, (base[c] ?? 0) + (rnd() - 0.5) * 1.4);
    let e = energy(p), step = 0.3;
    while (step > 0.002) {
      let moved = false;
      for (const c of s.vary) {
        for (const sg of [1, -1]) {
          const old = p[c] ?? 0, v = clampCh(c, old + sg * step);
          if (v === old) continue;
          p[c] = v;
          const e2 = energy(p);
          if (e2 < e - 1e-9) { e = e2; moved = true; break; }
          p[c] = old;
        }
      }
      if (!moved) step *= 0.5;
    }
    if (!best || e < best.e) best = { e, p: { ...p } };
  }
  const out = {};
  for (const [k, v] of Object.entries(best.p)) if (typeof v === 'number') out[k] = +v.toFixed(3);
  const m = measure(out, twoHand);
  const res = {
    guard: +(m.guard.distanceTo(G) * 100).toFixed(1), dir: +THREE.MathUtils.radToDeg(Math.acos(Math.min(1, m.dir.dot(D)))).toFixed(1),
    edge: E ? +THREE.MathUtils.radToDeg(Math.acos(Math.min(1, m.edge.dot(E)))).toFixed(1) : null, grip: +(m.miss * 100).toFixed(1),
  };
  const lim = s.vary.filter((c) => LIMITS[c] && (Math.abs(out[c] - LIMITS[c][0]) < 1e-3 || Math.abs(out[c] - LIMITS[c][1]) < 1e-3));
  console.log(`${name.padEnd(16)} guard off ${res.guard} cm · blade off ${res.dir} deg · edge off ${res.edge ?? '-'} deg · left hand ${res.grip} cm` +
    (lim.length ? ` · AT LIMIT: ${lim.join(', ')}` : ''));
  return { pose: out, res };
}

const solved = {};
for (const [name, s] of Object.entries(SPECS)) {
  if (name.startsWith('_') || (only && !only.includes(name))) continue;
  solved[name] = solve(name, s);
}
if (argv.includes('--write')) {
  // written by Python so the file keeps the format its other writer (film/src/everyday-moves.py) uses (0.0, not 0)
  const { execFileSync } = await import('node:child_process');
  const merge = 'import json,sys\np=sys.argv[1]\nd=json.load(open(p))\nfor k,v in json.load(sys.stdin).items():\n' +
    '    d[k]={c:float(x) for c,x in v.items()}\nopen(p,"w").write(json.dumps(d,indent=1,ensure_ascii=False))\n';
  execFileSync('python3', ['-c', merge, POSES_F], { input: JSON.stringify(Object.fromEntries(Object.entries(solved).map(([n, s]) => [n, s.pose]))) });
  console.log(`[pose_solve] ${Object.keys(solved).length} pose(s) -> ${POSES_F}`);
}
