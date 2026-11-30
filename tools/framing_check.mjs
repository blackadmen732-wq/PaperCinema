#!/usr/bin/env node
// FRAMING CHECK: is the figure big enough in an action shot? Measured from the canonical timeline.
//   node tools/framing_check.mjs film/<name>.json [--min 0.40] [--json]
//   node tools/framing_check.mjs --all              # report every film that has a timeline (never fails)
//
// docs/STUDIO-STANDARD.md §2: in vertical 9:16 the action fills 45-75% of the frame height. The films
// were rendering their cast at 20-27% (sword-mocap: hero 27%, foe 20%) - two small shapes in a tall
// empty frame - because the `frame` rig fits BOTH fighters side by side across a frame that is only
// 9 wide. Nothing measured it, so nothing said so.
//
// What is measured: for every frame, each visible actor's bones (plus the top of the hat and the
// soles) are projected through that frame's own camera; the figure's height is the vertical extent
// as a share of the frame, whether or not all of it is inside the frame. Per shot, the LEAD is the
// actor with the largest median height. A shot FAILS when its lead is under --min (0.40: the
// standard's 45% less a margin for a crouch) unless its camera beat says `"establishing": true`.
// It also fails when the lead's head leaves the frame for more than a quarter of the shot: a figure
// can be made "big" by cropping its face off, and that is not what the standard is asking for.
//
// The bone-based height runs within 1-2 points of the deformed-mesh height that
// blender/check_motion.py prints (FRAMING), so this is the gate and that is the cross-check.
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf('--' + n); return i >= 0 ? args[i + 1] : d; };
const MIN = Number(opt('min', 0.40));
const HAT = 0.24, SOLE = 0.06;                 // metres above the head joint / below the foot joint

const rotate = (q, v) => {                     // rotate v by quaternion [x, y, z, w]
  const [x, y, z, w] = q, [a, b, c] = v;
  const ix = w * a + y * c - z * b, iy = w * b + z * a - x * c, iz = w * c + x * b - y * a, iw = -x * a - y * b - z * c;
  return [ix * w + iw * -x + iy * -z - iz * -y, iy * w + iw * -y + iz * -x - ix * -z, iz * w + iw * -z + ix * -y - iy * -x];
};
function project(cam, p) {                     // -> [sx, sy] in 0..1 (y up), or null when behind the lens
  const d = [p[0] - cam.pos[0], p[1] - cam.pos[1], p[2] - cam.pos[2]];
  const q = cam.rot, c = rotate([-q[0], -q[1], -q[2], q[3]], d);      // into camera space (looks down -z)
  if (c[2] > -0.05) return null;
  const tv = Math.tan((cam.fov * Math.PI) / 360);
  return [0.5 + c[0] / (-c[2] * tv * cam.aspect) / 2, 0.5 + c[1] / (-c[2] * tv) / 2];
}

export function measure(tl, film) {
  const aspect = (tl.film?.width ?? 720) / (tl.film?.height ?? 1280);
  const order = tl.bones.order, iHead = order.indexOf('head'), feet = ['foot.R', 'foot.L'].map((n) => order.indexOf(n));
  const beats = film?.camera ?? [];
  const shots = (tl.shots ?? []).map((s, i) => ({ ...s, i, rows: {} }));
  for (const fr of tl.frames) {
    const sh = shots.find((s) => fr.f >= s.f0 && fr.f <= s.f1);
    if (!sh || !fr.camera) continue;
    const cam = { ...fr.camera, aspect };
    for (const [aid, a] of Object.entries(fr.actors ?? {})) {
      if (a.hidden || !a.bones) continue;
      const pts = a.bones.filter(Boolean).map((b) => b.slice(0, 3));
      pts.push([a.bones[iHead][0], a.bones[iHead][1] + HAT, a.bones[iHead][2]]);
      for (const k of feet) pts.push([a.bones[k][0], a.bones[k][1] - SOLE, a.bones[k][2]]);
      const ys = pts.map((p) => project(cam, p)).filter(Boolean).map((p) => p[1]);
      if (ys.length < pts.length / 2) continue;
      const head = project(cam, a.bones[iHead].slice(0, 3));
      const R = (sh.rows[aid] ??= { h: [], headIn: 0, n: 0 });
      R.h.push(Math.max(...ys) - Math.min(...ys)); R.n++;
      if (head && head[0] > 0.02 && head[0] < 0.98 && head[1] > 0.02 && head[1] < 0.98) R.headIn++;
    }
  }
  const med = (v) => { const s = [...v].sort((a, b) => a - b); return s.length ? s[(s.length - 1) >> 1] : 0; };
  return shots.map((sh) => {
    const actors = Object.fromEntries(Object.entries(sh.rows).map(([aid, R]) => [aid, { height: +med(R.h).toFixed(3), headIn: +(R.headIn / R.n).toFixed(2) }]));
    const lead = Object.entries(actors).sort((a, b) => b[1].height - a[1].height)[0];
    // the camera beat this shot came from: motion-page shots are the beats in order; main-engine shots carry their own flag
    const beat = beats[sh.i] ?? {};
    const establishing = !!(beat.establishing ?? sh.establishing ?? film?.shots?.[sh.i]?.establishing);
    const problems = [];
    if (lead && !establishing) {
      if (lead[1].height < MIN) problems.push(`${lead[0]} is ${(lead[1].height * 100).toFixed(0)}% of the frame height (action wants 45-75%, fails under ${MIN * 100}%)`);
      if (lead[1].headIn < 0.75) problems.push(`${lead[0]}'s head is in frame only ${(lead[1].headIn * 100).toFixed(0)}% of the shot`);
    }
    return { shot: sh.id, f0: sh.f0, f1: sh.f1, establishing, lead: lead?.[0] ?? null, actors, problems };
  });
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const all = args.includes('--all');
  const films = all ? fs.readdirSync('film').filter((f) => f.endsWith('.json') && !f.startsWith('_')).map((f) => `film/${f}`)
    : args.filter((a) => a.endsWith('.json'));
  if (!films.length) { console.error('usage: node tools/framing_check.mjs film/<name>.json [--min 0.40] | --all'); process.exit(2); }
  let bad = 0; const out = {};
  for (const f of films) {
    const name = path.basename(f, '.json'), tlp = `output/${name}.timeline.json`;
    if (!fs.existsSync(tlp)) { if (!all) { console.error(`no ${tlp} — run: node tools/timeline.mjs ${f}`); process.exit(1); } continue; }
    const rows = measure(JSON.parse(fs.readFileSync(tlp, 'utf8')), JSON.parse(fs.readFileSync(f, 'utf8')));
    out[name] = rows;
    if (args.includes('--json')) continue;
    console.log(`framing · ${name}`);
    for (const r of rows) {
      if (!r.lead) continue;
      const who = Object.entries(r.actors).map(([a, v]) => `${a} ${(v.height * 100).toFixed(0)}%`).join(', ');
      console.log(`  ${r.problems.length ? '✗' : '✓'} shot ${r.shot} (frames ${r.f0}-${r.f1})${r.establishing ? ' [establishing]' : ''}: ${who}`);
      for (const p of r.problems) { console.log(`      ${p}`); bad++; }
    }
  }
  if (args.includes('--json')) console.log(JSON.stringify(out, null, 1));
  else console.log(bad ? `${bad} framing problem(s)` : 'every action shot frames its lead at 40% of the frame height or more');
  process.exit(bad && !all ? 1 : 0);
}
