# The paper puppet standard (Mark, 29 Nov 2026: "the same thing for everything we create")

One rule for every character we build, from Mark's decisions of 29 Nov ("make the face... the other side of the head
hollow like a doll... accessories cover the rest"; "the skeleton does most of the heavy work"; "for special
expressions, masks"; "the neck too big, the proportions don't match: create a system") and the rigging guide's
puppet practice (stop-motion armatures, bunraku and Noh heads, LAIKA replacement faces, Unreal's modular characters
following one leader pose).

## 1. The skeleton does the work
One shared skeleton (engine/figure.js, blender/character/modular_builder.py) carries every character; a film is keys on
it. Parts never move on their own: a rigid part follows ONE joint, a skinned part follows deform bones that the bake keys
every frame (Rig.key_bones), a cloth part hangs from a pinned edge. Blender replays exactly what the engine computed
(blender/bench/legs_match.py; the QA replay test: baked = direct within 0.1 mm).

## 2. Every body region = SHELL + JOINT COVER + ACCESSORIES
| layer | what | examples |
|---|---|---|
| shell | the simple, stiff paper form of the region, on its own joint; NOT detailed | head shell (the doll head), torso shell, upper-arm and forearm shells, thigh and shin shells, foot |
| joint cover | the piece that hides the meeting of two shells through the whole range of motion: a recessed, slightly darker inner layer with overlap | collar (neck), shoulder cap or sode, elbow fold, wrist cuff, obi (waist), knee fold, ankle cuff |
| accessories | the character: everything that makes him himself, layered on the shell's sockets | face mask, hair, kasa, hood, helmet, sleeves, vest, hakama, sandals, armour, weapons |
A seam the camera can see is a design decision, never an accident: if two shells meet, a cover sits between them.

## 3. Every part mounts on a SOCKET with an authored MOUNT
The rig owns the sockets (a joint + a local frame, with landmarks: the face socket's brow, temples and chin). Each part
variant carries its own mount frame in its mesh. `part_world = joint_world @ socket_local @ inverse(mesh_mount_local)`.
A bounding box is only a fallback for a quick test. Changing a part (a square face for an oval one, a boot for a
sandal) must not move the socket: the swap proof is landmarks within 0.5 mm.

## 3b. MAGNETS: how separate parts stay connected through any movement (Mark, 29 Nov: "like a magnet... no matter the movement, the algorithm still connects everything")
Parts never fly apart (each follows its joint); what fails is the SEAM when a joint bends: one side opens, the other cuts
in. Three kinds of magnet, all data on the part, all proven by the seam check (coverage + penetration, per side, baked):
| magnet | what it does | used for |
|---|---|---|
| SNAP | the part's mount frame locks to a socket (section 3) | face masks, sandals, helmets, hands, rigid armour |
| RIVET | the part rides the DEFORMED SURFACE of the part under it (a point or a ring on that surface), not only its bone, so it twists and bends with it | wrist and ankle cuffs on the forearm/shin shells, the collar on the neck, the obi on the waist, a bracer on a skinned sleeve |
| STITCH | the edge ring of a part is held to its neighbour's edge ring through the bend (the vertices of the two rings pulled together, the rest of each part free) | sleeve opening to the wrist cuff, hakama hem to the ankle wrap, neck sleeve to the collar |
What a magnet cannot close, a joint cover hides (section 2).
Built as data on the part (`ob['pc_magnets']`) in `blender/character/magnets.py`; every one is a Blender modifier on the
evaluated armature, so the bake and the replay need nothing extra. Proof: `blender/bench/magnets_test.py` (2 s test,
before/after, replay in a fresh process) and `blender/bench/magnets_stills.py` (part-colour stills).

## 4. The head is a doll head; expressions are masks
Head = the standard shell (a folded-paper dome with a recessed face socket and a neck sleeve; its back is a clean paper
shape, bare on a bald monk) + a FACE MASK on the socket + HEADWEAR (hair, hood, helmet, kasa, headband) that covers the
back and the seams. Expressions are not rigged: each face comes as a small set of masks (calm, fierce, focused, pain,
shock, at rest) swapped in ONE step on a cue (a key's `"face": "fierce"`), the swap hidden by a cut, a turn or a
blink of the hands when it should not be seen. Most characters stay faceless (the eyes glow).

## 5. Proportions are data, checked
Each character has a proportion canon in head units (docs/PROPORTIONS.md, library/proportions.json): head height and
width, neck width and length, shoulder width, torso and limb lengths, hand and foot size. Every shell, cover and
accessory is sized from the canon at its socket, not from its own model. tools/proportion_check.py fails a character
whose parts disagree with its canon (a neck wider than the jaw, a sleeve shorter than the arm, a foot bigger than
the canon's), and a canon outside human or chosen-style limits.

## 6. Proof for any new part or character (small test first)
1. The part alone, front / three-quarter / profile / back, neutral light (a clay pass shows real folds vs drawn marks).
2. On the body, the same views, and a part-colour pass.
3. A pose sweep through the poses that expose its seam (the rigging guide's table: head turn for a face, plant /
   heel roll / crouch for an ankle, overhead guard into a fast cut for a sleeve), baked and replayed, motion blur off.
4. The checks: validator, proportion check, seam check (per side: coverage + penetration), replay check.
Only then the character goes into a film.
