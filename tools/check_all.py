#!/usr/bin/env python3
"""CHECK ALL: the consistency harness. One row per lockFeet film, compared with tests/baseline.json.

    python3 tools/check_all.py                    run every check, FAIL (exit 1) when a number got worse than the baseline
    python3 tools/check_all.py --update-baseline  rewrite tests/baseline.json with today's numbers (after a deliberate change)
    python3 tools/check_all.py --film walk-bench  only these films (repeatable); the baseline of the others is kept
    python3 tools/check_all.py --legs             also run blender/bench/legs_match.py on ganryujima-ep1 and
                                                  blender/bench/rig_match.py on fight-bench (needs Blender)
    python3 tools/check_all.py --json             machine-readable result on stdout

Per film with motion.lockFeet (film/*.json):
  validate      node engine/validate.mjs film/<f>.json                     must stay valid
  hops          node tools/footslide.mjs film/<f>.json --json              both feet swinging at once: must not grow
  slide         the same: summed totalSlide of every planted foot, metres  must not grow (0.00 expected)
  walks         node tools/gait_check.mjs film/<f>.json --json             each walk's values against the human range;
                                                                           a value that was INSIDE its range must not leave it
Extra, once per run:
  fight_reach   node tools/fight_reach.mjs --check                         the fight reach table is fresh
  walk-bench    node tools/timeline.mjs + python3 tools/motion_check.py    the verdict must stay PASS
  legs_match    (--legs) Blender's legs against the engine's, ganryujima-ep1; ankles within 1 cm
  rig_match     (--legs) EVERY joint against the engine's (arms, hands' and feet's orientation), fight-bench; 1 cm, 1 deg

A change that makes a number BETTER passes (and says so: run --update-baseline to lock the gain in).
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(REPO, 'tests', 'baseline.json')
SLIDE_EPS = 0.005          # metres: noise floor for "more slide"
T_VALIDATE, T_TOOL, T_TIMELINE, T_BLENDER = 90, 180, 300, 900
BLENDER = os.environ.get('BLENDER', '/opt/blender-dl/blender-4.5.16-linux-x64/blender')


def run(cmd, timeout):
    """-> (returncode | None on timeout, stdout, stderr)"""
    try:
        p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return None, '', f'timed out after {timeout}s'


def last_line(txt, n=200):
    lines = [l for l in (txt or '').strip().splitlines() if l.strip()]
    return lines[-1][:n] if lines else ''


def lockfeet_films():
    out = []
    for f in sorted(glob.glob(os.path.join(REPO, 'film', '*.json'))):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if (d.get('motion') or {}).get('lockFeet'):
            out.append(os.path.splitext(os.path.basename(f))[0])
    return out


def jparse(txt):
    try:
        return json.loads(txt)
    except Exception:
        return None


def check_film(name):
    rel = f'film/{name}.json'
    row = {'film': name, 'errors': []}
    rc, so, se = run(['node', 'engine/validate.mjs', rel], T_VALIDATE)
    row['valid'] = rc == 0          # a film that was already invalid is recorded as such; only a NEW invalid fails
    try:
        film = json.load(open(os.path.join(REPO, rel)))
    except Exception:
        film = {}
    if not film.get('cast') or not film.get('performances'):   # shots-only gallery pages: the walk tools do not apply
        row.update(hops=None, slide=None, flagged=None, walks=None, na=True)
        return row

    rc, so, se = run(['node', 'tools/footslide.mjs', rel, '--json'], T_TOOL)
    fs = jparse(so)
    if fs is None:
        row['errors'].append('footslide: ' + (last_line(se) or 'no JSON'))
        row['hops'] = row['slide'] = row['flagged'] = None
    else:
        hops = slide = flagged = 0
        for r in fs.get('rows', []):
            hops += len((r.get('gait') or {}).get('hops') or [])
            for f in (r.get('feet') or {}).values():
                slide += f.get('totalSlide') or 0
                flagged += 1 if f.get('flagged') else 0
        row['hops'], row['slide'], row['flagged'] = hops, round(slide, 3), flagged

    rc, so, se = run(['node', 'tools/gait_check.mjs', rel, '--json'], T_TOOL)
    gc = jparse(so)
    if gc is None:
        row['errors'].append('gait_check: ' + (last_line(se) or 'no JSON'))
        row['walks'] = None
    else:
        ref = gc.get('ref', {})
        walks = []
        for w in gc.get('rows', []):
            st, vals = {}, {}
            for k, rng in ref.items():
                v = w.get(k)
                vals[k] = v
                st[k] = 'null' if v is None else ('ok' if rng[0] <= v <= rng[1] else 'out')
            walks.append({'id': w.get('id'), 'from': w.get('from'), 'to': w.get('to'), 'status': st, 'values': vals})
        row['walks'] = walks
    return row


def summarize(row):
    w = row.get('walks')
    if w is None:
        row['in_range'] = row['out_range'] = None
        return
    row['in_range'] = sum(1 for x in w for s in x['status'].values() if s == 'ok')
    row['out_range'] = sum(1 for x in w for s in x['status'].values() if s == 'out')


def compare(row, base):
    """-> (fails, notes) of one film against its baseline entry."""
    fails, notes = [], []
    if base is None:
        return fails, ['no baseline yet (run --update-baseline)']
    if base.get('valid') and not row['valid']:
        fails.append('film no longer validates')
    for key, label in (('hops', 'hops'), ('flagged', 'flagged feet')):
        if row[key] is not None and base.get(key) is not None:
            if row[key] > base[key]:
                fails.append(f'{label}: {base[key]} -> {row[key]}')
            elif row[key] < base[key]:
                notes.append(f'{label} improved {base[key]} -> {row[key]}')
    if row['slide'] is not None and base.get('slide') is not None:
        if row['slide'] > base['slide'] + SLIDE_EPS:
            fails.append(f"slide: {base['slide']:.3f} m -> {row['slide']:.3f} m")
        elif row['slide'] < base['slide'] - SLIDE_EPS:
            notes.append(f"slide improved {base['slide']:.3f} -> {row['slide']:.3f} m")
    cw, bw = row.get('walks'), base.get('walks')
    if cw is not None and bw is not None:
        if len(cw) == len(bw):
            for i, (c, b) in enumerate(zip(cw, bw)):
                for k, s in c['status'].items():
                    bs = b['status'].get(k)
                    if bs == 'ok' and s == 'out':
                        fails.append(f"walk {c['id']}#{i} {k}: {b['values'].get(k)} (in range) -> {c['values'][k]} (out)")
                    elif bs == 'out' and s == 'ok':
                        notes.append(f"walk {c['id']}#{i} {k} now in range")
        else:
            notes.append(f'walk count changed {len(bw)} -> {len(cw)}: compared in total')
            bo = sum(1 for x in bw for s in x['status'].values() if s == 'out')
            if row['out_range'] > bo:
                fails.append(f"values out of range: {bo} -> {row['out_range']}")
    return fails, notes


def fight_films():
    out = []
    for f in sorted(glob.glob(os.path.join(REPO, 'film', '*.json'))):
        try:
            if json.load(open(f)).get('fights'):
                out.append(os.path.splitext(os.path.basename(f))[0])
        except Exception:
            pass
    return out


def fight_checks(want_timeline):
    """Per film with "fights": --check (generated keys fresh), and with --timeline: --verify (the engine saw each clash)."""
    out = {}
    for name in fight_films():
        rel = f'film/{name}.json'
        rc, so, se = run(['node', 'tools/fight.mjs', rel, '--check'], T_TOOL)
        e = {'fresh': rc == 0, 'detail': last_line(so + se)}
        if want_timeline:
            rc, so, se = run(['node', 'tools/timeline.mjs', rel, '--quiet'], T_TIMELINE)
            if rc != 0:
                e['verify'] = 'ERROR'
                e['detail'] = 'timeline: ' + last_line(se + so)
            else:
                rc, so, se = run(['node', 'tools/fight.mjs', rel, '--verify'], T_TOOL)
                e['verify'] = 'PASS' if rc == 0 else 'FAIL'
                e['phrases_ok'] = so.count('  ok  ')
                e['phrases_bad'] = so.count('  FAIL ')
                e['strays'] = so.count('warn: a blade contact')
                e['detail'] = last_line(so + se)
        out[name] = e
    return out


RIG_RECIPES = 'hero=kojiro-ai2,target=ronin-ai'


def rig_check():
    """blender/bench/seam_check.py on the fight bench: every paper seam, left and right, measured on baked playback."""
    film = 'fight-bench'
    # ALWAYS a fresh timeline and motion export: the seams are measured on the bake of these, and the copies on disk
    # can be days old (30 Nov: the check measured a 29 Nov 03:43 timeline, before the two-hand grip reached Blender,
    # and blamed today's parts for yesterday's poses)
    for cmd in (['node', 'tools/timeline.mjs', f'film/{film}.json', '--quiet'], ['node', 'tools/export_motion.mjs', f'film/{film}.json']):
        rc, so, se = run(cmd, T_TIMELINE)
        if rc != 0:
            return {'ok': False, 'detail': cmd[1] + ' failed: ' + last_line(se + so), 'rows': []}
    if not os.path.exists(BLENDER):
        return {'ok': False, 'detail': 'Blender not found (' + BLENDER + ')', 'rows': []}
    import tempfile
    js = os.path.join(tempfile.gettempdir(), 'check_all_seams.json')
    if os.path.exists(js):
        os.remove(js)
    rc, so, se = run([BLENDER, '-b', '--python-exit-code', '1', '-P', 'blender/bench/seam_check.py', '--', '--film', film,
                      '--recipes', RIG_RECIPES, '--json', js], T_BLENDER)
    if not os.path.exists(js):
        return {'ok': False, 'detail': 'seam_check crashed: ' + last_line(so + se), 'rows': []}
    rows = json.load(open(js))['rows']
    keep = ('actor', 'recipe', 'seam', 'side', 'gap_mm', 'hole_mm', 'outside', 'outside_depth_mm', 'inner_part', 'outer_part', 'frame', 'outside_frame', 'label')
    return {'ok': True, 'rows': [{k: r.get(k) for k in keep} for r in rows],
            'absolute_fails': [f"{r['actor']} {r['seam']} {r['side']}: {r['gap_mm']} mm see-through at frame {r['frame']}" for r in rows if r['gap_mm'] > 5.0]}


def rig_compare(cur, base):
    fails = []
    bm = {(r['actor'], r['seam'], r['side']): r for r in (base or {}).get('rows', [])}
    for r in cur['rows']:
        b = bm.get((r['actor'], r['seam'], r['side']))
        if b is None:
            continue
        if r['gap_mm'] > b['gap_mm'] + 1.0:
            fails.append(f"rig {r['actor']} {r['seam']} {r['side']}: see-through gap {b['gap_mm']} -> {r['gap_mm']} mm")
        if r['outside'] > b['outside'] * 1.25 + 10:
            fails.append(f"rig {r['actor']} {r['seam']} {r['side']}: triangles cutting through outside the overlap {b['outside']} -> {r['outside']}")
    return fails


def extra_checks(films, want_legs, want_timeline=False, want_rig=False):
    out = {}
    if want_rig:
        out['rig'] = rig_check()
    out['fights'] = fight_checks(want_timeline)
    rc, so, se = run(['node', 'tools/fight_reach.mjs', '--check'], T_TOOL)
    out['fight_reach'] = {'ok': rc == 0, 'detail': last_line(so + se)}

    if 'walk-bench' in films:
        rc, so, se = run(['node', 'tools/timeline.mjs', 'film/walk-bench.json', '--quiet'], T_TIMELINE)
        if rc != 0:
            out['motion_check'] = {'verdict': 'ERROR', 'detail': 'timeline: ' + last_line(se + so)}
        else:
            rc, so, se = run([sys.executable, 'tools/motion_check.py', 'walk-bench', '--json'], T_TOOL)
            mc = jparse(so)
            out['motion_check'] = {'verdict': (mc or {}).get('verdict', 'ERROR'), 'fails': (mc or {}).get('fails', []),
                                   'detail': '' if mc else last_line(se + so)}
    if want_legs:
        film = 'ganryujima-ep1'
        err = None
        if not os.path.exists(os.path.join(REPO, f'output/{film}.timeline.json')):
            rc, so, se = run(['node', 'tools/timeline.mjs', f'film/{film}.json', '--quiet'], T_TIMELINE)
            err = None if rc == 0 else 'timeline export failed'
        if err is None and not os.path.exists(os.path.join(REPO, f'output/{film}.motion.json')):
            rc, so, se = run(['node', 'tools/export_motion.mjs', f'film/{film}.json'], T_TIMELINE)
            err = None if rc == 0 else 'export_motion failed'
        if err is None and not os.path.exists(BLENDER):
            err = 'Blender not found (' + BLENDER + ')'
        if err:
            out['legs_match'] = {'ok': False, 'detail': err}
        else:
            rc, so, se = run([BLENDER, '-b', '--python-exit-code', '1', '-P', 'blender/bench/legs_match.py', '--', '--film', film], T_BLENDER)
            tail = [l for l in (so + se).strip().splitlines() if l.strip()][-3:]
            out['legs_match'] = {'ok': rc == 0, 'detail': ' | '.join(tail)[:300]}
        # rig_match: EVERY joint against the engine's (the arms included: the two-hand grip was lost in Blender until
        # 30 Nov) on a two-handed fight; its timeline and motion export are made fresh, a stale one would test old code
        film, err = 'fight-bench', None
        for cmd in (['node', 'tools/timeline.mjs', f'film/{film}.json', '--quiet'], ['node', 'tools/export_motion.mjs', f'film/{film}.json']):
            rc, so, se = run(cmd, T_TIMELINE)
            if rc != 0:
                err = cmd[1] + ' failed: ' + last_line(se + so)
                break
        if err is None and not os.path.exists(BLENDER):
            err = 'Blender not found (' + BLENDER + ')'
        if err:
            out['rig_match'] = {'ok': False, 'detail': err}
        else:
            rc, so, se = run([BLENDER, '-b', '--python-exit-code', '1', '-P', 'blender/bench/rig_match.py', '--', '--film', film], T_BLENDER)
            tail = [l for l in (so + se).strip().splitlines() if l.startswith('[rig]')][-1:]
            out['rig_match'] = {'ok': rc == 0, 'detail': ' | '.join(tail)[:300]}
    return out


def table(rows, base_films):
    hdr = f"{'film':26} {'valid':5} {'hops':>4} {'slide m':>8} {'flag':>4} {'walks':>5} {'in':>4} {'out':>4}  verdict"
    lines = [hdr, '-' * len(hdr)]
    for r in rows:
        nw = len(r['walks']) if r.get('walks') is not None else '-'
        v = 'FAIL' if r['fails'] else ('ok' if r['film'] in base_films else 'new')
        lines.append(f"{r['film']:26} {'yes' if r['valid'] else 'NO':5} {str(r['hops']):>4} "
                     f"{('%.3f' % r['slide']) if r['slide'] is not None else '-':>8} {str(r['flagged']):>4} "
                     f"{str(nw):>5} {str(r['in_range']):>4} {str(r['out_range']):>4}  {v}")
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--update-baseline', action='store_true')
    ap.add_argument('--film', action='append')
    ap.add_argument('--legs', action='store_true')
    ap.add_argument('--rig', action='store_true', help='paper seam check on baked playback (Blender, ~1 min): blender/bench/seam_check.py')
    ap.add_argument('--timeline', action='store_true', help='export timelines and run fight.mjs --verify (slower)')
    ap.add_argument('--no-extra', action='store_true', help='skip fight_reach / motion_check')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    films = lockfeet_films()
    if a.film:
        films = [f for f in films if f in a.film]
    t0 = time.time()
    rows = []
    for f in films:
        r = check_film(f)
        summarize(r)
        rows.append(r)
        print(f'  checked {f}', file=sys.stderr, flush=True)
    extra = {} if a.no_extra else extra_checks(films, a.legs, a.timeline, a.rig)

    base = json.load(open(BASELINE)) if os.path.exists(BASELINE) else {}
    bfilms = base.get('films', {})
    failed = False
    for r in rows:
        fails, r['notes'] = compare(r, bfilms.get(r['film']))
        r['fails'] = r['errors'] + fails
        failed |= bool(r['fails'])
    bextra = base.get('extra', {})
    efails = []
    if extra.get('fight_reach') and not extra['fight_reach']['ok']:
        efails.append('fight_reach: ' + extra['fight_reach']['detail'])
    mc = extra.get('motion_check')
    if mc and mc['verdict'] != 'PASS' and (bextra.get('motion_check') or {}).get('verdict', 'PASS') == 'PASS':
        efails.append(f"motion_check walk-bench: {mc['verdict']} {mc.get('fails') or mc.get('detail')}")
    for fn, fe in (extra.get('fights') or {}).items():
        bf = ((bextra.get('fights') or {}).get(fn)) or {}
        if not fe['fresh'] and bf.get('fresh', True):
            efails.append(f"fight {fn}: generated keys are STALE (node tools/fight.mjs film/{fn}.json)")
        if fe.get('verify') in ('FAIL', 'ERROR') and bf.get('verify', 'PASS') == 'PASS':
            efails.append(f"fight {fn}: verify {fe['verify']}: {fe['detail']}")
        if fe.get('phrases_bad', 0) > bf.get('phrases_bad', 0) and bf.get('verify'):
            efails.append(f"fight {fn}: {fe['phrases_bad']} phrase(s) without the planned contact (was {bf.get('phrases_bad', 0)})")
    rg = extra.get('rig')
    if rg and not rg['ok']:
        efails.append('rig: ' + rg['detail'])
    elif rg:
        efails += rig_compare(rg, bextra.get('rig'))
    lg = extra.get('legs_match')
    if lg and not lg['ok']:
        efails.append('legs_match: ' + lg['detail'])
    rm = extra.get('rig_match')
    if rm and not rm['ok']:
        efails.append('rig_match: ' + rm['detail'])
    failed |= bool(efails)

    if a.update_baseline:
        newf = dict(bfilms)
        for r in rows:
            if r['errors']:
                print(f"not recording {r['film']}: {r['errors']}", file=sys.stderr)
                continue
            newf[r['film']] = {k: r[k] for k in ('valid', 'hops', 'slide', 'flagged', 'walks')}
        newe = dict(bextra)
        newe.update({k: v for k, v in extra.items() if k not in ('legs_match', 'rig_match', 'fights') and not (k == 'rig' and not v.get('ok'))})
        newe['fights'] = {fn: {**(bextra.get('fights', {}).get(fn, {})), **fe} for fn, fe in (extra.get('fights') or {}).items()}
        os.makedirs(os.path.dirname(BASELINE), exist_ok=True)
        with open(BASELINE, 'w') as fh:
            json.dump({'note': 'written by tools/check_all.py --update-baseline; compared by tools/check_all.py',
                       'films': newf, 'extra': newe}, fh, indent=1, sort_keys=True)
            fh.write('\n')
        print(f'baseline written: {len(newf)} films -> {os.path.relpath(BASELINE, REPO)}')

    if a.json:
        print(json.dumps({'rows': rows, 'extra': extra, 'extra_fails': efails,
                          'failed': failed and not a.update_baseline}, indent=1))
    else:
        print(table(rows, bfilms))
        for k, v in extra.items():
            if k == 'rig':
                print('\nrig seams (fight-bench baked playback, see-through gap mm / one-sided hole mm / tris cutting outside the overlap):')
                for r in v.get('rows', []):
                    print(f"  {r['actor']:7} {r['seam']:16} {r['side'] or '-':2} {r['gap_mm']:6.1f} {r['hole_mm']:6.1f} {r['outside']:5}" + ('   > 5 mm' if r['gap_mm'] > 5 else ''))
                for f in v.get('absolute_fails', []):
                    print('  SEAM FAIL (absolute, 5 mm rule):', f)
                if not v['ok']:
                    print('  rig check did not run:', v['detail'])
                continue
            if k == 'fights':
                for fn, fe in v.items():
                    print(f"\nfight {fn}: keys {'fresh' if fe['fresh'] else 'STALE'}"
                          + (f", verify {fe['verify']} ({fe.get('phrases_ok', 0)} ok / {fe.get('phrases_bad', 0)} bad / {fe.get('strays', 0)} stray)" if 'verify' in fe else ' (verify: use --timeline)'))
                continue
            print(f"\n{k}: " + (v.get('verdict') or ('ok' if v.get('ok') else 'FAIL')) + (f"  {v['detail']}" if v.get('detail') else ''))
        for r in rows:
            for n in r['notes']:
                print(f"  note  {r['film']}: {n}")
        for r in rows:
            for f in r['fails']:
                print(f"  FAIL  {r['film']}: {f}")
        for f in efails:
            print(f'  FAIL  {f}')
        print(f"\n{'FAIL' if failed else 'PASS'} in {time.time() - t0:.0f}s ({len(rows)} films)")
    return 0 if (a.update_baseline or not failed) else 1


if __name__ == '__main__':
    sys.exit(main())
