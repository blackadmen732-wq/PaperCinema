#!/usr/bin/env python3
"""CLOTH QA: do the sleeves and hakama stay out of the body and off the face? Exit 1 on failure.

  python3 tools/cloth_qa.py film/fight-bench.json                      # bake + measure + verdict (about 5 min)
  python3 tools/cloth_qa.py film/fight-bench.json --cast-recipe hero=kojiro-ai2-layered,target=musashi-ai-layered
  python3 tools/cloth_qa.py --from output/cloth/fight-bench-before3.json   # judge a measure that is already made

The measure (blender/cloth_measure.py) replays the film's bake and, on every frame and 4 sub-frames of the fastest
hand moves, tests every vertex of each sleeve (R, L) and each hakama half (R, L) against the capsules of the body
under the clothes (head, chest, upper arm, forearm, thigh, shin, foot) and counts how much of the face a sleeve hides
from the film's camera BEYOND what the bare arm hides. Depth counts only what the paper goes deeper than its own rest
overlap (the sewn seam), and a sleeve is not charged for an arm that is itself inside the body (the arm keep-out's job).

FAIL when, for any panel: the deepest penetration > --fail-cm (default 3.0), or more than --frames-pct (default 5)
percent of the frames are deeper than --warn-cm (1.0); or the sleeve adds more than --face-fail (0.35) of the face's
visible area on any frame. Between the warn and fail limits it prints WARN and exits 0.
"""
import argparse
import json
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BLENDER = os.environ.get('BLENDER', '/opt/blender-dl/blender-4.5.16-linux-x64/blender')
PARTS = ('head', 'chest', 'upperarm', 'forearm', 'thigh', 'shin', 'foot', 'own-arm')


def measure(film, cast, tag):
    name = os.path.splitext(os.path.basename(film))[0]
    if not os.path.exists(os.path.join(REPO, 'output', name + '.timeline.json')):
        subprocess.check_call(['node', 'tools/timeline.mjs', film], cwd=REPO)
    cmd = [BLENDER, '-b', '--python-exit-code', '1', '-P', 'blender/film_modular.py', '--', '--film', name,
           '--out', 'output/fb/', '--cloth-measure', tag]
    if cast:
        cmd += ['--cast-recipe', cast, '--variant', tag]
    subprocess.check_call(cmd, cwd=REPO, stdout=subprocess.DEVNULL)
    return os.path.join(REPO, 'output', 'cloth', '%s-%s.json' % (name, tag))


def judge(path, warn_cm, fail_cm, frames_pct, face_fail):
    d = json.load(open(path))['samples']
    fails, warns = [], []
    print('%-8s %-9s ' % ('actor', 'panel') + ' '.join('%8s' % p for p in PARTS) + '  frames>%gcm' % warn_cm)
    for a in sorted({s['actor'] for s in d}):
        rows = [s for s in d if s['actor'] == a]
        frames = {s['frame'] for s in rows}
        for p in ('sleeve.R', 'sleeve.L', 'hakama.R', 'hakama.L'):
            r = [s[p] for s in rows if p in s]
            if not r:
                continue
            worst = {k: 100 * max(x.get(k, -1) for x in r) for k in PARTS if any(k in x for x in r)}
            top = max(worst.values())
            bad = len({s['frame'] for s in rows if p in s and max(v for k, v in s[p].items() if k != 'arm') * 100 > warn_cm})
            pct = 100.0 * bad / max(1, len(frames))
            print('%-8s %-9s ' % (a, p) + ' '.join('%8s' % (('%.1f' % worst[k]) if worst.get(k, 0) > 0 else '-') for k in PARTS)
                  + '  %d (%.1f%%)' % (bad, pct))
            if top > fail_cm or pct > frames_pct:
                fails.append('%s %s: deepest %.1f cm, %d frames (%.1f%%) over %g cm' % (a, p, top, bad, pct, warn_cm))
            elif top > warn_cm:
                warns.append('%s %s: deepest %.1f cm' % (a, p, top))
        fe = [s['face'].get('excess', 0.0) for s in rows if 'face' in s]
        if fe:
            n10 = len({s['frame'] for s in rows if s['face'].get('excess', 0.0) > 0.10})
            print('%-8s face: the sleeve adds up to %.0f%% of the face hidden from the film camera (%d frames over 10%%); '
                  'with the bare arm %.0f%%' % (a, 100 * max(fe), n10, 100 * max(s['face']['any'] for s in rows)))
            if max(fe) > face_fail:
                fails.append('%s face: a sleeve adds %.0f%% hidden (limit %.0f%%)' % (a, 100 * max(fe), 100 * face_fail))
    for w in warns:
        print('WARN', w)
    for f in fails:
        print('FAIL', f)
    print('cloth QA:', 'FAIL (%d)' % len(fails) if fails else 'PASS' + (' with %d warning(s)' % len(warns) if warns else ''))
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('film', nargs='?')
    ap.add_argument('--from', dest='src', help='judge an existing output/cloth/*.json')
    ap.add_argument('--cast-recipe', help='hero=recipe,target=recipe (a comparison run)')
    ap.add_argument('--tag', default='qa')
    ap.add_argument('--warn-cm', type=float, default=1.0)
    ap.add_argument('--fail-cm', type=float, default=3.0)
    ap.add_argument('--frames-pct', type=float, default=5.0)
    ap.add_argument('--face-fail', type=float, default=0.35)
    a = ap.parse_args()
    if not a.src and not a.film:
        ap.error('give a film or --from')
    path = a.src or measure(a.film, a.cast_recipe, a.tag)
    sys.exit(judge(path, a.warn_cm, a.fail_cm, a.frames_pct, a.face_fail))


if __name__ == '__main__':
    main()
