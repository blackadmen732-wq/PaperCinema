#!/usr/bin/env python3
"""Print the cloth measure table (output/cloth/<film>-<tag>.json) for a frame range: python3 tools/cloth_table.py FILE [lo hi]"""
import json
import sys

d = json.load(open(sys.argv[1]))['samples']
lo, hi = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (0, 10 ** 9)
P = ('head', 'chest', 'upperarm', 'forearm', 'thigh', 'shin', 'foot', 'own-arm', 'arm')
print('%-7s %-9s ' % ('actor', 'panel') + ' '.join('%8s' % p for p in P))
for a in sorted({s['actor'] for s in d}):
    rows_all = [s for s in d if s['actor'] == a and lo <= s['frame'] <= hi]
    for p in ('sleeve.R', 'sleeve.L', 'hakama.R', 'hakama.L'):
        rows = [s[p] for s in rows_all if p in s]
        if rows:
            print('%-7s %-9s ' % (a, p) + ' '.join('%8s' % (('%.1f' % (100 * max(r[k] for r in rows))) if k in rows[0] and max(r[k] for r in rows) > 0 else '-') for k in P))
    f = [s['face'] for s in rows_all]
    if f:
        print('%-7s face hidden: any max %.0f%%, sleeve adds (excess) max %.0f%%, frames excess>10%%: %d' % (a, 100 * max(x['any'] for x in f), 100 * max(x.get('excess', 0) for x in f), len([s for s in rows_all if s['face'].get('excess', 0) > 0.1])))
