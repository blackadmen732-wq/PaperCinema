#!/usr/bin/env node
// PROMISES: every fix that was stated out loud, with a command that proves it (AGENTS.md rule 0a).
//
//   node tools/promises.mjs                  # run every check, exit 1 if a KEPT promise has broken
//   node tools/promises.mjs --open           # just list what is still owed
//   node tools/promises.mjs --check-limits   # the built-in check: no joint past its limit, any film
//   node tools/promises.mjs --check-pinned   # no channel PARKED on a joint limit (a broken retarget)
//
// Why this exists. On 25 Nov the films were rendered with the box character after that exact
// problem had been written down as item one of docs/FIX-EVERYTHING.md the same morning. Writing a
// problem down is not a safeguard; a list nobody runs is a diary. This one runs.
//
// The rule it enforces: a promise marked `kept` whose check fails is a REGRESSION and fails the
// run. A promise marked OPEN is a debt, reported but not an error, so the list can be honest about
// what is still owed without blocking work.
import fs from 'node:fs';
import { execSync } from 'node:child_process';
import { LIMITS } from '../engine/limits.js';

const args = process.argv.slice(2);
const ROOT = new URL('..', import.meta.url).pathname;

// ---------------------------------------------------------------- built-in checks
function checkLimits() {
  // A fresh clone has no output/ at all (it is not committed): that is "nothing built yet", not a crash.
  const files = fs.existsSync(`${ROOT}output`)
    ? fs.readdirSync(`${ROOT}output`).filter((f) => f.endsWith('.timeline.json')) : [];
  if (!files.length) { console.log('  no timelines built yet (run tools/timeline.mjs) — cannot check'); return true; }
  let bad = 0, worst = null;
  for (const f of files) {
    const tl = JSON.parse(fs.readFileSync(`${ROOT}output/${f}`, 'utf8'));
    for (const fr of tl.frames ?? []) {
      for (const [aid, a] of Object.entries(fr.actors ?? {})) {
        for (const [ch, v] of Object.entries(a.pose ?? {})) {
          const l = LIMITS[ch];
          if (!l || typeof v !== 'number') continue;
          const over = v < l[0] ? l[0] - v : v > l[1] ? v - l[1] : 0;
          if (over > 1e-6) { bad++; if (!worst || over > worst.over) worst = { f, frame: fr.f, aid, ch, v, l, over }; }
        }
      }
    }
  }
  if (bad) console.log(`  ${bad} joint value(s) past a limit — worst ${worst.ch}=${worst.v.toFixed(2)} (limit ${worst.l}) at ${worst.f} frame ${worst.frame}, ${worst.aid}`);
  else console.log(`  checked ${files.length} timeline(s): no joint past its limit`);
  return bad === 0;
}

function checkPinned() {
  // PINNED is not PAST. checkLimits() asks "is any value beyond its limit" and a clamp makes that
  // impossible by construction: when a retarget is wrong, the clamp catches it and parks the channel
  // exactly ON the limit, every frame, and the limit check passes for ever. That is how every CMU
  // clip shipped with hx = -0.6 and nx = -0.5 on every key (the head thrown back 63 degrees, the kasa
  // standing up behind it like a shield) while `no-joint-past-limit` stayed green.
  // A real performance touches a limit; it does not live on one. More than 30% of frames within a
  // milliradian of a limit is a solver error, not acting. Both the source clips and the timelines the
  // films are rendered from are read, so a bad clip is caught before it reaches a film.
  const MAX = 0.30, EPS = 1e-3;
  const rows = [];
  const tally = (where, series) => {
    for (const [ch, vals] of Object.entries(series)) {
      const l = LIMITS[ch];
      if (!l || vals.length < 8) continue;
      if (l[0] === 0 || l[1] === 0) {
        // a limit AT the rest value (stance 0, elbow straight, feet on the ground y 0) is where a
        // channel legitimately sits; only the far end of such a range can be a parked clamp
        const far = l[0] === 0 ? l[1] : l[0];
        const n = vals.filter((v) => Math.abs(v - far) < EPS).length;
        if (n / vals.length > MAX) rows.push({ where, ch, at: far, share: n / vals.length });
        continue;
      }
      for (const lim of l) {
        const n = vals.filter((v) => Math.abs(v - lim) < EPS).length;
        if (n / vals.length > MAX) rows.push({ where, ch, at: lim, share: n / vals.length });
      }
    }
  };
  let nClips = 0, nTl = 0;
  const mdir = `${ROOT}library/mocap`;
  for (const f of fs.existsSync(mdir) ? fs.readdirSync(mdir).filter((x) => x.endsWith('.json')) : []) {
    const keys = JSON.parse(fs.readFileSync(`${mdir}/${f}`, 'utf8')).keys ?? [];
    const series = {};
    for (const k of keys) for (const [ch, v] of Object.entries(k)) if (typeof v === 'number') (series[ch] ??= []).push(v);
    tally(`library/mocap/${f}`, series); nClips++;
  }
  const odir = `${ROOT}output`;
  for (const f of fs.existsSync(odir) ? fs.readdirSync(odir).filter((x) => x.endsWith('.timeline.json')) : []) {
    const tl = JSON.parse(fs.readFileSync(`${odir}/${f}`, 'utf8'));
    const per = {};
    for (const fr of tl.frames ?? []) for (const [aid, a] of Object.entries(fr.actors ?? {})) {
      if (a.hidden) continue;
      for (const [ch, v] of Object.entries(a.pose ?? {})) if (typeof v === 'number') ((per[aid] ??= {})[ch] ??= []).push(v);
    }
    for (const [aid, series] of Object.entries(per)) tally(`output/${f} ${aid}`, series);
    nTl++;
  }
  for (const r of rows) console.log(`  PINNED ${r.where}: ${r.ch} sits on its limit ${r.at} for ${(r.share * 100).toFixed(0)}% of frames`);
  console.log(rows.length ? `  ${rows.length} channel(s) parked on a joint limit for more than ${MAX * 100}% of frames — a retarget error, not acting`
    : `  checked ${nClips} clip(s) and ${nTl} timeline(s): no channel parked on a joint limit`);
  return rows.length === 0;
}

// The sleeve check moved out of here on purpose. It used to read the shoulder angle and ASSUME a
// raised arm means a buried head — a guess about geometry, and a guess cannot tell you whether a fix
// worked. It is now two measurements of where the cloth actually ends up, one per character system:
//   tools/sleeve_check.mjs   the preview engine (engine/figure.js, run headless in node)
//   blender/check_sleeve.py  the character the films render (the deformed mesh, under Blender)
// A fix proved on one is not proved on the other, so library/promises.json runs both.

function checkCharacter() {
  // Which character system actually made each finished film. tools/film.mjs writes
  // output/<name>.render.json on every run, so this reads the pipeline's own output instead of
  // grepping the source for a promise. A film whose sidecar says `boxes` and is not marked as a
  // preview is the exact failure this ledger exists for.
  const dir = `${ROOT}output`;
  if (!fs.existsSync(dir)) { console.log('  nothing rendered yet — cannot check'); return true; }
  const side = new Set(fs.readdirSync(dir).filter((f) => f.endsWith('.render.json')).map((f) => f.replace(/\.render\.json$/, '')));
  let bad = 0;
  for (const base of side) {
    const r = JSON.parse(fs.readFileSync(`${dir}/${base}.render.json`, 'utf8'));
    if (r.character !== 'modular' && !r.preview) { console.log(`  ${base}: rendered with ${r.character}, not marked a preview`); bad++; }
  }
  // Only things that are FILMS count: a name in film/. output/ also holds turntables, galleries and
  // sound experiments, and calling those unrendered films would make this check noise, which is how
  // a check stops being read. Derived names (-final, -sound, -with-sound, -vertical…) answer to
  // their film's record, because they are that render with something added.
  const films = new Set(fs.readdirSync(`${ROOT}film`).filter((f) => f.endsWith('.json')).map((f) => f.replace(/\.json$/, '')));
  const stale = new Set();
  for (const m of fs.readdirSync(dir).filter((f) => f.endsWith('.mp4'))) {
    const name = m.replace(/\.mp4$/, '');
    const base = [...films].filter((f) => name === f || name.startsWith(f + '-')).sort((a, b) => b.length - a.length)[0];
    if (!base) continue;                       // not a film: a turntable, a gallery, a sound test
    if (!side.has(base)) stale.add(base);
  }
  if (stale.size) {
    console.log(`  ${stale.size} film(s) on disk with no render record — made before this check, with the box character:`);
    console.log(`    ${[...stale].sort().join(', ')}`);
    console.log('    re-render each with: bash tools/film.sh film/<name>.json');
    bad += stale.size;
  }
  if (!bad) console.log(`  ${side.size} render record(s): every finished film used the modular paper character`);
  return bad === 0;
}

if (args.includes('--check-limits')) process.exit(checkLimits() ? 0 : 1);
if (args.includes('--check-pinned')) process.exit(checkPinned() ? 0 : 1);
if (args.includes('--check-character')) process.exit(checkCharacter() ? 0 : 1);

// ---------------------------------------------------------------- the ledger
const L = JSON.parse(fs.readFileSync(`${ROOT}library/promises.json`, 'utf8'));
const open = L.promises.filter((p) => String(p.status).toLowerCase() === 'open');

if (args.includes('--open')) {
  console.log(`${open.length} promise(s) still owed:\n`);
  for (const p of open) console.log(`  ${p.id}\n    ${p.promise}\n    why: ${p.why}\n`);
  process.exit(0);
}

console.log(`PROMISES · ${L.promises.length} stated, ${open.length} still owed\n`);
let broken = 0;
for (const p of L.promises) {
  let ok = false, note = '';
  try { execSync(p.check, { cwd: ROOT, stdio: 'pipe' }); ok = true; }
  catch (e) { note = (e.stdout?.toString() || e.message).trim().split('\n').pop() ?? ''; }
  if (p.status === 'kept') {
    console.log(`  ${ok ? '✓' : '✗ REGRESSION'}  ${p.id}`);
    if (!ok) { broken++; console.log(`      ${p.promise}\n      ${note}`); }
  } else {
    console.log(`  ${ok ? '✓ now true (mark it kept)' : '…  owed'}  ${p.id}`);
    console.log(`      ${p.promise}`);
  }
}
console.log(`\n${broken ? `${broken} kept promise(s) have BROKEN — that is a regression` : 'no kept promise has broken'}`);
process.exit(broken ? 1 : 0);
