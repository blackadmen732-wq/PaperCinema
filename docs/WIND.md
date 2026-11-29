# WIND: one wind field every system reads

Mark, 28 Nov: "the environment, the world: everything consistent". A wind that moves the sleeves but not the pines,
the banners or the sea is three winds. This page says what reads the wind today, what does not, and the design that
makes it one. Code: `blender/world/wind.py` (pure python). Data: the `"wind"` block.

## 1. The data

```json
"wind": {"to": [0.15, -1.0], "strength": 3.2, "gust": 0.6, "seed": 2, "front": 7.0}
```
In FILM coordinates (x right, z toward the camera side, so Blender y = -z). `to` = the direction it blows, `strength`
in m/s^2 (the push on a cloth tip; 3 reads as a steady breeze), `gust` 0..1 how much of it comes in gusts, `seed`
phase, `front` m/s the speed gust fronts travel along `to` (default 7; 0 = the whole world gusts in step).
A film carries it (`film/ganryujima-ep1.json`); a set may carry a default of its own (`library/sets/<set>.json`
top-level `"wind"`); `build_set.py --wind-film film/x.json` takes a film's, `--no-wind` skips it.

## 2. What reads the wind today (29 Nov)

| System | File | Reads the wind? | How |
|---|---|---|---|
| Cloth springs (sleeves, hakama, sashes) | `blender/character/cloth_springs.py` `wind_at(t)` | YES | steady + 4.3 s / 1.7 s gusts + 5-9 Hz flutter + a side sway; `film_modular.py` hands it the film's `wind` (z flipped to Blender y). No position: every tip gets the same push |
| Kit `pine` (trunk + needle pads) | `blender/sets/kit.py` | NO (until now) | static meshes. 29 Nov: `wind.apply_pine_sway` keys them (section 4) |
| Kit `nobori` banners | `kit_village.py` | NO | the cloth is 8 rows with a random swing baked into the mesh at build (`sway` param): frozen, a flag that never flaps |
| `cherry` blossoms and petals | `kit.py` | NO | static; the falling petals are a `particles` system with its own `velocity` / `brownian`, not the film wind |
| `particles` (petals, embers, dust, snow, ash) | `kit.py` | NO | `velocity` and `brownian` are per piece constants; pre-rolled |
| `rain` | `kit.py` | NO | one fixed `angle` (8 deg) |
| Sea (Blender Ocean modifier) | `blender/world/build_world.py` | NO | `wave_direction` 70 deg, `wind_velocity` 5 hard-coded. The waves ignore the film wind, so a wind to -z over waves running at 70 deg disagrees |
| Fog / mist | `kit.py` `fog` | NO | static noise banks (they could scroll with the wind: `noise` coordinate offset) |
| Fire / embers (`pc-paper-fire`) | skill | NO | own drift |
| Thatch, noren curtains, shide streamers, rope (`shrine_hall`) | kit | NO | static |
| Hair and cloth of the character other than the springs | `blender/character/` | NO | |

## 3. The design: one function

`wind.wind_at(x, z, t, W=None)` returns the push (film x, film z) in m/s^2 at a ground point and a time in seconds.

- **Same function as the cloth.** At the origin it is exactly the formula in `cloth_springs.wind_at`, so cloth,
  pines and anything else breathe on the same gusts. (`cloth_springs.py` is not to be edited from here; when it
  next changes it should `from wind import wind_at` and pass its tip position, which only adds the front delay.)
- **Gusts travel.** Time is shifted by `-(p . to) / front`, so a gust reaches the back of the beach after the sleeves
  at the front. No new randomness; a pure function of (x, z, t, W): every re-render is identical, any frame can be
  rendered alone.
- **Each system turns the push into its own response**, never its own wind:

| System | Response to `wind_at` at its own position |
|---|---|
| Pine | damped spring on the lean (0.45 Hz trunk, 1.3 Hz needle pads on top), amplitude grows with height (done) |
| Nobori / noren / shide | rotate each cloth row about its row hinge; angle = push / gravity, lag per row (next) |
| Cherry, bamboo, grass | same spring, own frequency (bamboo 0.8 Hz) |
| Rain | slant `atan(push * k / fall speed)`: the streak `angle` is derived, not typed (next: step 3 uses it) |
| Particles | add `push` to the force field (`wind` force object in Blender, strength from `strength`) |
| Sea | `wave_direction` = bearing of `to`, `wind_velocity` from `strength` (two numbers on the Ocean modifier) |
| Fog | offset the noise coordinate by `to * strength * t * 0.05` so banks drift |
| Fire / embers | lean the flame by the push, embers drift with it |

- **Where the wind lives:** the film (`film.wind`) wins; a set's `"wind"` is the default for a still or a test.
  `build_set.py` applies it to what it built; a film that opens a built `.blend` (film_modular) must call
  `wind.apply_pine_sway(scene, film_wind)` again (the set's keys use the set's wind) once that step is added to
  `tools/film.sh`; until then a film gets sway only when its set was built with `--wind-film <film>`.

## 4. Pine sway (done)

`wind.apply_pine_sway(scene, W)` finds every kit `pine` (root empty with `kit == "pine"`, children `_trunk` and
`_needles`, origin at the base) and keys `rotation_quaternion` on both children for frames 1-240:
the trunk leans as a 0.45 Hz spring pushed by `wind_at` at the tree's own position, the needle object adds a
1.3 Hz spring on top (the pads whip, the trunk sways). Gain scales with `height / 7`; trunk lean is capped at 9 deg,
the pads add up to 4 deg. Pivot is the tree base. Test: section 5.

## 5. Test render

`output/world/wind-sheet.png` (not committed): the beach (`ganryujima-beach`, nine pines) built with the film wind
(`--wind-film film/ganryujima-ep1.json`), frames 1, 13, 25, ... 72 (3 s) from one camera, plus the lean-angle
numbers. Command:

```bash
B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
$B -b -t 4 -P blender/sets/build_set.py -- --set ganryujima-beach --wind-film film/ganryujima-ep1.json \
   --out output/world/wind.blend --quick
$B -b output/world/wind.blend -P tools/wind_sheet.py -- --cam CAM_reverse --frames 1,13,25,37,49,61,72
```
