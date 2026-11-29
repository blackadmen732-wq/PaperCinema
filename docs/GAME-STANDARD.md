# The game-character standard (research, 29 Nov 2026)

Mark showed a game character: a low-poly mesh, its UV atlas, a diffuse and a normal map, the face painted in the
texture. This file says how games build that, which animation libraries we may use commercially, and how they land on our one skeleton.
Sources are linked inline; anything not checked on the owner's own page is marked **unverified**.

## 1. The modular game-character pipeline (what games do)
| layer | what a game ships | our version (the chief's design, 29 Nov) |
|---|---|---|
| A base body | ONE skinned low-poly mesh, one UV atlas; colour in a diffuse map, small relief (folds, creases, stitches) in a **tangent-space normal map** baked from a high-poly sculpt; no seams on the body | one skinned body mesh, UV atlas, diffuse made of our paper sheets, normal map carrying paper folds and stitches |
| B head | a head mesh on the neck socket; faces are texture swaps or a second mesh | the doll head (`blender/character/doll_head.py`) with swappable face masks on its socket |
| C modular parts | armour, boots, sleeves, headwear are separate skinned or rigid meshes sharing the body's skeleton ("leader pose", Unreal's Modular Characters) | the board parts as pieces on sockets, held by magnets (`blender/character/magnets.py`) |
| D one skeleton | a standard humanoid, so any library animation retargets | our skeleton (`engine/figure.js`, `Rig` in `modular_builder.py`) mapped by name to Mixamo / Unreal / Rigify (section 3) |
Engines retarget by chain mapping, not by identical hierarchies: [Unreal IK Retargeter](https://dev.epicgames.com/documentation/en-us/unreal-engine/retargeting-bipeds-with-ik-rig-in-unreal-engine);
bone names that differ are matched by hand in the chain map. That is exactly what `library/humanoid-bonemap.json` is for us.

## 2. Animation libraries we may use commercially
Rule 6 of AGENTS.md: commercial-safe only; credit CC BY wherever the motion is used.
| source | what it holds | licence | skeleton | can this container fetch it? |
|---|---|---|---|---|
| [Quaternius Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) (v1, 120+ clips) | 8-direction locomotion, jog, sprint, push, crawl, swim, sit, death/fall | **CC0** ([OpenGameArt](https://opengameart.org/content/universal-animation-library)) | one "universal humanoid" rig; names **unverified** (reported as Unreal-mannequin-like) | **no**: quaternius.com, itch.io, opengameart.org return no connection from here |
| [Quaternius Universal Animation Library 2](https://quaternius.com/packs/universalanimationlibrary2.html) (Jan 2026, 130+ clips) | melee and armed combos, parkour, farming, fishing, zombie locomotion | **CC0**; the free "Standard" edition holds ~70% of the set, the paid "Source" edition adds the .blend ([itch.io](https://quaternius.itch.io/universal-animation-library-2)) | same family | no (same hosts) |
| [CMU Mocap Database](https://mocap.cs.cmu.edu/) | walks, runs, falls, sword subjects (subject 2 swordplay is already in `assets/mocap/cmu/`) | free for research; may be included in commercially-sold products, may NOT be resold even converted (verbatim in `docs/ANIMATION-SOURCES.md`); credit as courtesy | ASF/AMC, 120 fps | no, but 3 sword trials are committed |
| [100STYLE](https://ianxmason.github.io/100style) ([Zenodo](https://zenodo.org/record/8127870)) | 100 locomotion styles: forward/backward/sidestep walk and run, idles, transitions; 4M+ frames, one actor | **CC BY 4.0**, credit "The 100STYLE Dataset - Ian Mason" | BVH (the Zenodo licence field itself was not shown in the search result: **verify before shipping**) | no (zenodo.org blocked); the full zip is 16 GB, only a few BVH needed |
| [Mixamo](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html) | the biggest sword/fall/walk library | royalty-free incl. commercial with an Adobe ID; **files may not be redistributed** and may not train ML models (forum quotes of the FAQ, **verify**) | Mixamo humanoid (`mixamorig:Hips`...) | needs a login: NOT usable from here, and its raw files must stay out of this public repo |
| Not used | SMPL / AMASS / HumanML3D and models trained on them | non-commercial | | see `docs/ANIMATION-SOURCES.md` |
Consequence for this repo (public): no downloaded clip is committed unless its licence allows redistribution (CC0, CC BY with credit).
Quaternius (CC0) is the preferred first source; from this container it must be fetched by someone with access, dropped in `assets/mocap/<source>/`,
and recorded in `assets/mocap/CREDITS.md`. Until then the three test clips come from CMU subject 2 (already committed, already credited)
and from our own move library (`library/moves.json`).

## 3. The skeleton map (our joint <-> standard humanoid)
Our rig (`Rig._build_joints`): root, hips, torso, upper, neck, head, per side C(lavicle) S(houlder) E(lbow) T(wist) H(and),
thigh, shin, foot, toe; the hakama and sleeve joints are cloth, not body. Data: `library/humanoid-bonemap.json`.
| ours | Mixamo | Unreal mannequin | Rigify (deform) |
|---|---|---|---|
| root + hips | Hips | pelvis | spine (pelvis) |
| torso, upper | Spine, Spine1 (+Spine2 folded into upper) | spine_01..03 | spine.001-.003 |
| neck, head | Neck, Head | neck_01, head | neck, head |
| lC, lS, lE, lT, lH | LeftShoulder, LeftArm, LeftForeArm, (twist), LeftHand | clavicle_l, upperarm_l, lowerarm_l, (lowerarm_twist), hand_l | shoulder.L, upper_arm.L, forearm.L, hand.L |
| lthigh, lshin, lfoot, ltoe | LeftUpLeg, LeftLeg, LeftFoot, LeftToeBase | thigh_l, calf_l, foot_l, ball_l | thigh.L, shin.L, foot.L, toe.L |
Fingers are dropped (the hand is one folded piece, `gripHand()` in `figure.js`), as for CMU.

## 4. The retarget bridge (no second system)
The existing import already does: source rotations -> forward kinematics -> positions -> `tools/mocap.py solve()` -> our 30 channels -> `library/mocap/*.json`.
A standard-humanoid clip enters at the FK step with `humanoid-bonemap.json` instead of `mocap-bonemap.json`; everything after it is shared,
so footslide, gait and motion checks apply unchanged (`node tools/footslide.mjs`, `node tools/gait_check.mjs`, `python3 tools/motion_check.py`, `blender/bench/legs_match.py`).

## 5. Status of the job (this file is updated as steps finish)
1. Research: this file. 2. Bridge: pending. 3. Base body: pending.
Blocker found while researching: the container's network reaches raw.githubusercontent.com, PyPI and npm but not Quaternius, CMU, Zenodo, OpenGameArt or Mixamo.
