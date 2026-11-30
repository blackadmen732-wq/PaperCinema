# Character look V2 — what changed on 30 Nov, measured

Mark asked for "a better character, a better looking one" by the time he came back. An independent
review the same day rated the character in a film frame **3 / 10** (design 4.5, material 3,
lighting 3). This page is what was done about it, with the before and after for every claim.

**One target was chosen and everything was shaped against it:** the hero crop of Mark's character
board (`research/look-board-character.webp`), low-key — a wide triangle of folded sheets under a
kasa pitched over the face, a red obi, light only inside the paper. The origami photo
(`research/ref-origami-samurai-standing.jpg`) was used for one thing: where the warm light sits.

*(Picture not in the repository: the same film frame before and after. This repo is public, so rendered frames are kept out of it; re-make it with `bash tools/look_promise.sh`.)*

Frame 110 of `film/sword-mocap.json`, the same timeline in all three. Left: the look at `468c1e1`
(rendered with that commit's `film_modular.py`, so it also has the old, wider framing; the framing
fix belongs to the motion work, not to this page). Middle: the film's default cast now. Right: `--cast hero=ronin-reference`.

## The luma table (the look target: 1% < 10, median ~50, 95% > 195)

Whole frame, PIL, 0–255. `python3 tools/look_check.py <dir> --frame <png>` prints these.

| frame | 1% | median | 95% | |
|---|---|---|---|---|
| target board, character (`docs/LOOK-TARGET.md`) | 2 | 49 | 199 | |
| **before** — frame 60, default path, old motion | 2 | 3 | 33 | two dim figures in a void |
| **before** — frame 110, old look, new motion | 2 | 3 | 50 | same |
| **after** — frame 110, default cast (kojiro, musashi) | 0 | 53 | 200 | meets all three |
| **after** — frame 110, `--cast hero=ronin-reference` | 0 | 55 | 202 | meets all three |
| after — frame 150, ronin | 0 | 54 | 196 | meets all three |
| after — frame 30, over the hero's shoulder | 0 | 50 | 176 | 95% short: the hero's dark back fills the frame |

The median and the black point meet the target on every frame measured. The 95% point meets it on
the frames where a lit figure faces the lens, and falls short (176) on the
over-the-shoulder shot. That is a real shortfall, not rounding: a frame needs 5% of its pixels above
195, and when the nearest figure has its back to us there is not enough lit paper in shot. A warm
practical in frame (a lantern on a set) is the fix, and that is a set's job, not the character's.

## The character, measured (`tools/look_check.py`, four views, rendered — not grepped)

*(Picture not in the repository: the ronin turnaround before and after. This repo is public, so rendered frames are kept out of it; re-make it with `bash tools/look_promise.sh`.)*

| measure | before | after | what it means |
|---|---|---|---|
| faces | 654 | **1432** | folds are geometry now (`crease_fold`), 2.2×. The review asked for 3–5×: see "still weak" |
| fold attribute pinned at 0 or 1 | 75.4% | **0.3%** | it was a two-value mask; it is a gradient |
| hem width / height, front | 0.355 | **0.448** | the column became a triangle |
| sleeve width / height | 0.459 | **0.531** | |
| saturated red, share of figure | 0 | **0.5%** | obi, sash, cords — the only saturated colour |
| brightest pixels are in the head | 0.0 | **1.0** | the eye slits are the brightest thing on the figure |
| area brighter than 200 when lit | 1.8% | 2.8% | small either way; now it is the sleeve mouths, not the face |
| tonal edges inside the figure | 0.059 | 0.054 | **did not move**, so it is reported and not gated |

## What was wrong, and what was changed

**Light.** The mask, neck, hands and tassels carried `glow=True` and the outer sheets carried
`lit()`, so the face was a self-lit peach box and the sleeves glowed pink. All removed. In their
place `ctx.add(lining=…)` puts the lantern light on the **inside surface only** (solidify's second
surface gets its own material), so a sleeve mouth and the underside of a hem are warm while the
outside of the same sheet is cool shaded paper. The eye slits sat on the forehead, level with the
brim, which is why no camera saw them; they are at eye height and bigger. The kasa is pitched 13°
forward and rides on a pad. Translucency was cut (0.32 → 0.12 on the body sheet): a rim light behind
the figure came straight through the robe and the whole back glowed.

**The frame.** `blender/character/look.py`, used by `film_modular.py` by default:
`stage()` — a band of cool mist at the horizon and a dark floor fading into it, so there is
something to stand out from, and one moon (a sun lamp: a direction, not a place);
`rims()` — a warm rim (crimson for a demonic actor), a cool rim and a low cool fill on every
actor, on a pivot that follows the actor and stays turned away from the camera, so they are a rim in
every shot; `grade()` — bloom, vignette, and a black point and white point in display space. With a
`--set`, the set still lights the world; the rims and the grade are added.

**Sword.** `blender/character/katana.py`: a ridge (shinogi), a curve, a real point, an octagonal
guard, a wrapped grip, and an edge bevel that emits a little (amber, or crimson for a demon) so the
blade reads against a dark frame. The metallic slab reflected nothing and read as a dark stick.
When the sword is drawn the hilt is no longer also on the hip (`katana_sheathed` `drawn`), and the
hands are `hand_fist`, a closed fist built round the engine's own grip axis.

**Shape.** `crease_fold()` cuts a sheet along parallel lines and zig-zags it between them — flat
facets stay flat, creases are straight, and two crossing directions give the diamonds of a folded
sheet. On the kimono sheets, both sleeve tiers, the hakama and the apron. New part `kataginu`, a
shoulder yoke with a pointed back panel. Wider hem and sleeve bags, a red obi with a sash, red
sageo cord on the scabbard.

**Material.** A scanned sheet of paper (ambientCG Paper 001, CC0, `assets/paper/`) through
`_ph_triplanar()`, looked up on the vertex's **rest position** so the grain does not swim on cloth.
The fold attribute's hard clamp became a soft curve. Material seeds no longer use `hash()`, which
changed on every run and made two renders of one recipe differ.

*(Picture not in the repository: a close-up of the hero. This repo is public, so rendered frames are kept out of it; re-make it with `bash tools/look_promise.sh`.)*

**Identity.** `library/characters/kojiro.json` and `musashi.json` now reach the Blender character
through `library/character-recipes/kojiro.json` and `musashi.json` (a recipe's `paper` block can
carry a colour). Musashi was mapped to `armoured-warrior`, which read as a robot; his own file says
slate robe, brown hakama, white headband, no armour, and that is what he is now.

*(Picture not in the repository: the Musashi turnaround. This repo is public, so rendered frames are kept out of it; re-make it with `bash tools/look_promise.sh`.)*

**One decision is Mark's to confirm.** `kojiro.json` says `"kasa": false`. The look target puts the
kasa on the hero, so the kojiro recipe **keeps the kasa**. To follow the character file instead, add
`"drop": ["hat"]` to `library/character-recipes/kojiro.json`. Kojiro's red haori is worn as the
shoulder yoke and his hakama is the file's dark red; the cream-and-red-obi figure of the board is
`ronin-reference` (`--cast hero=ronin-reference`).

## Rounds

Ten rounds, each rendered and looked at; sheets are in the scratch folder listed in the report.

| round | change | result |
|---|---|---|
| r01 | creases, linings, no sheet glow, red obi, yoke, pitched kasa | hem 0.355 → 0.456; eyes still not seen |
| f01 | stage + rims + grade in the film path | frame median 3 → 125: far too bright |
| r02 | eyes to eye height and larger; denser creases | eyes_brightest 0 → 1.0 |
| f02/f03 | stage darker; rims 260 W → 120 W; inner lamps halved | median 41–49, 95% 150–173; kasa no longer blown |
| f04 | kojiro and musashi recipes | musashi came out tan: the sheet's warm translucent colour |
| f05 | translucency cut; a re-coloured sheet transmits its own colour; white point | 0 / 46 / 195 |
| r03 | kimono core un-lit (it showed as an orange panel on the back) | back is paper again |
| r04 | `even=False` solidify on creased sheets | a 25 cm spike at the hip gone |
| f06 | low cool fill from the camera side | an over-the-shoulder back is a shape, not a hole |
| final | 720×1280, 128 samples | table above |

Kept: f06 / r04. It is the best by eye and it is the only round that passes every gate.

## The gate

`part_validator.py` exits 0 on all four recipes after the rebuild: `ronin-reference` 496 / 496,
`kojiro` 480 / 480, `musashi` 440 / 440, `armoured-warrior` 902 / 902. (Mid-way it failed
`ronin-reference` 488 / 489: the lifted, pitched kasa floated clear of the head. The hat now sits on
a pad.) `node tools/promises.mjs`: 12 stated, 0 owed, none broken.

## Still weak

- **Face count is 2.2×, not the 3–5× asked for.** Creases are cut only where they are, so they add
  rows, not grids. The folds read; a close-up would want more on the chest and the hakama.
- **The paper scan shows on the hakama and in a close-up, not at film distance.** At 60% of a
  1280 px frame one pixel is 2 mm. Cut-edge thickness is the solidify rim only; no deckle.
- **The forearms are plain five-sided tubes** and the fist is a hexagon with a thumb. Fine at film
  size, crude in a close-up.
- **The left hand** is a fist wherever the motion puts it; whether it is on the handle is the
  motion's doing.
- **`armoured-warrior` was not rebuilt** as a samurai (kabuto, sode, kusazuri). It is no longer in
  any film (musashi has his own recipe) and still reads as stacked rectangles.
- **No Tripo generation was made.** The 15 credits are untouched.

## Reproduce

```bash
B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
bash tools/look_promise.sh                       # the promise's own check: renders, measures, ~2 min
$B -b -P blender/check_look.py -- --recipe library/character-recipes/ronin-reference.json --out output/look/ronin
python3 tools/look_check.py output/look/ronin --gate --sheet output/look/ronin-sheet.png
node tools/timeline.mjs film/sword-mocap.json
$B -b -P blender/film_modular.py -- --film sword-mocap --frames 110-110 --res 720x1280 --quality final \
   --cast hero=ronin-reference --out output/look/hero
# old look for a comparison: --light cinematic --no-rims --old-post --box-sword
```
