# Classic Raid gallery

[Open the searchable 121-view gallery](index.html). All gallery images are actual Minecraft 1.21.1 captures, reduced to JPEG for storage. The 13 affected views use the final junction recheck; remaining views use the full final regression.

The classic Los Angeles mansion occupies 150 × 64 × 170 blocks at one block per metre, with Minecraft stairs, slabs and openings adapted for movement. [Artifacts and installation](../../docs/RAID.md) · [Research](../../docs/RAID_RESEARCH.md).

## Download

- [`raid.nbt`](download/raid.nbt): the qualified vanilla template (150 Ã— 64 Ã— 170, 496,949 block records, DataVersion 3955). SHA-256 `0fa952ae2439c03882a0d21e5d6b75d53e889688e536b4ea957297c867fdfb7f`.
- [`raid-datapack.zip`](download/raid-datapack.zip): the same template as a 1.21.1 datapack (`data/builds/structure/raid.nbt`). SHA-256 `14c4e5d0374240a40545c9d656a72f0e41aecd5bf5aafee9260959d8bcb86422`.
- [`raid.views.json`](download/raid.views.json): the 121-angle camera sidecar for `submit_structure` / `recapture_views`.

To use the datapack, drop the zip into `<instance>/saves/<world>/datapacks/`, run `/reload`, then `/place template builds:raid 0 64 0` in a clear area. `/tp @s 58.5 81 31.5 180 6` puts you at the garage spawn for that origin. Use `/place template` for a build this size; the structure block's size limit is too small for it.

## Four review passes

1. [Baseline](pass-1/review.md): measured scene layout and initial material conversion.
2. [Materials and cameras](pass-2/review.md): corrected floor, court and trim colors; improved camera placement and stairs.
3. [Movement and interiors](pass-3/review.md): connected routes, lighting and court details.
4. [Furniture and landings](pass-4/review.md): vanilla furnishings and stair junction refinement.

Each pass has seven contact sheets containing 121 views in its folder. [Final regression sheets](final-review/review-01.jpg) and [junction recheck](final-review/junction-recheck.jpg) document subsequent corrections. The initial fourth pass and first final regression each exposed a movement issue; both were corrected before exporting the qualified NBT.

Final verification: **56/56** native walking directions across 28 routes without jumping, and **29/29** clear, supported ground camera stations. [Machine-readable evidence](verification/verification.json). These are native collision/movement tests, not keyboard or multiplayer gameplay tests.

Reference textures and extracted source assets are not included in this gallery. The reference assets stay local; only Minecraft captures and the exported template are published.
