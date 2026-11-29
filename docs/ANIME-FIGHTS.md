# How anime sword fights are built, and how we build them (29 Nov 2026)

Mark, 29 Nov: "the animation, the movement, the fighting style, the way anime works, crazy fighting styles, different
types of scenes based on anime research". This file is the research and the recipe book: each technique says what it is,
its timing in frames (30 fps unless noted), and which of OUR parts makes it, or which part is missing.

## Sources, and how far to trust them
Read (web search results, 29 Nov; the session's network did not allow fetching the pages themselves, so these are
search-result summaries of the pages, not full reads):
- Demon Slayer visual grammar breakdown (jbsiraudin.github.io/blog/demon-slayer-visual-grammar) and the Damon Billiot
  breakdown digest (recapio.com/digest/the-secret-behind-demon-slayer-s-animation-visuals-breakdown-by-damon-billiot):
  action drawn mostly on twos (12 drawings/s); a camera-shake layer at 24 fps over it; on every impact the camera is bumped
  in the direction of the strike; single high-contrast IMPACT FRAMES on contact; a neck slice shown as three similar cuts in
  quick succession (not a smooth rotation); rhythm "small impact, pause, bigger impact, pause"; light colour separates the
  fighters (blue sword, purple enemy, gold sparks). Confidence: medium (a fan breakdown, consistent with the others).
- Sword of the Stranger (Bones, 2007; director Masahiro Ando, key animation Yutaka Nakamura): the 2-minute-plus final
  fight "makes full use of its environment" and calls back to moves shown earlier in the film (a sword throw, a blade
  catch); reviewers praise "physicality" (animenewsnetwork.com reviews, dotandline.net "the greatest sword fight ever
  animated"). No frame counts were found. Confidence: high for "uses the environment and earlier set-ups", none for timing.
- Single-Stroke Battle / You Are Already Dead / Delayed Causality (tvtropes.org): two fighters charge, swipe as they pass
  each other, and after a beat one falls; the sword "click" of the sheath is often the moment the victim dies; "the
  enemy is left standing, a moment of confusion passes, then the cut is realised" (a speed-slice write-up). This is the
  dash-through cut. Confidence: high that the device exists and its order; the length of the beat is ours.
- Samurai Champloo (Watanabe, Manglobe): animated directly rather than cut for effect, a breakdance-influenced fighting
  style, duels placed in a setting (the bamboo forest); music gives the violence its own rhythm (animenation.net "Ask John",
  comicbook.com, cbr.com). Confidence: medium; style notes, not numbers.
- Ninja Scroll (Kawajiri, 1993): the Jubei v Mujuro duel praised for tension (animenation.net list). Rurouni Kenshin:
  Kenshin v Shishio, fast exchanges and named special attacks (watchmojo.com list). Confidence: low (rankings).
- Jujutsu Kaisen season 2 (MAPPA): "a lot of 3D direction and key animation"; constant camera and character movement
  (comicbook.com, sportskeeda.com). The Gojo v Toji fight is praised for pacing. Confidence: low for technique.
- Smears and impact frames in general: a smear is a drawing where the part is stretched along its path, brightest in the
  middle and fading at the ends like a motion-blur exposure (canmom.github.io/animation/smears); hit-stop is a short freeze
  of both fighters after contact, a convention from games; an impact frame is a single stylised frame (flash, burst of lines)
  at the contact (documentarytube.com explainer); lycoris recoil reviews (cbr.com): smear frames show the speed of a kick,
  with an anticipation pose first; a short hold before a big action makes it feel more explosive (alibaba.com how-to).
  Confidence: medium.

NOT found: any frame-by-frame count of Sword of the Stranger, Champloo or Ninja Scroll. Every frame number in the
tables below is therefore OURS (from the project's own measured moves and general animation practice), marked
"ours" in the confidence column of the table. Nothing here is claimed to be a measured anime frame count.

## The techniques

Legend. Parts we have: moves (`library/moves.json`), poses, `ease` (`snap`, `antic`, ...), `drag` (0 = every joint
arrives on the contact frame), `settle`, `cut`, hit-stop (`effects.hitStop` frames), `film.ramps` (slow motion),
camera beats (compose, `cut`, `whip`, `crash`, `dutch`, `shake`, `rack`, `breath`), impact frames (ink frame, flash, CA,
speed lines: tools/post_fx.py), smear ribbons (the engine's blade ribbon), paper fire (SHIMI / slash FX), clashes, binds.

| # | Technique | What it is | Timing (ours unless marked) | Our parts | Missing |
|---|---|---|---|---|---|
| 1 | Held stillness before a burst | Both fighters nearly motionless, wind and cloth moving, then one explodes. The longer the hold, the harder the burst. | hold 1.0-2.5 s (30-75 f); the last 0.25 s a key pose with `ease: antic`; the burst in 4-6 f | face-off phrase, `exchange.pause`, life layer breathing, wind; camera `locked` + slow push | a `still` phrase with a camera cut to the eyes and a cloth/ribbon gust on the beat (phrase `hold`, built in step 3) |
| 2 | Dash-through cut | They charge, pass each other, a beat of nothing, the loser falls (tropes: Single-Stroke Battle, Delayed Causality). | charge 0.35 s (10 f); contact on the pass; after the pass both keep going 0.8 m and stop back to back; hold 0.9-1.4 s (27-42 f); the sheath click or a blade flick; the fall begins on f 30-40 after the pass | needs: both root paths crossing, the swing as one move, a `stand-still` pose, finish/fall, ramp on the pass, camera whip | a `dash-through` phrase (positions cross: the compiler assumes the fighters face each other all the time). Build first |
| 3 | The flurry | Many cuts in under 2 s, mostly parried, spaced unevenly; cut away to sparks and feet. | 6-10 blows in 1.5-2.5 s (a blow every 7-12 f); each a 3-6 f swing; clash sparks every blow | moves, clashes, hit-stop (2-3 f), `rapid-thrusts`; camera cuts at 8-14 f; impact frames on 2 of 10 | a `flurry` phrase: a list of (attack, answer) pairs compiled tight, at a shared gap, with no set-up between them |
| 4 | Aerial leap cut | One fighter leaps over or at the other, cuts from the top, lands behind. | load 6 f, leap 14-18 f (0.5-0.6 s), apex held 3 f with a ramp, cut at the apex or on the way down, land 6 f | `jump-back` (leap arc), `airborne-guard` pose, `land-guard`, ramp, low camera | a forward leap move with a cut at the apex; the defender ducks or is passed over (a root path crossing, like the dash-through) |
| 5 | The spin attack | A full turn with the blade out: a wide ribbon, the defender ducks or is hit. | 360 deg in 10-14 f; the head leads 3 f; the ribbon is a full circle | `spin-cut` (known weak spot: absolute `ry`), smear ribbon | a `spin-follow` combining a parried cut then a spin; `ry` handling after the move |
| 6 | Clash freeze and sparks | At the contact the picture stops, sparks burst, the camera kicks. | hit-stop 3-5 f; an ink impact frame 1 f; flash 3 f; shake 6 f | engine hit-stop, `film.effects`, impact frames, `clashes`, sparks | none (tune the lengths) |
| 7 | Slow motion on the decisive hit | The last cut at 0.2-0.3 x speed so the audience sees where the blade goes, then back to speed. | in 0.04 s, hold 0.6-0.9 s screen time, out 0.25 s, rate 0.25; the ramp starts 2 f before the contact | `film.ramps` | none |
| 8 | Whip pans and speed lines | The camera swings away and arrives from the other side through a cut; lines streak the frame on fast moves. | whip 3-6 f through a cut; speed lines 4 f after a hit | `cameraMoves.whip`, `post_fx` speed lines | `whip` placed automatically on the fight's biggest cuts |
| 9 | Dutch angles and foreshortening | The horizon tilts on tension; a close wide lens makes a blade or fist tower over the lens. | dutch 5-9 deg held 0.4 s; fov 22-26 close for compression, 40+ near for foreshortening | `cameraMoves.dutch`, compose `roll`, `fov` | none |
| 10 | Knock-back and knock-down | The struck fighter flies back and hits the ground, then rolls or gets up. | knock-back 0.6-1.4 m in 8-10 f; fall to the ground 12-16 f; down-hold 0.5 s; get-up 1.0 s | `stagger-back`, `fall-back`, `get-up`, `fall-sit` pose | a `knock-down` phrase: fall with a slide, camera low, then the get-up by the loser as a phrase |
| 11 | Blade locks | Blades crossed, faces close, sparks and trembling, then a shove. | 1.2-2 s (36-60 f) | `bind` phrase | a camera close on the crossed blades (eyes shot) |
| 12 | Feints and late parries | A cut that is not delivered (or stops 20 cm short) draws the block; the real cut comes round. A block that arrives late: the hit lands through it. | feint: the first beat of a cut for 3-4 f then a reverse; late parry: the block 3-4 f after the contact | moves, `exchange`, hit result | `feint` and `late-parry` results in the phrase compiler |
| 13 | Disarm | The sword leaves a hand, spins away, lands in the ground. | contact at f0, the blade flies 0.4-0.8 s on a spin and sticks | props with a physics arc (SYSTEMS: props) | verify props can be thrown from a hand at an event time |
| 14 | Kick / shoulder charge | A non-sword blow: a foot to the body, a shoulder into the chest. | kick 10-14 f with a high knee; shoulder 8 f | legs (footlock plan), root paths | whether the leg system can lift a foot to a target: checked in step 3, written exactly |
| 15 | The environment cut in two | A post, a bamboo, a banner is cut and falls after a beat. | the cut lands; 0.6-1.0 s later the top slides off | props, impacts, SHIMI cut contract | a prop split by a cut plane (check what `paper_damage` does) |

## The five to build first
1. **Dash-through cut** (2) with a ramp on the pass and the delayed fall: the single strongest anime beat, needs the one
   missing compiler part (fighters passing through each other).
2. **Flurry** (3): a tight run of parried blows from data we already have.
3. **Late parry + feint** (12): they make an exchange read as a fight and need only result types.
4. **Knock-down + get-up** (10): moves exist, only the phrase is missing.
5. **Aerial leap cut** (4) and the **spin follow-up** (5): one new move each over existing poses; the leap needs the same
   crossing paths as the dash-through.
Disarm (13), kick (14) and the cut environment (15) after, if the parts allow.

## Staging rules taken from the sources (used by the fight camera)
- One side of the line between the fighters for the whole fight (the 180-degree rule); the camera in a vertical frame turns
  towards the line so both fit (measured 29 Nov: a side-on two-shot of fighters 2-3 m apart loses one of them in 9:16).
- Cut rhythm: small impact, pause, larger impact, pause (Demon Slayer): the exchange order of a phrase list.
- A hold before every burst, a slow-motion pass on the decisive cut, and a long quiet after it.
- Set the fight where something can happen to the setting.
