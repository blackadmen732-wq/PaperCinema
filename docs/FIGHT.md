# Fights as data: the fight layer (29 Nov 2026)

Mark, 28-29 Nov: "different movement, different animation... fight, fight scenes, how long it lasts, different
sections". Until now every exchange was written key by key for both fighters (film/src/ganryujima-ep1.py), and the
blades met only if two hand-made arcs happened to cross. Now a fight is a list of PHRASES; the layer writes the keys.

```json
"fights": [{ "id": "duel", "a": "hero", "b": "target", "t": 0.6, "phrases": [
  { "do": "face-off", "dur": 2.6, "gap": 3.0, "circle": 0.55 },
  { "do": "exchange", "by": "b", "attack": "kesa-giri", "result": "clash" },
  { "do": "exchange", "by": "a", "attack": "kiri-oroshi", "result": "clash", "retreat": true },
  { "do": "exchange", "by": "b", "attack": "tsuki", "result": "miss" },
  { "do": "pause", "dur": 0.9 },
  { "do": "bind", "dur": 1.8, "winner": "a" },
  { "do": "reset", "dur": 1.0, "gap": 3.2 },
  { "do": "finish", "by": "a", "attack": "kesa-giri", "fall": "kneel", "zanshin": 1.6, "chiburi": false } ] }]
```

```bash
node tools/fight.mjs film/<name>.json            # compile: keys, clashes, impacts, duel and two-hand windows (idempotent)
node engine/validate.mjs film/<name>.json && node tools/footslide.mjs film/<name>.json
node tools/timeline.mjs film/<name>.json && node tools/fight.mjs film/<name>.json --verify   # the engine saw each clash
```
A film generator writes the phrases, runs the compile, then reads `fights[i]._plan` (every phrase's start, contact
time, gap) to place its camera cuts (film/src/fight-bench.py does exactly this).

## Phrases
| do | what happens | fields |
|---|---|---|
| `face-off` | both take a guard and settle at `gap`, circling the middle by `circle` radians (steps come from the foot planner) | dur, gap, circle, guard (a pose, or {a, b}) |
| `exchange` | the set-up (the attacker closes to the measured distance and takes the attack's first guard), a held beat (`pause`, default 0.25 s: stillness before the burst), the attack, the answer | by, attack, result (clash, miss, hit), answer (default: picked by the cut's line), speed, pause, retreat (the defender gives the ground instead), hold (how long the blades stay crossed) |
| `bind` | both close to the measured bind distance, blades locked at the guards (a clash window over the whole bind), a push and a give, the winner shoves: the loser staggers back | dur, winner |
| `pause` | both hold (the life layer breathes) | dur |
| `reset` | both step to a new gap | dur, gap |
| `finish` | an exchange that lands: the struck fighter snaps back on the contact frame, reels, folds to his knees (`fall: "down"`: falls); the winner holds the finish (zanshin), optional chiburi | by, attack, fall, zanshin, chiburi |

## How the distance and timing are found (measured, not guessed)
- `library/fight.json`: what each move IS in a fight: role (attack, parry, dodge, react, step, bind, finish), the
  attack's cut line (shomen, kesa, gyaku-kesa, yoko, kiri-age, tsuki), the lines each block or dodge covers, hands
  (1 = no two-hand grip over it), the key beat. Rules: `lead` (the block is set 2 frames before the contact), `setup`,
  `stepSpeed` (1.1 m/s: at 1.4 a 1.1 m close made a hop), `minGap`, `hitDepth`, `dodgeClear`.
- `library/fight-reach.json` (GENERATED: `node tools/fight_reach.mjs`; `--check` fails when moves or poses changed):
  the engine's own figure posed at each move's key beat (expandMoves -> resolveKeys -> applyPose): the blade at
  20/40/60/75 % and the tip, the root, head and chest, and for attacks the SWEEP: the blade at 12 steps into the
  contact. A block meets the swing somewhere on that arc (an overhead block stops a vertical cut above the head, where
  the contact pose has already passed it: measured on the bench, solving on the contact pose alone left 30 cm).
- Clash: for every gap 0.8-4 m and every sweep step, the distance between the attacker's blade and the set block; the
  gap and the step where they cross square, near 60 % of the attacker's blade, late in the swing. The contact time is
  that step; the clash window (`film.clashes`) turns the defender's wrist the last few centimetres (engine/combat.js
  clashAim, up to 35 deg), and the engine DETECTS the contact (hit-stop, sparks, sound follow it).
- Hit: the gap puts 75 % of the blade (the cutting part) at the defender's middle; an impact (`film.impacts`, on the
  head for shomen, belly for yoko, chest otherwise) is measured in the bake (tools/bake_events.py).
- Miss: the gap is the hit's (the cut would land), and the dodge is checked to keep the head and chest `dodgeClear`
  (28 cm) off the whole sweep.
- Every phrase prints a warning when the bodies come closer than `minGap` or the blades are more than 15 cm apart.

## Blocks that can meet a cut (tools/pose_solve.mjs)
A sword pose is stated by what it must do (library/pose-specs.json: where the guard is, where the blade points, which
way the edge faces, the left hand on the handle) and solved over the arm (and, for the overhead block, the torso)
inside engine/limits.js: `node tools/pose_solve.mjs --write`; `--show <poses>` prints any pose's blade. The old high
block held the blade pointing BACKWARD over the head (it could never cross a vertical cut) with the left hand 19 cm
off the handle. Now: uke-high (roof block, the hands up on the left, the blade across the whole head), uke-left,
uke-right, uke-low; moves parry-high, parry-left, parry-right, parry-low, and the attack gyaku-kesa.

| cut line | attacks | blocks (clash) | dodges (miss) |
|---|---|---|---|
| shomen (down the middle) | kiri-oroshi, lunge-shomen, nuki-uchi | parry-high | dodge-left, jump-back |
| kesa (his left neck) | kesa-giri | parry-left | dodge-left, low-dodge, jump-back |
| gyaku-kesa (his right neck) | gyaku-kesa | parry-right | dodge-left, low-dodge, jump-back |
| yoko (flank) | yoko-giri, spin-cut, nukitsuke | parry-left, parry-low | low-dodge, jump-back |
| kiri-age (rising) | rising-cut | parry-low | jump-back |
| tsuki (thrust) | tsuki, linear-drive | parry-left, parry-right | dodge-left, jump-back |

## The bench (film/src/fight-bench.py, 24 s, 11 phrases)
Measured 29 Nov: foot slide 0.00 m on both fighters, 0 hops (13 and 15 steps), validator clean. Clash geometry from the
plan: kesa / parry-left 0 cm at 78 % of the blade; kiri-oroshi / parry-high 8 cm at 80 %; gyaku-kesa / parry-right
0 cm at 59 %; rising-cut / parry-low 13 cm at 30 % (bodies 1.40 m: the closest); the bind 15 cm at 20 % (by the
guards); the thrust dodged with 43 cm to spare.

## Not done yet
- Kicks, shoulder charges, disarms, a fall to the ground, two-on-one: new moves first, then roles in fight.json.
- The camera is placed by the film generator from the plan (one cut per exchange). A camera director that reads the
  plan (who attacks, the contact, the line) belongs in engine/kuroko.js next.
- Late parries (a block that comes too late: the hit lands through it) and feints.
