// A 3-second test of the face-mask cue: a head turn with two mask swaps hidden by the turn, evaluated by the real
// engine (resolveKeys + makeMotion) and written as one pose per frame for blender/character/face_bake_test.py.
//   node tools/face_test_frames.mjs [out.json]
import fs from 'fs';
import { makeMotion, resolveKeys } from '../engine/figure.js';
const poses = JSON.parse(fs.readFileSync('library/poses.json', 'utf8'));
const keys = [
  { t: 0.0, pose: 'chudan', face: 'calm' },
  { t: 0.6, pose: 'chudan', hy: 0.9, ny: 0.55, ty: 0.45 },          // the turn away from the camera
  { t: 1.0, hy: 0.9, ny: 0.55, ty: 0.45, face: 'fierce' },          // swap 1, head turned away
  { t: 1.5, hy: 0.9, ny: 0.55, ty: 0.45, face: 'pain' },            // swap 2, still turned away
  { t: 2.1, pose: 'chudan' },                                       // the turn back: pain is on the face that returns
  { t: 3.0, pose: 'chudan' },
];
const m = makeMotion(resolveKeys(keys, poses), { overlap: true });
const FPS = 24, frames = [];
for (let f = 0; f <= 72; f++) frames.push({ f, t: +(f / FPS).toFixed(4), pose: m(f / FPS) });
const out = process.argv[2] ?? 'output/boards/face-test-frames.json';
fs.mkdirSync(out.replace(/[^/]*$/, ''), { recursive: true });
fs.writeFileSync(out, JSON.stringify({ fps: FPS, keys, frames }));
let last = null;
for (const fr of frames) if (fr.pose.face !== last) { console.log(`frame ${fr.f}: face ${last} -> ${fr.pose.face}  (hy ${fr.pose.hy.toFixed(2)}, ny ${fr.pose.ny.toFixed(2)}, ty ${fr.pose.ty.toFixed(2)})`); last = fr.pose.face; }
