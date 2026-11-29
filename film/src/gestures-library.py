#!/usr/bin/env python3
"""GESTURES: the upper-body acting library. One definition, written into library/poses.json (the 'g-*' poses) and
library/moves.json (the gesture moves). Same names, same timings on every character: nothing here knows a character.

    python3 film/src/gestures-library.py          # merge into library/poses.json + library/moves.json (idempotent)
    python3 film/src/gestures-library.py --index  # print each gesture's duration and peak time (dt)

Every gesture is  rest -> ANTICIPATION (the body goes the other way first) -> ACTION -> OVERSHOOT (past the pose) ->
SETTLE (back to the pose, then a hold) -> rest.  Each one starts and ends in 'g-rest', so any two can be chained and a
hold between them is a hold of one pose.  Only the upper body is touched (the legs belong to lockFeet).

Channels (engine/figure.js BASE_POSE): torso tx/ty/tz, chest cx/cy/cz, neck nx/ny, head hx/hy/hz, clavicles rcy/rcz/lcy/lcz,
shoulders rsx/rsy/rsz lsx/lsy/lsz (negative sx = arm forward; right side = -x, so + rsz opens the right arm out and - lsz
the left), elbows rex/lex (negative = bend), forearm twist rfy/lfy, wrists rwx/rwz lwx/lwz, eyelids lid.
"""
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# the engine's own defaults (engine/figure.js BASE_POSE): a pose that does not name a channel gets these
D = dict(tx=0, ty=0, tz=0, cx=0, cy=0, cz=0, nx=0, ny=0, hx=0, hy=0, hz=0, rcy=0, rcz=0, lcy=0, lcz=0,
         rsx=0.05, rsy=0, rsz=0.12, rex=-0.15, rfy=0, rwx=0, rwz=0,
         lsx=0.05, lsy=0, lsz=-0.12, lex=-0.15, lfy=0, lwx=0, lwz=0, lid=0)


def P(**kw):
    """A full upper-body pose: the defaults and what is given."""
    bad = set(kw) - set(D)
    assert not bad, bad
    return {**D, **kw}


def _limits():
    """engine/limits.js LIMITS -> {channel: (lo, hi)}: the generated poses are clamped to them (a mixed pose can pass one)."""
    src = open(os.path.join(REPO, 'engine', 'limits.js')).read().split('export const LIMITS = {')[1].split('};')[0]
    return {m[0]: (float(m[1]), float(m[2])) for m in re.findall(r'(\w+): \[(-?[\d.]+), (-?[\d.]+)\]', src)}


LIM = _limits()


def mix(a, b, k):
    """a + k * (b - a) channel by channel (k < 0 = the other way, k > 1 = past b)."""
    out = {c: a[c] + (b[c] - a[c]) * k for c in D}
    return {c: min(max(v, LIM[c][0]), LIM[c][1]) if c in LIM else v for c, v in out.items()}


REST = P(rsx=0.04, rsz=0.14, rex=-0.22, rwx=0.08, lsx=0.04, lsz=-0.14, lex=-0.22, lwx=0.08)


def mirror(p):
    """right <-> left (rsz/lsz, the twists and the side turns change sign)."""
    out = dict(p)
    for r, l in (('rsx', 'lsx'), ('rex', 'lex'), ('rwx', 'lwx'), ('rcy', 'lcy'), ('rcz', 'lcz')):
        out[r], out[l] = p[l], p[r]
    for r, l in (('rsz', 'lsz'), ('rsy', 'lsy'), ('rfy', 'lfy'), ('rwz', 'lwz')):
        out[r], out[l] = -p[l], -p[r]
    for c in ('ty', 'tz', 'cy', 'cz', 'ny', 'hy', 'hz'):
        out[c] = -p[c]
    return out


# ---------------------------------------------------------------------------------------------------------------
# THE GESTURES. Each: {pose-name: pose}, then 'beats' = [(dt seconds, pose name, extra fields)], 'peak' = the beat to
# look at. The poses of a gesture are written as the CHANGE from REST (so a number reads as 'how far from calm').
# ---------------------------------------------------------------------------------------------------------------
G = {}          # gesture -> {'poses': {name: pose}, 'beats': [...], 'peak': dt, 'note': str}


def gesture(name, note, poses, beats, peak):
    G[name] = {'poses': poses, 'beats': beats, 'peak': peak, 'note': note}


def R(**kw):                      # REST with these channels changed
    return {**REST, **kw}


# ---- hand-on-hilt: the right hand goes to the hilt at the left hip, the left hand to the scabbard ------------------
hilt = R(rsx=-0.5, rsz=-0.1, rex=-1.35, rwx=0.3, lsx=-0.15, lsz=-0.3, lex=-1.0, tx=0.04, cy=0.04, hy=0.0)
gesture('hand-on-hilt', 'right hand to the hilt, left hand to the scabbard',
        {'g-hilt-antic': mix(REST, hilt, -0.3), 'g-hilt': hilt, 'g-hilt-over': mix(REST, hilt, 1.15)},
        [(0, 'g-rest', {}), (0.22, 'g-hilt-antic', {}), (0.52, 'g-hilt-over', {'ease': 'out'}),
         (0.68, 'g-hilt', {}), (1.1, 'g-hilt', {}), (1.55, 'g-rest', {})], 0.68)

# ---- ready-to-draw: breathe in, sink on the hilt, lean into the draw ------------------------------------------------
ready = R(rsx=-0.55, rsz=0.0, rex=-1.5, rwx=0.35, lsx=-0.3, lsz=-0.32, lex=-1.25, tx=0.12, cx=0.05, hx=-0.05, cy=0.06,
          rcz=0.05, lcz=0.05)
gesture('ready-to-draw', 'breath in, the hand closes on the hilt, the body leans into the draw',
        {'g-ready-antic': R(cx=-0.08, rcz=0.1, lcz=0.1, tx=-0.03, hx=-0.04, rsx=-0.3, rsz=0.0, rex=-1.2, lsx=-0.15,
                            lsz=-0.25, lex=-1.0),
         'g-ready': ready, 'g-ready-over': mix(REST, ready, 1.2)},
        [(0, 'g-rest', {}), (0.3, 'g-hilt', {}), (0.55, 'g-ready-antic', {}),
         (0.8, 'g-ready-over', {'ease': 'out'}), (0.98, 'g-ready', {}), (1.6, 'g-ready', {}), (2.1, 'g-rest', {})], 0.98)

# ---- point: the arm swings out to the side, the head and eyes arrive first ------------------------------------------
point = R(rsx=-0.35, rsz=1.4, rex=-0.08, rwx=0.0, rcz=0.04, cy=-0.12, ty=-0.1, hy=-0.45, ny=-0.12, tx=0.03)
gesture('point', 'head turns, the arm is thrown out to the side and stops with a snap',
        {'g-point-antic': R(rsx=0.1, rsz=0.0, rex=-1.0, cy=0.05, hy=0.1, ny=0.04, rcz=0.05),
         'g-point-look': R(hy=-0.45, ny=-0.12, cy=-0.04, rsz=0.0, rex=-0.9, rsx=0.0),
         'g-point': point, 'g-point-over': mix(REST, point, 1.12)},
        [(0, 'g-rest', {}), (0.2, 'g-point-antic', {}), (0.38, 'g-point-look', {'ease': 'out'}),
         (0.55, 'g-point-over', {'ease': 'out'}), (0.7, 'g-point', {}), (1.3, 'g-point', {}), (1.8, 'g-rest', {})], 0.7)

# ---- reach-and-take: reach out palm up, close, pull in --------------------------------------------------------------
reach = R(rsx=-1.35, rsz=0.22, rex=-0.3, rwx=0.4, rfy=-0.7, tx=0.14, cx=0.05, hx=0.08, rcy=0.12)
take = R(rsx=-0.75, rsz=0.15, rex=-1.35, rwx=0.1, rfy=-0.3, tx=0.05, hx=0.03, rcy=0.04)
gesture('reach-and-take', 'reach, close the hand, pull it back to the chest',
        {'g-reach-antic': R(rsx=0.2, rsz=0.2, rex=-0.5, tx=-0.04, rcy=-0.08, hx=0.0),
         'g-reach': reach, 'g-reach-over': mix(REST, reach, 1.1),
         'g-take-grip': R(**{**reach, 'rwx': -0.1, 'rfy': -0.2}), 'g-take': take,
         'g-take-over': mix(REST, take, 1.15)},
        [(0, 'g-rest', {}), (0.22, 'g-reach-antic', {}), (0.55, 'g-reach-over', {'ease': 'out'}),
         (0.7, 'g-reach', {}), (0.85, 'g-take-grip', {}), (0.97, 'g-take-grip', {}), (1.22, 'g-take-over', {'ease': 'out'}),
         (1.4, 'g-take', {}), (1.8, 'g-take', {}), (2.3, 'g-rest', {})], 1.4)

# ---- give: both hands offer, palms up, with a small bow ---------------------------------------------------------------
give = R(rsx=-0.95, rsz=0.12, rex=-1.1, rwx=0.25, rfy=-0.9, lsx=-0.95, lsz=-0.12, lex=-1.1, lwx=0.25, lfy=0.9,
         tx=0.2, hx=0.12, cx=0.04)
gesture('give', 'the hands rise to the belly, then offer forward with a small bow',
        {'g-give-antic': R(rsx=-0.5, rsz=-0.05, rex=-1.5, rwx=0.2, rfy=-0.5, lsx=-0.5, lsz=0.05, lex=-1.5, lwx=0.2,
                           lfy=0.5, tx=0.02, cx=-0.03),
         'g-give': give, 'g-give-over': mix(REST, give, 1.15)},
        [(0, 'g-rest', {}), (0.28, 'g-give-antic', {}), (0.62, 'g-give-over', {'ease': 'out'}),
         (0.8, 'g-give', {}), (1.4, 'g-give', {}), (1.95, 'g-rest', {})], 0.8)

# ---- two-hand-hold: both hands together in front of the belly (the grip of a held thing) the hands never part ----------
hold = R(rsx=-0.8, rsz=-0.02, rex=-1.5, rwx=0.2, lsx=-0.8, lsz=0.02, lex=-1.5, lwx=0.2, tx=0.03, hx=0.04)
gesture('two-hand-hold', 'both hands come together in front of the belly and stay together',
        {'g-hold-antic': R(rsx=-0.25, rsz=0.3, rex=-0.9, lsx=-0.25, lsz=-0.3, lex=-0.9, cx=-0.03),
         'g-hold': hold, 'g-hold-over': R(**{**mix(REST, hold, 1.1), 'rsz': -0.02, 'lsz': 0.02}),
         'g-hold-low': R(**{**hold, 'rsx': -0.7, 'lsx': -0.7, 'tx': 0.05})},
        [(0, 'g-rest', {}), (0.2, 'g-hold-antic', {}), (0.45, 'g-hold-over', {'ease': 'out'}),
         (0.6, 'g-hold', {}), (1.0, 'g-hold-low', {}), (1.4, 'g-hold', {}), (1.8, 'g-rest', {})], 0.6)

# ---- wave: the arm out and up, the forearm waves from the wrist ---------------------------------------------------
wave = R(rsx=-0.15, rsz=1.1, rex=-1.7, rwx=0.1, rfy=0.0, rcz=0.1, hy=-0.1, hz=-0.06, cz=-0.04)
wa = {**wave, 'rwz': 0.4, 'rfy': 0.45, 'hz': -0.08}
wb = {**wave, 'rwz': -0.4, 'rfy': -0.45, 'hz': -0.04}
gesture('wave', 'arm up beside the head, three waves from the wrist',
        {'g-wave-antic': R(rsx=0.1, rsz=0.45, rex=-0.9, rcz=0.0, hz=0.04),
         'g-wave-a': wa, 'g-wave-b': wb, 'g-wave': wave},
        [(0, 'g-rest', {}), (0.2, 'g-wave-antic', {}), (0.5, 'g-wave-a', {'ease': 'out'}),
         (0.68, 'g-wave-b', {}), (0.86, 'g-wave-a', {}), (1.04, 'g-wave-b', {}), (1.22, 'g-wave-a', {}),
         (1.4, 'g-wave', {}), (1.55, 'g-wave', {}), (2.05, 'g-rest', {})], 0.86)

# ---- beckon: the hand out, palm down, the fingers fold toward the body twice -----------------------------------------
beck = R(rsx=-1.25, rsz=0.16, rex=-0.55, rwx=-0.2, rfy=0.9, tx=0.05, hx=0.04)
bf = {**beck, 'rwx': 0.9}
gesture('beckon', 'hand out palm down, two scoops from the wrist: come here',
        {'g-beckon-antic': R(rsx=-0.5, rsz=0.18, rex=-1.1, rwx=0.2, rfy=0.5, tx=0.0),
         'g-beckon-out': beck, 'g-beckon-in': bf},
        [(0, 'g-rest', {}), (0.22, 'g-beckon-antic', {}), (0.5, 'g-beckon-out', {'ease': 'out'}),
         (0.62, 'g-beckon-in', {}), (0.76, 'g-beckon-out', {}), (0.88, 'g-beckon-in', {}), (1.05, 'g-beckon-out', {}),
         (1.4, 'g-beckon-out', {}), (1.9, 'g-rest', {})], 0.88)

# ---- hand-to-chest: the right hand lays on the chest, the head bows a little (sincerity) ----------------------------
chest = R(rsx=-0.5, rsz=-0.18, rex=-2.0, rwx=0.1, tx=0.05, hx=0.14, cx=0.03, rcz=-0.02)
gesture('hand-to-chest', 'the right hand rises to the chest, the head bows a little',
        {'g-chest-antic': R(rsx=0.1, rsz=0.3, rex=-0.5, cx=-0.04, hx=-0.05),
         'g-chest': chest, 'g-chest-over': mix(REST, chest, 1.14)},
        [(0, 'g-rest', {}), (0.24, 'g-chest-antic', {}), (0.58, 'g-chest-over', {'ease': 'out'}),
         (0.76, 'g-chest', {}), (1.6, 'g-chest', {}), (2.15, 'g-rest', {})], 0.76)

# ---- cover-face: both hands up in front of the face, the head turns away ------------------------------------------
cover = R(rsx=-2.0, rsz=0.05, rex=-2.2, rwx=0.2, lsx=-2.0, lsz=-0.05, lex=-2.2, lwx=0.2, tx=0.1, cx=0.06, hx=0.12,
          hy=0.15, hz=0.05, rcz=0.15, lcz=0.15)
gesture('cover-face', 'both hands snap up before the face, the head turns away',
        {'g-cover-antic': R(cx=-0.06, tx=-0.06, hx=-0.08, rsx=0.2, lsx=0.2), 'g-cover': cover,
         'g-cover-over': mix(REST, cover, 1.12)},
        [(0, 'g-rest', {}), (0.14, 'g-cover-antic', {}), (0.34, 'g-cover-over', {'ease': 'out'}),
         (0.48, 'g-cover', {}), (1.3, 'g-cover', {}), (1.9, 'g-rest', {})], 0.48)

# ---- fists-tense: the arms tighten, the shoulders rise, the fists shake once ---------------------------------------
fist = R(rsx=0.12, rsz=0.3, rex=-0.7, rwx=-0.35, rfy=0.3, lsx=0.12, lsz=-0.3, lex=-0.7, lwx=-0.35, lfy=-0.3,
         rcz=0.22, lcz=0.22, tx=0.1, hx=0.1, cx=0.04)
gesture('fists-tense', 'the shoulders rise, the fists clench and tremble once',
        {'g-fists-antic': R(rcz=-0.04, lcz=-0.04, cx=-0.05, tx=-0.02, hx=-0.04, rsz=0.1, lsz=-0.1),
         'g-fists': fist, 'g-fists-over': mix(REST, fist, 1.18),
         'g-fists-shake': R(**{**fist, 'rwx': -0.5, 'lwx': -0.5, 'rsx': 0.18, 'lsx': 0.18, 'cx': 0.06})},
        [(0, 'g-rest', {}), (0.2, 'g-fists-antic', {}), (0.42, 'g-fists-over', {'ease': 'out'}),
         (0.56, 'g-fists', {}), (0.68, 'g-fists-shake', {}), (0.8, 'g-fists', {}), (0.92, 'g-fists-shake', {}),
         (1.04, 'g-fists', {}), (1.6, 'g-fists', {}), (2.1, 'g-rest', {})], 0.56)

# ---- shrug: the shoulders rise with the palms turning up, the head tilts, then it drops ---------------------------
shrug = R(rcz=0.3, lcz=0.3, rsz=0.5, lsz=-0.5, rsx=-0.2, lsx=-0.2, rex=-1.2, lex=-1.2, rwx=0.5, lwx=0.5, rfy=-0.8,
          lfy=0.8, hz=0.18, hx=0.05, cx=-0.03, tx=-0.02)
gesture('shrug', 'a breath in, the shoulders and palms rise, the head tilts, then everything drops',
        {'g-shrug-antic': R(rcz=-0.1, lcz=-0.1, cx=0.04, tx=0.03, hx=0.04), 'g-shrug': shrug,
         'g-shrug-over': mix(REST, shrug, 1.18),
         'g-shrug-drop': R(rcz=-0.04, lcz=-0.04, rsz=0.22, lsz=-0.22, rex=-0.45, lex=-0.45, hz=0.04, cx=0.02)},
        [(0, 'g-rest', {}), (0.2, 'g-shrug-antic', {}), (0.42, 'g-shrug-over', {'ease': 'out'}),
         (0.56, 'g-shrug', {}), (1.0, 'g-shrug', {}), (1.22, 'g-shrug-drop', {'ease': 'in'}), (1.45, 'g-rest', {})], 0.56)

# ---- nod: the head lifts, then dips twice (the second smaller) --------------------------------------------------------
nodd = R(hx=0.3, nx=0.1, cx=0.03)
gesture('nod', 'the head lifts, nods down twice, the second one smaller',
        {'g-nod-antic': R(hx=-0.1, nx=-0.04, cx=-0.01), 'g-nod': nodd, 'g-nod-over': R(hx=0.36, nx=0.12, cx=0.04),
         'g-nod-up': R(hx=0.0, nx=0.0), 'g-nod-small': R(hx=0.22, nx=0.07, cx=0.02)},
        [(0, 'g-rest', {}), (0.16, 'g-nod-antic', {}), (0.34, 'g-nod-over', {'ease': 'out'}),
         (0.44, 'g-nod', {}), (0.6, 'g-nod-up', {}), (0.76, 'g-nod-small', {'ease': 'out'}), (1.05, 'g-nod-up', {}),
         (1.3, 'g-rest', {})], 0.34)

# ---- head-shake: no. the head swings left and right, each swing smaller, the chest follows a beat late -----------------
gesture('head-shake', 'no: the head swings, four swings, each smaller; the chest follows a beat late',
        {'g-shake-antic': R(hy=0.12, ny=0.04, cy=0.0), 'g-shake-1': R(hy=-0.5, ny=-0.16, cy=-0.04, hz=-0.04),
         'g-shake-2': R(hy=0.44, ny=0.14, cy=0.07, hz=0.04), 'g-shake-3': R(hy=-0.32, ny=-0.1, cy=-0.05),
         'g-shake-4': R(hy=0.2, ny=0.06, cy=0.04), 'g-shake-5': R(hy=-0.08, ny=-0.02, cy=-0.02)},
        [(0, 'g-rest', {}), (0.14, 'g-shake-antic', {}), (0.34, 'g-shake-1', {'ease': 'out'}),
         (0.56, 'g-shake-2', {}), (0.76, 'g-shake-3', {}), (0.94, 'g-shake-4', {}), (1.1, 'g-shake-5', {}),
         (1.4, 'g-rest', {})], 0.56)

# ---- look-around: the neck and head lead, the chest follows, then the waist; then back the other way -----------------
gesture('look-around', 'the head turns first, the chest follows a beat late; a look right, a look left, back',
        {'g-look-r1': R(ny=-0.3, hy=-0.1), 'g-look-r2': R(ny=-0.3, hy=-0.6, cy=-0.04, hx=-0.03),
         'g-look-r3': R(ny=-0.25, hy=-0.6, cy=-0.24, ty=-0.08, hx=-0.03),
         'g-look-l1': R(ny=0.3, hy=0.1, cy=-0.1), 'g-look-l2': R(ny=0.3, hy=0.6, cy=-0.04, hx=-0.03),
         'g-look-l3': R(ny=0.25, hy=0.6, cy=0.24, ty=0.08, hx=-0.03),
         'g-look-c': R(hy=0.0, ny=0.0, cy=0.05, hx=0.02)},
        [(0, 'g-rest', {}), (0.18, 'g-look-r1', {}), (0.4, 'g-look-r2', {'ease': 'out'}),
         (0.62, 'g-look-r3', {'ease': 'out'}), (1.15, 'g-look-r3', {}), (1.3, 'g-look-l1', {}),
         (1.55, 'g-look-l2', {'ease': 'out'}), (1.78, 'g-look-l3', {'ease': 'out'}), (2.3, 'g-look-l3', {}),
         (2.6, 'g-look-c', {}), (2.95, 'g-rest', {})], 0.62)

# ---- idle variants: a slow breathing hold with the mood in the body; each starts and ends in rest -------------------
calm = R(rcz=-0.04, lcz=-0.04, hx=-0.03, cx=0.0)
calm_in = R(rcz=-0.04, lcz=-0.04, hx=-0.02, cx=-0.035, rsz=0.15, lsz=-0.15)
gesture('idle-calm', 'upright, shoulders low, one slow deep breath',
        {'g-calm': calm, 'g-calm-in': calm_in, 'g-calm-out': R(rcz=-0.06, lcz=-0.06, hx=-0.04, cx=0.02)},
        [(0, 'g-rest', {}), (0.4, 'g-calm', {'ease': 'out'}), (1.1, 'g-calm-in', {}), (1.9, 'g-calm-out', {}),
         (2.6, 'g-calm', {}), (3.1, 'g-rest', {})], 1.1)
tense = R(rcz=0.16, lcz=0.16, rsz=0.24, lsz=-0.24, rex=-0.6, lex=-0.6, rwx=-0.2, lwx=-0.2, tx=0.07, hx=0.07, cx=0.03)
gesture('idle-tense', 'shoulders up, arms stiff and a little out, short shallow breaths, a glance',
        {'g-tense': tense, 'g-tense-in': {**tense, 'cx': 0.0, 'rcz': 0.2, 'lcz': 0.2},
         'g-tense-out': {**tense, 'cx': 0.05, 'hy': -0.1, 'ny': -0.03},
         'g-tense-glance': {**tense, 'cx': 0.02, 'hy': 0.12, 'ny': 0.04, 'rwx': -0.28, 'lwx': -0.28}},
        [(0, 'g-rest', {}), (0.3, 'g-tense', {'ease': 'out'}), (0.65, 'g-tense-in', {}), (0.95, 'g-tense-out', {}),
         (1.25, 'g-tense-in', {}), (1.55, 'g-tense-glance', {}), (1.95, 'g-tense-out', {}), (2.25, 'g-tense', {}),
         (2.75, 'g-rest', {})], 0.95)
tired = R(tx=0.2, cx=0.12, hx=0.18, nx=0.07, rcy=0.12, lcy=0.12, rcz=-0.12, lcz=-0.12, rsx=0.14, rsz=0.08, rex=-0.1,
          lsx=0.14, lsz=-0.08, lex=-0.1, rwx=0.2, lwx=0.2, lid=0.55, hz=0.05)
gesture('idle-tired', 'slumped, the arms heavy, the lids half shut; one long sigh and a slow blink',
        {'g-tired': tired, 'g-tired-in': {**tired, 'cx': 0.04, 'hx': 0.1, 'lid': 0.4, 'rcz': -0.04, 'lcz': -0.04},
         'g-tired-sigh': {**tired, 'cx': 0.17, 'hx': 0.24, 'tx': 0.24, 'lid': 0.75, 'rcz': -0.16, 'lcz': -0.16},
         'g-tired-blink': {**tired, 'lid': 1.0}},
        [(0, 'g-rest', {}), (0.55, 'g-tired', {'ease': 'out'}), (1.2, 'g-tired-in', {}), (1.85, 'g-tired-sigh', {}),
         (2.15, 'g-tired-blink', {}), (2.4, 'g-tired', {}), (3.0, 'g-tired', {}), (3.6, 'g-rest', {})], 1.85)
angry = R(rcz=0.2, lcz=0.2, rsx=0.1, rsz=0.34, lsx=0.1, lsz=-0.34, rex=-0.95, lex=-0.95, rwx=-0.4, lwx=-0.4, rfy=0.3,
          lfy=-0.3, tx=0.16, cx=0.06, hx=0.16, nx=0.05, lid=0.3)
gesture('idle-angry', 'chest forward, head low, fists clenched, a hard breath and a tremor',
        {'g-angry': angry, 'g-angry-in': {**angry, 'cx': 0.14, 'tx': 0.12, 'hx': 0.1, 'rcz': 0.26, 'lcz': 0.26},
         'g-angry-out': {**angry, 'cx': 0.02, 'tx': 0.19, 'hx': 0.2, 'rwx': -0.5, 'lwx': -0.5},
         'g-angry-shake': {**angry, 'rsx': 0.16, 'lsx': 0.16, 'rwx': -0.52, 'lwx': -0.52, 'hy': 0.04}},
        [(0, 'g-rest', {}), (0.3, 'g-angry', {'ease': 'out'}), (0.75, 'g-angry-in', {}), (1.1, 'g-angry-out', {}),
         (1.22, 'g-angry-shake', {}), (1.34, 'g-angry-out', {}), (1.46, 'g-angry-shake', {}), (1.58, 'g-angry', {}),
         (2.1, 'g-angry', {}), (2.6, 'g-rest', {})], 1.1)

# ---- flinch: a flick of fear, back to guard -----------------------------------------------------------------------------
flinch = R(tx=0.22, cx=0.12, hx=0.2, hy=-0.2, rcz=0.3, lcz=0.3, rsx=-0.65, rsz=0.2, rex=-1.5, lsx=-0.65, lsz=-0.2,
           lex=-1.5, lid=0.9, tz=0.06, rwx=0.3, lwx=0.3)
gesture('flinch', 'a flick of fear: the head ducks, the arms jump up, the eyes shut, then it eases',
        {'g-flinch-antic': R(cx=-0.05, tx=-0.04, hx=-0.06, rcz=0.04, lcz=0.04), 'g-flinch': flinch,
         'g-flinch-over': mix(REST, flinch, 1.15),
         'g-flinch-ease': mix(REST, flinch, 0.55)},
        [(0, 'g-rest', {}), (0.07, 'g-flinch-antic', {}), (0.2, 'g-flinch-over', {'ease': 'out'}),
         (0.3, 'g-flinch', {}), (0.55, 'g-flinch', {}), (0.9, 'g-flinch-ease', {'ease': 'in'}), (1.3, 'g-rest', {})], 0.3)

# ---- surprise: a start back, the hands up, the head up; then it eases ---------------------------------------------------
surprise = R(tx=-0.14, cx=-0.1, hx=-0.2, rsx=-0.55, rsz=0.8, rex=-0.7, lsx=-0.55, lsz=-0.8, lex=-0.7, rwx=0.6, lwx=0.6,
             rcz=0.14, lcz=0.14, nx=-0.06)
gesture('surprise', 'a tiny dip, then a start back with the hands thrown up and the head high',
        {'g-surprise-antic': R(tx=0.05, cx=0.04, hx=0.06, rsz=0.1, lsz=-0.1), 'g-surprise': surprise,
         'g-surprise-over': mix(REST, surprise, 1.2), 'g-surprise-ease': mix(REST, surprise, 0.6)},
        [(0, 'g-rest', {}), (0.12, 'g-surprise-antic', {}), (0.28, 'g-surprise-over', {'ease': 'out'}),
         (0.42, 'g-surprise', {}), (1.0, 'g-surprise', {}), (1.4, 'g-surprise-ease', {'ease': 'in'}), (1.9, 'g-rest', {})], 0.42)

# ---- hit-reaction: struck on the left flank: tense, a jerk away, the arms fly, a stagger forward, recover --------------------
hit = R(tx=-0.2, cx=-0.2, hx=-0.22, cy=0.2, ty=0.25, tz=0.18, hy=-0.2, rsx=0.5, rsz=0.9, rex=-0.4, lsx=-0.2, lsz=-0.7,
        lex=-0.6, rwx=0.4, lwx=0.4, rcz=0.1, lcz=0.2, lid=0.7)
gesture('hit-reaction', 'the body tenses, is thrown away from the blow, the arms fly, it staggers forward and recovers',
        {'g-hit-antic': R(tx=0.09, cx=0.07, hx=0.06, rcz=0.14, lcz=0.14, rsx=-0.1, lsx=-0.1), 'g-hit': hit, 'g-hit-over': mix(REST, hit, 1.3),
         'g-hit-fold': R(tx=0.18, cx=0.14, hx=0.12, cy=0.08, tz=0.08, rsx=0.0, rsz=0.3, lsx=-0.2, lsz=-0.4, lex=-0.7,
                         lid=0.6)},
        [(0, 'g-rest', {}), (0.2, 'g-hit-antic', {}), (0.31, 'g-hit-over', {'ease': 'out'}), (0.44, 'g-hit', {}),
         (0.7, 'g-hit-fold', {'ease': 'out'}), (1.05, 'g-hit-fold', {}), (1.6, 'g-rest', {})], 0.31)

ORDER = list(G)

# ---------------------------------------------------------------------------------------------------------------
# EASE-IN AND EASE-OUT, MEASURED (tools/motion_check.py: no hard starts, no hard stops). A body that leaves a hold, or
# arrives at one, may not do it at more than SPEED_IN summed rad/s: so the first beat out of rest, the beat that lands
# on a held pose and the last beat back to rest are stretched until their summed joint travel / time is within it.
# A gesture therefore always starts and ends gently, whatever the numbers above say. Later beats move up.
# ---------------------------------------------------------------------------------------------------------------
SPEED_IN = float(os.environ.get('GESTURE_SPEED_IN', 2.6))


def fit(g):
    names = [b[1] for b in g['beats']]
    allp = {**g['poses'], 'g-rest': REST}
    for n in names:
        if n in ('g-hilt',) and n not in allp:
            allp[n] = G['hand-on-hilt']['poses']['g-hilt']
    beats = [list(b) for b in g['beats']]
    orig = [b[0] for b in beats]
    shift = 0.0
    for i in range(len(beats)):
        beats[i][0] = round(orig[i] + shift, 3)
        if i == 0:
            continue
        a, b = allp[names[i - 1]], allp[names[i]]
        delta = sum(abs(a[c] - b[c]) for c in D)
        T = beats[i][0] - beats[i - 1][0]
        holds_next = i + 1 < len(names) and names[i + 1] == names[i]
        after_hold = i >= 2 and names[i - 1] == names[i - 2]
        if i == 1 or holds_next or after_hold or i == len(beats) - 1:
            need = delta / ((SPEED_IN * (0.6 if any(c in allp[names[i]] and abs(allp[names[i]][c] - REST[c]) > 0.05 for c in ('hy', 'ny')) and i == 1 else 1)) if (i == 1 or holds_next) else SPEED_IN * 1.7)
            if T < need:
                shift += need - T
                beats[i][0] = round(beats[i - 1][0] + need, 3)
    g['peak'] = next(beats[i][0] for i in range(len(beats)) if orig[i] == g['peak'])
    g['beats'] = [tuple(b) for b in beats]


for _g in G.values():
    fit(_g)


def duration(g):
    return g['beats'][-1][0]


def write():
    pp = os.path.join(REPO, 'library', 'poses.json')
    mp = os.path.join(REPO, 'library', 'moves.json')
    poses = json.load(open(pp))
    moves = json.load(open(mp))
    for k in [k for k in poses if k.startswith('g-')]:
        del poses[k]
    for k in [k for k in moves if k.startswith('g-') or k in G]:
        del moves[k]

    def put(name, p):
        poses[name] = {c: round(v, 3) for c, v in p.items() if abs(v - D[c]) > 1e-6}

    put('g-rest', REST)
    for name, g in G.items():
        for pn, p in g['poses'].items():
            put(pn, p)
        moves[name] = [{'dt': dt, 'pose': pn, **extra} for dt, pn, extra in g['beats']]
    json.dump(poses, open(pp, 'w'), indent=1)
    json.dump(moves, open(mp, 'w'), indent=1)
    print('poses:', len([k for k in poses if k.startswith('g-')]), ' gesture moves:', len(G))


if __name__ == '__main__':
    if '--index' in sys.argv:
        for n, g in G.items():
            print('%-16s %.2f s  peak at %.2f s' % (n, duration(g), g['peak']))
    else:
        write()
