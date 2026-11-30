# HANDOFF: continue PaperCinema from here (30 Nov 2026, 14:30 UTC)

Written by the chief session (session_013EhkTQcjEBVqKyH2mvM6s2) for another chat to pick the work up.

## Where everything is
- Repo https://github.com/blackadmen732-wq/PaperCinema, branch **`claude/first-episode`** (all work is here, pushed).
  The GitHub default branch is stale (`claude/relaxed-dirac-m3lm7k`): always check out `claude/first-episode`.
- Read in this order: `AGENTS.md` (map, commands, rules) -> `docs/JOBS.md` (every open job: what, "done when", state,
  owner, numbers) -> `docs/PUPPET-STANDARD.md` (how a character is built) -> `docs/AUTOPILOT.md` (the log, newest first).
- Latest videos (NOT in git; Mark's private Supabase library, bucket pc-library):
  - `renders/2026-11-30/anime-duel-v3.mp4`: the anime duel, 31.6 s, 270x480 preview
  - `renders/2026-11-30/face-masks-v1.mp4`: the expression masks (calm, fierce, pain); Mark REJECTED this face
  - get one: `python3 tools/library.py get renders/2026-11-30/anime-duel-v3.mp4 duel.mp4` (needs the library token:
    ask Mark for it through the secure form; never in chat, never in the repo)

## What works (measured)
- Fights as data: `engine/fight.js`, `docs/FIGHT.md`, `docs/ANIME-FIGHTS.md`; the duel is `film/src/anime-duel.py` -> `film/anime-duel.json`.
- Engine = Blender: every joint 0.00 cm, hands and feet 0.00 deg (`blender/bench/rig_match.py`, in `check_all --legs`).
  The two-hand grip used to be lost in Blender (fixed 88a257e); one-handed poses free the left hand (b4c1d4c).
- Camera (`docs/CAMERA.md`): the fight director; a face guard and a hands-in-frame size for close shots; focus on the
  shot's subject; eye close-ups aimed at the recipe's eye landmark (`landmarks.eyes`); the lens at least 0.55 m up;
  Blender lifts the camera with the terrain under the shot's own subject.
- Face masks swap in real films (the `face` channel); hair, hoods, ears on the doll head.
- Checks: `python3 tools/check_all.py` PASS (38 films). `check_all.py --rig` is RED on purpose: the shoulder seams
  (J6). Validators: ronin-reference 691/691, kojiro-ai2 430/430, musashi-ai 431/431, the doll recipes all pass.

## Open, most important first (numbers and "done when" in docs/JOBS.md)
1. **J7 the face**: Mark is not satisfied ("we can do much better"). Decided: a WRAP mask (brow to chin, round to the
   ears, under the jaw; done as a plate) with the generated head's sculpt and paint sampled onto it, expressions as
   SHAPE KEYS with the seam pinned. Bar: side by side with the duel's generated face (Musashi's eye close-up,
   f68-112), same light and camera. Owner: faces worker.
2. **J6 the shoulder seams**: the real two-hand grip opens them (Musashi's left shoulder 24.8 mm see-through on a
   fresh fight bench). Stitch magnets on the AI sleeves, work in progress, not merged (interim numbers in J6). Owner: magnets.
3. **Tied-back sleeves (tasuki)**: an opt-in test on Musashi and Kojiro to clear the face in the kesa wind-up (duel
   B4, f138-178); Mark decides the default after the before/after. Owner: fabric.
4. **J2 the library walk**: CMU clips import (`tools/mocap_bvh.py`); the walk's gait is out of range (footprints
   0.8-0.99 m apart for 0.90 m legs: the hips drop to reach them), an ease-out needed at the clip end. Owner: game-standard.
5. **J1 the modular game character**: the base body exists (`blender/character/base_body.py`); the hakama goes back on
   over it. Owner: game-standard, after J2.
6. Known limit: in the duel's B4 the raised left arm hides Musashi's face from every angle on our side of the line.
- Waiting for Mark: a rented GPU (RunPod) for the 1080x1920 final (yes/no); the tasuki as default (after the test);
  the approval prompts of the workers' messages (two workers wait on one now).

## The workers (cloud sessions; each pushes to its own agent/* branch, the chief merges after checking)
| worker | session | branch | job | state 30 Nov 14:20 |
|---|---|---|---|---|
| faces | session_013EhkTS3GsqN2WwSxLcVX5k | agent/faces | J7 the wrap mask (above) | working |
| magnets | session_013EhkTQdTdYQgsoWGXA86VG | agent/magnets | J6 shoulders, then knees and ankles | blocked: a Send Message approval |
| fabric | session_013EhkTQU26hNJXRYpiBc9BX | agent/fabric | the tasuki test | blocked: a Send Message approval |
| game-standard | session_013EhkTTNS66GCHdFwXsHWwa | agent/game-standard | J2 then J1 | working |
The chief session's hourly check-in (scheduled task trig_01QcgNKUpaocbAmaQNmmaFZ4) merges them. If this other chat
becomes the chief, Mark stops that scheduled task first, so two sessions never merge the same branches.

## How (commands, from the repo root)
- B=/opt/blender-dl/blender-4.5.16-linux-x64/blender (the path in these cloud containers)
- `python3 tools/check_all.py` (+ `--rig` seams, `--legs` legs_match and rig_match)
- `$B -b -P blender/character/part_validator.py -- --recipe library/character-recipes/<name>.json`
- `$B -b --python-exit-code 1 -P blender/bench/rig_match.py -- --film <film>`
- render a preview: `RENDER_CHUNK=25 tools/film.sh film/<film>.json --set ganryujima-beach --workers 2 --skip-audit --res 270x480`
  (`--keep-frames` re-renders only missing frames: move the changed ones aside first)
- watch: never judge from one still; contact sheets of the mp4 at 4-10 fps, the changed shots zoomed

## Rules that do not bend
- The repo is PUBLIC: no tokens, no rendered frames, no photos of Mark's boards, no raw Tripo models.
- No box figure in any result: every look check is a Blender render of the real bodies.
- No claim without proof: the command and its numbers, or the frames looked at.
- Money: ask Mark (RunPod; Tripo top-ups, 15 credits left).
- Secrets (library token, render-farm passphrase, the Tripo key the proxy injects) never in the repo or a chat.
