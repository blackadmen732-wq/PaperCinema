# Folded board parts: procedural, zero credits (29 Nov 2026)

Mark's boards show crisp folded paper: flat facets, sharp creases, layered sheets. The simple parts on them (sandals,
boots, leg wraps, shin and knee guards, bracers, bands and bows, skirts, hats, beads, tassel, pouch) are built in
Blender from **one base per kind of thing**, varied only by data. No Tripo credits.

| file | what |
|---|---|
| `blender/character/paper_parts.py` | the bases and the folding primitives (`Fold`: faceted loft, rope, ribbon, slab; vertices nudged, quads split on a random diagonal, flat shading) |
| `library/paper-parts.json` | one entry per part: `base`, `slot`, `sockets`, `bone`, `bind`, `params`, `palette` (role -> sheet or `[sheet, [r,g,b]]`) |
| `library/character-recipes/*-fold.json` | the parts fitted on the real generated bodies (`kojiro-ai2-fold`, `monk-ai-fold`, `ronin-ai-fold`, `musashi-ai-fold`, `noblewoman-ai-fold`) |
| `blender/character/fold_compare.py`, `tools/fold_sheet.py` | the part alone and on a body, same lens; the sheet board crop / alone / on body |

## Bases
| base | makes | varied by (params) |
|---|---|---|
| `sandal` | tabi-zori, waraji, geta | `sole` flat/straw/teeth, `layers`, `tooth_h`, `sock`, `thong` rope/arch, `laces`, `rim` |
| `boot` | tabi boot (shaft rides the shin bone, foot rides foot+toe) | `shaft`, `straps`, `foot_size` |
| `wrap` | leg wrap, shin guard, bracers, forearm wrap, layered bracer | `r_top/r_bot`, `sides`, `flute`, `ragged`, `spiral`, `bands` (+bow), `lacing`, `overlay`, `knot` |
| `guard` | knee guard (kite shield, ridge, strap + buckle) | `width`, `height`, `dome`, `bend`, `limb_r` |
| `band` | obi + knot, big bow, collar, bandana, collar-band-tassel | `rx/ry/h`, `layers`, `open`+`lapel`, `drape`, `frill`, `knot` knot/bow, `tassel` |
| `skirt` | wrap hakama, pleated, ragged, kusazuri plates | `kind`, `rx/ry_top/bot`, `flute`, `ragged`, `patch`, `rows` |
| `hat` | kasa, woven kasa, jingasa | `kind` cone/dome, `radius`, `rib`, `weave`, `tiers`, `cord`, `crest` |
| `beads`, `tassel`, `pouch` | prayer beads, knot tassel, pouch | `count`, `radius`, `sz`, `w/d/h` |

A recipe names a part like any other (`{"part": "sandal_waraji"}`); per-body fit goes in the recipe entry's `params`
(`dx`, `dy` shift the part on the body, `r_top`, `limb_r`, ...). Feet replace the foot slot; leg/arm pieces, skirts and hats are
slot `armor`/`hat` and keyed by name; skirts are skinned like the hakama top (`bind.bones: hips, lthigh, rthigh`).
An object may set `ob['pc_bone']` to ride another bone than its part's (the boot shaft on the shin).

## Look checks
```bash
B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
$B -b -P blender/character/fold_compare.py -- --parts sandal_waraji,boot_tabi --alone-only --out output/fold
$B -b -P blender/character/fold_compare.py -- --recipe library/character-recipes/ronin-ai-fold.json --no-alone --out output/fold
python3 tools/fold_sheet.py --rows sandal_waraji:single-c__waraji:monk-ai-fold ... --out output/boards/compare-fold.png
```
Lessons: a Solidify with *even offset* blows needle triangles (ribbon tips, knots) into long spikes: `Fold.done` turns it off.
Bands on a limb must face outward (`orient_out`) or they render dark. A chord between ribbon points sinks inside a round tube: use
at least 3 points per tube side.
