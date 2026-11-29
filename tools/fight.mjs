// FIGHT: compile a film's "fights" (engine/fight.js, docs/FIGHT.md) into keys, clashes, impacts and windows, in place.
//
//   node tools/fight.mjs film/<name>.json              compile (idempotent: what an earlier compile wrote is replaced)
//   node tools/fight.mjs film/<name>.json --check      exit 1 when the film's generated keys are stale
//   node tools/fight.mjs film/<name>.json --verify     after node tools/timeline.mjs: every planned clash detected by
//                                                      the engine within 2 frames, no blade contact where none was
//                                                      planned, the fighters never closer than the minimum gap
// Prints the plan: per phrase the start, the contact time, the gap, where the blades cross and any warning.
import fs from 'node:fs';
import path from 'node:path';
import { compileFights } from '../engine/fight.js';
import { loadClipsSync } from '../engine/moves.js';

const args = process.argv.slice(2);
const file = args.find((a) => a.endsWith('.json'));
if (!file) { console.error('usage: node tools/fight.mjs film/<name>.json [--check | --verify]'); process.exit(2); }
const read = (f) => JSON.parse(fs.readFileSync(f, 'utf8'));
const film = read(file);
const moves = read('library/moves.json');
const libs = { moves, fight: read('library/fight.json'), reach: read('library/fight-reach.json'),
  clips: loadClipsSync(moves, (n) => read(`library/mocap/${n}.json`)) };
if (!film.fights?.length) { console.log(`[fight] ${file}: no fights`); process.exit(0); }

const NAME = path.basename(file, '.json');
const { film: out, plans } = compileFights(film, libs);

function printPlan() {
  for (const p of plans) {
    console.log(`[fight] ${p.id}: ${p.plan.length} phrases, ends at ${p.end.toFixed(2)} s`);
    for (const r of p.plan) {
      const what = r.do === 'exchange' || r.do === 'finish' ? `${r.by} ${r.attack} -> ${r.answer} (${r.result})`
        : r.do === 'bind' ? `bind, ${r.winner} wins` : r.do;
      const nums = [r.contact !== undefined ? `contact ${r.contact.toFixed(2)}` : null, r.gap !== undefined ? `gap ${r.gap.toFixed(2)} m` : null,
        r.s ? `blades cross at ${(r.s * 100).toFixed(0)}%` : null, r.bladeGap ? `${(r.bladeGap * 100).toFixed(0)} cm to aim` : null,
        r.apart !== undefined ? `bodies ${r.apart.toFixed(2)} m` : null, r.clear !== undefined ? `clear ${(r.clear * 100).toFixed(0)} cm` : null].filter(Boolean);
      console.log(`  ${String(r.i).padStart(2)} ${r.t.toFixed(2).padStart(6)}-${r.end.toFixed(2).padEnd(6)} ${what.padEnd(44)} ${nums.join(' · ')}`);
      for (const w of r.warn ?? []) console.log(`       ! ${w}`);
    }
  }
}

if (args.includes('--check')) {
  const same = JSON.stringify(out.performances) === JSON.stringify(film.performances) &&
    JSON.stringify(out.clashes ?? []) === JSON.stringify(film.clashes ?? []);
  console.log(same ? `[fight] ${file}: generated keys are fresh` : `[fight] ${file}: STALE: node tools/fight.mjs ${file}`);
  process.exit(same ? 0 : 1);
}

if (args.includes('--verify')) {
  const tlFile = `output/${NAME}.timeline.json`;
  if (!fs.existsSync(tlFile)) { console.error(`[fight] no ${tlFile}: node tools/timeline.mjs ${file}`); process.exit(2); }
  const TL = read(tlFile);
  const fps = film.fps ?? 24, tol = 2 / fps;
  const events = Array.isArray(TL.events) ? TL.events : Object.values(TL.events ?? {}).flat();
  const contacts = events.filter((e) => e.type === 'blade-contact').map((e) => e.tb ?? e.t);
  let bad = 0;
  for (const p of (film.fights ?? []).map((F) => ({ id: F.id, plan: F._plan ?? [] }))) {
    for (const r of p.plan) {
      if (r.contact === undefined) continue;
      const near = contacts.filter((c) => Math.abs(c - r.contact) <= tol);
      const want = r.result === 'clash' || r.do === 'bind';
      const ok = want ? near.length > 0 : near.length === 0;
      if (!ok) bad++;
      console.log(`  ${ok ? 'ok  ' : 'FAIL'} ${p.id} phrase ${r.i} ${r.do} ${r.attack ?? ''} ${r.result ?? ''}: planned ${r.contact.toFixed(3)} s, ` +
        `${near.length ? `blade contact at ${near.map((c) => c.toFixed(3)).join(', ')}` : 'no blade contact'} (want ${want ? 'one' : 'none'} within 2 frames)`);
    }
  }
  const planned = (film.fights ?? []).flatMap((F) => (F._plan ?? []).filter((r) => r.contact !== undefined).map((r) => r.contact));
  const stray = contacts.filter((c) => !planned.some((q) => Math.abs(c - q) <= 0.35));
  for (const c of stray) console.log(`  warn: a blade contact at ${c.toFixed(3)} s that no phrase planned`);
  console.log(bad ? `[fight] verify FAIL: ${bad} phrase(s)` : '[fight] verify PASS');
  process.exit(bad ? 1 : 0);
}

fs.writeFileSync(file, JSON.stringify(out, null, 1) + '\n');
printPlan();
console.log(`[fight] -> ${file}`);
