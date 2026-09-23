# Rust gallery

*Call of Duty: Modern Warfare 2* (2009), built in Minecraft 1.21.1 at one block per metre. **[Open the gallery](index.html)** to see all 85 in-game angles, filterable by name.

[![Overhead](final/overhead__survey.jpg)](index.html)

| | |
| --- | --- |
| [![Tower from the yard](hero/tower_from_yard.jpg)](hero/tower_from_yard.jpg) | [![Exhaust chute](hero/chute.jpg)](hero/chute.jpg) |
| The tower from the south-west yard | Exhaust chute up to the tower |
| [![View from the top](hero/view_from_top.jpg)](hero/view_from_top.jpg) | [![Derrick and pipeline](hero/derrick_pipeline.jpg)](hero/derrick_pipeline.jpg) |
| From the top of the tower (13 m) toward the derrick | Along the pipeline to the derrick corner |
| [![South-east aerial](hero/aerial_se.jpg)](hero/aerial_se.jpg) | |
| South-east aerial: tanks, sheds and the fence line | |

The hero frames were shot with the live camera (`camera_look_at`), and the gallery grid comes from the batch capture.

## Download

- [`rust.nbt`](download/rust.nbt): the clean structure template (62 × 34 × 60, 26,554 block records, DataVersion 3955, vanilla blocks only). SHA-256 `b8b69938a7ac7a65d9154ed47ee33eaacbbd0284dbcfb2619d2353f30515c0ed`.
- [`rust-datapack.zip`](download/rust-datapack.zip): the same template as a 1.21.1 datapack (`data/mw2/structure/rust.nbt`). SHA-256 `719a7020609619bbfa5c94d01c7901a30b58b00834690a356a9050951b46ea08`.

To use the datapack, drop the zip into `<instance>/saves/<world>/datapacks/` (not the instance-level `datapacks` folder), run `/reload`, then `/place template mw2:rust ~ ~ ~`. The template's first three layers are its sandstone base, so place it three blocks below the surface you want the yard on. Alternatively, put `rust.nbt` in `saves/<world>/generated/minecraft/structures/` and load it with a structure block.

## Verification

These are the results from [`scripts/verify_rust.py`](../../scripts/verify_rust.py); the full data is in [report.json](verification/report.json).

- **Boundary:** 2,637 standing positions are reachable from the south spawn, with **0 escapes** past the fence line, both with and without jumping. Here is the [reachability map](verification/reachability.png): colour shows the highest reachable surface, and green squares mark the areas that must be reachable.
- **Access:** ten areas the game makes accessible were each **walked by a native server player**: the tower top via the centre ladder, the ladder base, the chute landing, both middle-platform sides, the fuel tank platform, both ends of the pipeline, the connecting pipe and the derrick floor.
- **Review:** the contact sheets [1](verification/review-01.jpg), [2](verification/review-02.jpg), [3](verification/review-03.jpg), [4](verification/review-04.jpg) and [5](verification/review-05.jpg) show every capture.

See [docs/RUST.md](../../docs/RUST.md) for sources, construction and limitations. Only Minecraft screenshots are published here. The reference renders of the game scene stay local.
