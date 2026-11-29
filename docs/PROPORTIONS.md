# Proportions: the canon every body part is sized from (Mark, 29 Nov 2026)

Mark: "the real body has to be proper: when somebody's neck is bigger than the rest of the body, the proportions
don't match, or something has to cover it. Create a system to fix those problems; research existing systems to do
the heavy work." This page is the research, the measurement set, and the rules. The standard it serves is
`docs/PUPPET-STANDARD.md` (section 5); the data is `library/proportions.json`; the check is `tools/proportion_check.py`.

## 1. What the existing systems do (and what we take)

| system | what it does | what we take |
|---|---|---|
| Classical figure canon, Loomis (*Figure Drawing for All It's Worth*; Proko's summary of the idealised 8-head figure) | Everything in HEAD HEIGHTS. 8 heads tall; shoulders about 2 1/3 heads wide, hips 1.5; head about 5 eyes wide; "unless the model is a bodybuilder the neck will not extend beyond the width of the head... the neck should be thinner, almost at the base angle of the jaw"; "every person has individual proportions" | The unit (H = stature / heads) and the neck-versus-jaw rule. Per-character canons, not one average. |
| Average figure (Richer) | 7.5 heads, shoulders about 2 heads | The `hero` canon is 7.5 heads. |
| Anime / action figure drawing | 7-8.5 heads, heroes 8+ with broad shoulders (up to ~3 heads), heads kept small | `slender` 8.0, `heavy` 7.0 with shoulders to 3.4 H. |
| Stop-motion puppet building (Advanced Art of Stop-Motion Animation, puppet chapters; LAIKA's Missing Link puppets, 106,000 printed replacement faces) | Figure sizes are measured in head units (7-8 for an adult, 2-3 for a child look); a large head over thin legs is top-heavy and cannot hold the pose; the face is a swappable piece sized to the head, never to its own model | A face or head part is SIZED FROM THE CANON, then swapped. Limits that catch a head too big for the body. I found no public LAIKA head-ratio sheet; that number set is ours. |
| MakeHuman / MPFB (MakeHuman community docs, "Measure" tab; MB-Lab measures file) | A body is one set of macro targets (gender, age, muscle, weight, height, proportions) plus MEASURE sliders: neck circumference and height, shoulder width, upper-arm circumference and length, forearm, hand, thigh, shin, foot, waist, chest. Anthropometric datasets (NIST anthrokids shoulder-and-arm measurements) fix the ranges | The measurement set below: the same regions, circumference replaced by width and depth (our parts are paper shells, measured by their silhouette). |
| Unreal modular characters (Leader Pose Component, Epic docs) | Head, torso, arms, legs are separate skeletal meshes that must match ONE skeleton; the leader plays the animation, the children follow; a child that does not match the leader's structure falls back to the reference pose | One skeleton already drives us (`modular_builder.Rig`). The lesson is the other half: the skeleton fixes joint positions and lengths, so every part's WIDTH is the only thing a part can get wrong. Lengths come from the rig; widths come from the canon. |

Sources read: Proko, "Human Proportions: Idealistic Figures" (Loomis) and "Average Figure" (Richer), proko.com; Loomis,
*Figure Drawing for All It's Worth* (1943) via archive.org; Epic Games, "Working with Modular Characters in Unreal
Engine" (dev.epicgames.com), forum threads on Leader Pose Component; the MakeHuman community docs ("Gender, Random,
Measure and Custom", static.makehumancommunity.org) and the MakeHuman Measure subtab write-up (howtomakehuman.blogspot.com);
MB-Lab docs, "Creation tools" and "measures file" (mb-lab-docs.readthedocs.io); NIST Anthrokids "Shoulder and Arm
Measurements" (math.nist.gov/~SRessler/anthrokids); Animation World Network, "The Advanced Art of Stop-Motion
Animation: Building Puppets" parts 1 and 2 and the Missing Link set visit (awn.com). Search summaries only for several
of these; the numbers below are therefore ours, set against the five characters (section 4), not copied.

## 2. The measurement set (what the tool measures, per character, in metres and head units)
Head unit **H = stature / canon.heads** (stature = top of the highest body part, feet on the floor).

| group | measure | how it is read |
|---|---|---|
| head | `head_h`, `head_w`, `jaw_w` | the face-slot part (the doll head, hair included): height; width over the eyes; width at the chin |
| neck | `neck_w`, `neck_len` | the neck column: widest slice; its height |
| trunk | `shoulder_w`, `chest_d`, `waist_w` | torso silhouette at the shoulder line (1.30-1.42 m), chest (depth, front to back), waist |
| arm | `upper_arm_w`, `wrist_w`, `hand_w` | sleeve at the upper arm; forearm shell at the wrist; the hand |
| leg | `thigh_w`, `ankle_w`, `foot_len`, `foot_w` | the leg part at mid thigh and above the ankle; the foot's smallest enclosing rectangle on the floor (a foot turned out is still a foot) |
| joints | overlap of neighbours | for neck|head, torso|neck, sleeve|forearm, forearm|hand, leg|foot: vertical overlap (>0 hidden by the cover, <0 a gap you can see through) |
Each measure has a range in H per canon (`units`). Relations the eye catches are checked on top (`rules`): neck / jaw,
neck / head, neck / shoulder, head / shoulder, wrist / upper arm, hand / wrist, foot / head, and the biggest gap at a joint.
A part that the character does not have (a robe has no thigh) is not judged.

## 3. The canons (library/proportions.json)
`hero` 7.5 heads | `slender` 8.0 | `heavy` 7.0 | `woman` 7.5 | `elder` 7.0 | `child` 5.5. A recipe names one
(`"canon": "heavy"`, optional `"canon_overrides": {"neck_w": [0.4, 0.6]}`); the default is `hero`. The skeleton is
shared, so a canon changes the allowed WIDTHS and the head's share of the stature, never a joint.

## 4. What the measure found (29 Nov, before the fix; the table is `output/proportions/before/table-before.md`)
The shared folded parts are one size for everybody (neck column 0.107 m, wrist 0.105, hand 0.063, torso box 0.43 m
across), while the generated heads and legs differ by 60%. So the mismatches go BOTH ways: Musashi's head is 0.374 m
wide on a 0.107 m neck (the neck is 29% of the head; the canon wants 30-60%); Kojiro's feet are 0.31 m long (1.39 H;
the canon allows 1.25); the monk's head is wider than his canon's shoulders ratio. Section 6 of the standard lists
the fix: size the part from the canon at its socket, and where a mismatch is a design choice, a joint cover hides it.

## 5. The fit (how a part is sized from the canon)
`blender/character/proportion_fit.py` runs inside `modular_builder.build` after the parts are placed and before they are
bound. For each region it compares the measure with the canon's target (the middle of its range, in H) and, when the
measure is outside the range, scales the MESH about its socket (never the object: the washi fibre stays world-size)
along the axes that region owns: the neck column and collar from the canon's neck width; the head from the canon's
head width and height; feet from the canon's foot length. A scale is capped (0.75-1.35) so a wrong canon cannot
wreck a part; what the cap cannot fix stays a FAIL for the validator. Design choices (a huge hair bun, a wide
sleeve) are kept by naming them in the recipe's `canon_overrides` and hiding the join with a cover.

## 6. Proof (29 Nov; stills in output/proportions/, not committed)
Failing measures per character, `python tools/proportion_check.py` run with the fit off (`--nofit 1`) and on:

| character (canon) | before | after |
|---|---|---|
| kojiro-ai2 (slender) | 2: foot_len 1.38 H, jaw | 0 |
| musashi-ai (heavy) | 7: head 1.62 H wide on a 0.107 m neck, head/shoulder 0.87 | 0 (two named design choices, see its `canon_note`) |
| ronin-ai (hero) | 0 | 0 (the fit changes nothing) |
| monk-ai (elder) | 1: head/shoulder | 0 |
| noblewoman-ai (woman) | 7: head, neck, wrist/upper arm, feet | 0 |
Validator after the fit: 174/174, 175/175, 174/174, 150/150, 129/129. Line-ups with the real generated bodies, front /
profile / back, before and after: `output/proportions/lineup-{before,after}-{0,90,180}.png` (`lineup.py --nofit` is the before).
The deliberately broken recipe (`--break neck=1.6`: the neck mesh 1.6x wider, fit off) fails: neck_w 0.75 H (limit 0.55),
neck/shoulder 0.39 (0.30), neck/jaw, plus the foot that was already long; exit code 1.

Honest limits: the shoulders and torso are the SKELETON's (0.43 m across for everybody), so the canons differ in head
share, neck, feet and limb widths, not in torso width; a `heavy` torso needs a skeleton option. The jaw is read from a
generated head with hair, so it is the least reliable measure. Musashi's flared head is squeezed to 0.6 across; the
real fix is a better head crop (faces worker).
