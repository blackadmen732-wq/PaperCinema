# JOBS: the open work, written so ANY AI agent can take it (Claude, Codex, Gemini, a person)

Mark, 29 Nov 2026: "make it automatic every time we hit the limit; prioritize what is important to finish the full
engine to make videos properly, with any other AI model". The main Claude session is the chief (it decides, reviews,
merges); when it or its workers are stopped by a usage limit, any other agent can take a job from this file.

## How to take a job
1. Read `AGENTS.md`, `docs/PUPPET-STANDARD.md` (the rule every character part follows) and this file.
2. Take the FIRST job below whose state is `open` (or the one you were given). Write your name or session in its
   `owner` field in your first commit.
3. `git fetch origin && git checkout -B agent/<job id> origin/claude/first-episode`; push only to that branch, often.
4. Rules that do not bend: the repo is PUBLIC (no tokens, no rendered frames, no Mark images, no third-party files
   whose licence forbids redistribution); NO box figure in any result (every look check is a Blender render with the
   real generated bodies); no claim without proof (the command, its numbers, the stills or frames you looked at);
   no money (ask the chief); no model names in commits.
5. Done = the job's `done when` is met and proven, `python3 tools/check_all.py` passes, the validators of the
   recipes you touched pass (`blender/character/part_validator.py`). Write the proof in your last commit message and
   tell the chief (session_013EhkTQcjEBVqKyH2mvM6s2) or Mark; the chief merges into `claude/first-episode`.
6. Private inputs (Mark's boards and reviews) live in the Supabase library (`python3 tools/library.py ls boards/`);
   the library token is in `~/.pc-library-token` on machines that have it; ask the chief, never commit it.

## Priority: the critical path to a good video
P1 characters that look good -> P2 movement and fights that read -> P3 camera -> P4 world -> P5 render speed and the
episode pipeline. A job higher in this list beats one lower down.

## The jobs
| id | P | job | done when | state / owner |
|---|---|---|---|---|
| J1 | P1 | **Modular game character** (`docs/GAME-STANDARD.md`): a base body as ONE skinned low-poly mesh with a UV atlas in our paper sheets and a normal map that carries folds, creases and stitches (baked from a detailed version); the doll head with masks; the board parts on sockets with magnets; our skeleton mapped to a standard humanoid (`library/humanoid-bonemap.json`) | the Ronin built this way, side by side with today's Ronin (front, back, 3/4, face and hands close), driven by a retargeted library clip and by `film/fight-bench.json`, rendered and watched | running: session_013EhkTTNS66GCHdFwXsHWwa (agent/game-standard) |
| J2 | P2 | **Library animations**: the retarget bridge through the existing motion import (`tools/mocap.py`) for commercially usable libraries (CC0 Quaternius, CMU, CC BY 100STYLE); files from GitHub mirrors when the hosts are blocked | 3 clips (a walk, a sword swing, a fall) in a test film: footslide 0, 0 hops, gait in range, `motion_check` PASS, `legs_match` PASS | running with J1 |
| J3 | P3 | **Fight camera fixes** (the duel `film/anime-duel.json`): opening too wide for 9:16; a pine branch across the lens (f222-225); close-ups for the stillness before the dash; a camera ROTATION spike at f780-782 inside shot B20; the loser's fall cut off; a face-visibility rule (the raised arm hides up to 75% of the face) | each fixed and shown on one Blender check frame, then the duel re-rendered and watched frame by frame | chief, 30 Nov: the fixes are in and measured (00d497a, 612efd0, ede31a3, fe4923e, cee63bd, 88980c9, 0a92b56): the opening, grass and props out of the lens (minY 0.55, guard on), camera moves in body time (the f780 spike), eye close-ups on the RENDERED eye line (recipe landmarks.eyes; the Blender camera lift per shot), focus on the shot's subject (over-the-shoulder singles were soft), the face guard and the hands-in-frame size (B16 hands out 29 -> 4 of 38 frames), the get-up as a single (19-55% of the frame height, was ~15%), the fall kept in frame. Found on the way: the two-hand grip lost in Blender (88a257e) and grip windows over one-handed poses (b4c1d4c). The duel re-rendered; the changed shots re-rendering. LEFT: a kesa wind-up hides the face behind the raised left arm from every angle on our side of the line (B4): needs a re-staged wind-up or tied-back sleeves (tasuki) |
| J4 | P1 | **Hakama as a divided skirt**: two wide legs each weighted to its own thigh and shin, the waist band and back board as the hip cover, the front pleats as a short rigid apron | `tools/cloth_qa.py`: thigh/shin depth under 3 cm, fewer than 5% of frames over 1 cm; `body_sweep.py --poses extreme`: 0 edges past 2x | running: session_013EhkTQU26hNJXRYpiBc9BX (agent/fabric) |
| J5 | P1 | **Forearm inside the sleeve**: the forearm shell crosses the Ronin's generated sleeve (585 triangle pairs, 0.285 m below the elbow, on main: not a regression); notch the wrist cuff for the wrist extremes. ALSO (30 Nov): ronin-reference fails ONE validator check, joint_gap sleeve_upper-forearm at neutral, 5.0 cm (limit 4), 690/691, and every recipe that extends it inherits it (merchant 670/671); the proportion fit narrows the forearm and hand to x0.600 | `blender/bench/hand_arm_bench.py`: 0 forearm/sleeve pairs on the five recipes through the whole arm sequence; ronin-reference 691/691 | running: session_013EhkTQWzhex5eQgCdXTJxu (agent/hands) |
| J6 | P1 | **Magnets**: the one mount format for every part type (`docs/PUPPET-STANDARD.md` 3); the stitch stretch (edge ratio <= 1.3); collar, obi and ankle magnets; a `magnets` key in recipes | `blender/bench/seam_check.py`: hero ankle L (35.3 mm), target knee R (24.7 mm), hero ankle R (22.8 mm) under 5 mm | running: session_013EhkTQdTdYQgsoWGXA86VG (agent/magnets) |
| J7 | P1 | **Doll head finish**: `pose.face` in the film path (masks swap in real films); hair and a hood with a cowl from Mark's boards; ears; the angular amber-eyed face | a 3 s film rendered with two mask swaps; three characters front/3/4/profile/back | running: session_013EhkTS3GsqN2WwSxLcVX5k (agent/faces) |
| J8 | P1 | **Body types in the skeleton**: shoulder width, chest depth, torso and limb lengths as data from the canon (`library/proportions.json`) in BOTH the engine and Blender | five body types in a line-up; footslide, gait_check, legs_match, check_all green | running: session_013EhkTP6vphN93qQXuxCdAp (agent/proportions) |
| J9 | P1 | **Board parts sized and covered**: the 14 Tripo parts and 25 folded parts sized from the canon, mounted with the mount format, the ankle cuff as a joint cover, a pose sweep | seam check and validators on `ronin-ai-board`, `samurai-ai-board`, `*-fold` | open (paused this window). Related, merged 30 Nov (7db9d46): per-part retexture (`sheet`, `color`, `pattern` on a recipe entry) and eight data-only characters over ronin-reference (a background cast: one body recoloured, not new silhouettes) |
| J10 | P2 | **Acting for dialogue**: listening, speaking, reacting built on the gesture library (`library/moves.json` gestures, `film/gestures-gallery.json`) | a 10 s two-person dialogue film rendered and watched | open |
| J11 | P3 | **Seam and rig QA everywhere**: `check_all.py --rig` on all characters and new recipes; face-swap tolerance; grips; planted-foot drift in Blender | one ranked seam table; the checks baselined | open |
| J12 | P4 | **World in films**: the wind read by flags, petals, rain and sea in films; rain drop size cap; a 3 s rain village film | rendered and watched | open |
| J13 | P4 | **Sets for fights**: bamboo forest, mountain pass, castle courtyard at night, a village street in rain; 3 cameras each | stills looked at | open |
| J14 | P5 | **Render speed**: a rented GPU for the 1080x1920 finals (needs Mark's yes: a new paid service) | a 30-frame test with its measured cost | waiting for Mark |
| J15 | P1 | **More Tripo parts** (layered sleeve, vest, hands from Mark's board): 15 credits left | needs a Tripo top-up from Mark | waiting for Mark |
