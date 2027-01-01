# Last Glacial Maximum at 21 ka

In **Deep time**, the `000.021ma` event uses the reconstruction described below. The zoomed timelines have a separate [recent surface](RECENT_SURFACES.md) and [recent thematic maps](RECENT_MAPS.md) for the same date, using ETOPO and the dated ice reconstruction.

Click the displayed age and enter `21 ka` to jump to 21,000 years ago. Enter `0` to return to today. On Deep time, focus the slider at Today and press the left arrow once for the glacial maximum and again for 1 Ma. Playback runs continuously and can skip the exact 21 ka frame on coarser scales.

## Bering land bridge

In **Layers → Regional events → Browse events**, choose **Bering land bridge**. Compare **21 ka**, **11 ka** and **Today** from the same camera angle. For the fullest sequence, scrub **Surface** on **Last 100 ka** from 21 to 10 ka. Deep time has its own 21 ka reconstruction and no intermediate maps here. At 21 ka the [card](../data/regional-events.json) links to the Last Glacial Maximum article.

**When did the strait open?** The last connected surface in this sequence is 11.75 ka. The first separated shores appear on the 11.5 ka map. [Pico et al. (2020)](https://doi.org/10.1126/sciadv.aay2935) suggest a shallow connection around 13 ka, followed by deeper flooding around 11.5 ka. [Jakobsson et al. (2017)](https://cp.copernicus.org/articles/13/991/2017/) find evidence of Pacific water in Herald Canyon around 11 ka. The [recent maps](RECENT_MAPS.md) use a global sea-level curve and fixed bedrock. They illustrate the main flooding and cannot date the earliest tidal passage. The selected age can fall between reconstructions. At 11.5 ka on Last 100 ka, temperature and rainfall use the 12 ka coast and outline, then switch to the 11 ka pair on the next younger tick.

The [exporter](regional_footprints.py) starts with the connected shelf exposed at 21 ka and underwater today. It limits the illustration to the crossing. As the shelf floods, the inland edge includes a narrow strip of each mainland so the facing shores stay visible. The dated land mask determines the seaward edge and the split. Detached islands are omitted from the highlight. Both sides open the same card.

Run `py -3.14 texture_generator/regional_footprints.py --event bering` with the 8K land masks in `output/timeline/{0.021Ma,0Ma}` and `output/recent/surfaces/8192/` for Today and all 33 dates from 21 through 10 ka. The [distance masks](../textures/events/bering/) wrap across 180° longitude. Rendering and picking share the same mask across quality settings. The layer loads masks on demand and keeps up to three per site. [Tests](test_bering.py) check each outline against the shipped continent map and verify both sides of the strait.

## Rebuild locally

Use the generator's [working data and Python environment](README.md) and run these commands from the repository root.

```powershell
py -3.14 texture_generator/build_event.py
py -3.14 texture_generator/check_timeline.py --ages 0.021
py -3.14 texture_generator/review_topography.py --initial 0.021 --out texture_generator/output/maps/glacial-review.html
node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs
```

Open [glacial-review.html](output/maps/glacial-review.html) from File Explorer. The file embeds the medium quality maps. Select the same region and switch between 21 ka and today. Look for Beringia, the exposed North Sea shelf, the Sunda and Sahul shelves and the margins of the northern ice sheets.

The builder stages 8192 × 4096 masters, eight masks and a provenance record in `texture_generator/output/timeline/0.021Ma/`. It verifies the bake and writes 23 runtime files with suffix `_110` into the application's local texture folders. It does not publish to AWS. Use `--reuse` to validate and reuse existing surface output when refreshing the other maps. After changing inputs, settings, code affecting the surface or [painted overrides](overrides/README.md) in `texture_generator/overrides/0.021Ma/`, run the full builder again.

| Maps | Files | Widths |
| --- | ---: | --- |
| Surface diffuse and normal | 6 | 4K, 2K, 1K |
| Surface roughness | 3 | 2K, 1K, 1K |
| Topography, temperature and rainfall | 9 | 4K, 2K, 1K |
| Modern political borders | 3 | 4K, 2K, 1K |
| Continent picking IDs and outlines | 2 | 2K |

## Adding a dated reconstruction

The browser, builders and package validator read [frames.json](../data/frames.json) in increasing order of `ma` (millions of years before present). A positive, unique `index` identifies the private source bake. IDs 1, 110 and 2 produce the public suffixes `000ma`, `000.021ma` and `005ma`. Keep the separate recent `21000bp` map and outline for the zoomed timelines.

- A background frame participates in nearest-age selection. An `event` has its own exact stop and leaves the surrounding background selection intact. The optional `holdMs` setting adds a playback pause in milliseconds in both directions. Omit it for continuous playback.
- Match the event ID and age in [keyframes.json](../data/keyframes.json), use `snapRadius: 0` and add a summary and wiki entry. The glacial entry uses `climateOverride: true` to retain its gauge data during reprocessing and `staticAudio: false` for on-demand speech.
- `source` selects a reconstruction pipeline. The existing `paleodem` source requires matching working data. The `lgm` source is specific to 0.021 Ma. It assumes present-day plate positions (`plateMa: 0`) and copies modern political lines including coastlines from `borderSource: 1`. Picking IDs on exposed shelves extend from nearby modern land, preserving white unassigned regions. Continent outlines follow the new land mask.
- For a new age between two PaleoDEMs, use the [GPlates candidate builder](RECONSTRUCTION.md) before considering changes to the manifest. The local comparison uses a private schedule and leaves the application unchanged.

## What the included bake represents

The terrestrial and marine relief, surface and thematic maps use a shared terrain grid. The offline estimate starts with the 0 Ma PALEOMAP PaleoDEM and lowers sea level uniformly by 125 m. The broad outlines of major sheets come from bright areas of Christopher Scotese's PALEOMAP atlas Map 2a (`Map2a Last Glacial Maximum_001.jpg`), constrained by geography and shelf depth. The generator approximates ice surface heights with smooth domes. Local relative sea level, crustal rebound, ice thickness, inland lakes, sea ice and vegetation are uncertain. This is a visual approximation for exploring exposed shelves and major ice sheets.

The included [lgm_estimates.npz](lgm_estimates.npz) is adapted from M. Kageyama et al. (2021), *The PMIP4 Last Glacial Maximum experiments*, Climate of the Past 17, 1065–1089, [figures 2b and 6a](https://doi.org/10.5194/cp-17-1065-2021), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [digitize_lgm.py](digitize_lgm.py) takes full pages 8 and 12 of the publisher PDF rendered at 1164 × 1536 pixels. It estimates legend-bin midpoints, suppresses chart markings, smooths and rounds the results, and stores two 144 × 72 grids. The grids start at the 180°W edge with north at the top and cell centres spaced 2.5° apart. Chart boundaries, saturated colours and wide bins limit the precision.

- Temperature adds the estimated LGM minus preindustrial anomaly to the project's modern temperature field. The baselines differ. The area-weighted result of about 9.9 °C supplies the illustrative global gauge.
- Rainfall represents annual mean precipitation in mm/day including snow as water equivalent. Modern GPCP precipitation helps differentiate dry regions within the lowest colour bin.
- CO₂ uses the [PMIP4 experiment setting](https://pmip4.lsce.ipsl.fr/doku.php/exp_design:lgm) of 190 ppm. Oxygen is an illustrative near-modern 20.9%.

## Optional numerical inputs

Place inputs under `texture_generator/sources/lgm/` before rebuilding. The terrain and climate options are independent. Check the selected sources and input hashes in `bake.json`.

1. For terrain, supply the original [PMIP4 ICE-6G_C](https://pmip4.lsce.ipsl.fr/doku.php/data:ice_ice6g_c) file `I6_C.VM5a_10min.21.nc`. The loader checks its published MD5 (`9443668583800099ce9e865be90e4ad6`) and reads `Topo`, `sftlf` and `sftgif`. That surface already accounts for relative sea level and grounded ice. Floating shelves may appear icy on the surface and marine on the relief map. Credit [Argus et al. (2014)](https://doi.org/10.1093/gji/ggu140) and [Peltier et al. (2015)](https://doi.org/10.1002/2014JB011176) when using this model.
2. For climate, supply **both** `tas.nc` (variable `tas`, units `K`) and `pr.nc` (variable `pr`, units `kg m-2 s-1`). Use absolute LGM annual means, with complete 2D latitude × longitude grids, regular cell centres and increasing longitude without a repeated endpoint. Average monthly fields and regrid irregular inputs before import.

The supplied bake uses the offline estimates. The numerical reader has been tested with synthetic grids. Verify the actual model fields, coastlines and ice margins before release. Update gauge values, text and credits when changing datasets.
