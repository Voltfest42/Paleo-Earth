# Recent Earth surface review

The [geography and climate reconstruction](RECENT.md) provides the inputs for 230 complete surfaces from today to 2.58 Ma. Verified exports use year-based names, separate from the main frame numbers.

## Temporal detail in the application

The selected age drives the text, events and gauges. The **Surface** map uses the closest sample available at that zoom level. A midpoint selects the older sample. When the dates differ, **Globe** shows the actual age of the image. Try entering `1,200 years` in Last 100 ka, then switching to Last 500 ka and back. The two samples should be 1,250 and 1,000 years BP.

| Timeline | Surface sampling | Recent samples |
| --- | --- | ---: |
| Deep time | Original Today and exact 21 ka event | 0 |
| Last 6 Ma, Quaternary portion | 10 ka steps to 120 ka with 21 ka in place of 20 ka, then selected dates up to 50 ka apart through 2.58 Ma | 93 |
| Last 500 ka | 1 ka steps through 32 ka, 2 ka steps through 120 ka, then 5–10 ka steps | 121 |
| Last 100 ka | All native dates, 250–2,000 years apart | 111 |

Last 100 ka keeps its regular 100-year ticks and includes intermediate sample dates such as 250 BP. The exact 21 ka event retains its gauge readings. Playback continues through it. Scrubbing skips intermediate downloads. Playback can skip samples when loading falls behind and preloads at most one neighbour per completed frame. The quality setting controls spatial resolution independently.

**Estimated globe** identifies Quaternary samples older than 120 ka. Hover over the label for the limitations of these ice and vegetation estimates. Last 6 Ma switches to the [Pliocene series](PLIOCENE.md) beyond 2.58 Ma. [Topography, temperature and rainfall](RECENT_MAPS.md) select their own subsets of the same dates. Political lines always use the modern reference for Quaternary maps. The 2K continent IDs and outlines follow each reconstructed land mask. Shelf assignments extend from the nearest modern continent using the existing glacial frame method. These assignments are approximate.

### Sampling older dates

[recent_schedule.py](recent_schedule.py) reproduces the manifest using the verified Toronto dates and the two [Pleistocene reference tables](RECENT.md#older-pleistocene-estimates). Running the script prints the candidate JSON. Only the checked-in manifest is needed in the browser.

Last 500 ka adds midpoint frames at 125, 245, 275, 335, 415 and 425 ka where the sea-level reference changes by more than 50 m between consecutive 10 ka ticks. Last 6 Ma uses a smaller selection on 10 ka ticks. For each interval, the script measures how well the nearest displayed date represents every 1 ka sample of sea level, northern temperature and the two regional ice volumes. It minimizes squared differences plus a per-frame cost, keeping gaps at most 40 ka through 500 ka and 50 ka thereafter. The sequence includes 500 ka, 1 Ma, 2 Ma and 2.58 Ma. The sample dates are display choices, not a calendar of glacial maxima.

### Build and install

The [recent manifest](../data/recent-frames.json) lists integer years BP. The [main schedule](../data/frames.json) also supplies seven `detailOnly` reconstructions to the `recent` folders. From the repository root, run the following to rebuild every master and install the application copies locally.

```powershell
py -3.14 texture_generator/build_recent_surfaces.py --all --bake-only --workers 4
py -3.14 scripts/install_recent_surfaces.py
py -3.14 texture_generator/build_recent_maps.py --jobs 4
node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs
```

Reduce the worker count on machines with less RAM. The installer checks the master reports, common inputs, settings, dimensions and image decoding before copying files. Use `--check` to validate without installing. After a retouch, pass the same `--ages 9000 12000` to the builder and installer in place of `--all` on the builder. Keep `--bake-only` for builds that do not need a new review page. Rebuild the associated thematic maps with `build_recent_maps.py --ages 9000 12000` when coastlines or ice masks change.

Each date adds nine JPEGs under `textures/surface/recent/{high,medium,low}` and one shared 2K PNG each under `textures/continents_color_id/recent/medium` and `textures/continents_outlines/recent/medium`. The suffix is the age padded to at least five digits plus `bp`, including `00000bp`, `21000bp`, `100000bp` and `2580000bp`. Masters, masks and source grids remain offline.

## Open the previews

From File Explorer open either review page in a browser. Keep each page beside its own `review-assets` directory. No web server or network connection is required. The globe uses the project's Three.js renderer, lighting and normal scale. If 3D is unavailable the viewer falls back to the diffuse map.

| Viewer | Best for | Texture sizes |
| --- | --- | --- |
| [Every date](output/recent/surfaces/2048/review.html) | Reviewing all 230 surfaces after a full draft build | 2K proofs with medium and low exports |
| [Full resolution](output/recent/surfaces/8192/review.html) | Close inspection and Blender work at the selected dates or all 230 with `--all` | 8K masters with high, medium and low exports |

The default selection covers 0, 1,000, 3,000, 6,000, 9,000, 11,000, 12,000, 13,500, 15,000, 18,000, 21,000, 24,000, 26,000, 27,000, 32,000, 46,000, 64,000, 80,000, 100,000, 120,000, 140,000, 400,000, 630,000, 1,000,000, 1,460,000 and 2,580,000 years BP. Both viewers start at 21,000 BP when available.

- Use the **left and right arrows** to move older or younger. The globe keeps the same camera. Each step selects the next available date. Time intervals vary.
- Choose **Next younger** for an adjacent comparison. Press **Space** to alternate without changing the camera. **App today** and **App 21 ka** show copies of the installed textures at the selected tier. **Preview today** uses the same geographic grid as the recent sequence.
- **N** toggles the OpenGL normal map at the application strength. The map selector also shows the individual channels. Click a flat map to zoom at the pointer.
- In the **Modern weight** view, white means the full modern material. That material already includes the generator's natural-cover correction. Black means no modern material. The other mask views show estimated glacier cover and newly exposed land.
- Look at the North Sea and Beringia during flooding, the edge of the Laurentide ice sheet, Indonesia during shelf exposure and the changing north African dry belt. The viewer keeps three recent map packs in memory and requests maps after a pause when dragging.

## Rebuild or adjust a date

Use the existing Python environment and the [verified Phase 1 sources](RECENT.md). Run from the repository root.

```powershell
py -3.14 texture_generator/build_recent_surfaces.py --draft --all
py -3.14 texture_generator/build_recent_surfaces.py
py -3.14 texture_generator/build_recent_surfaces.py --ages 9000 --bake-only
py -3.14 texture_generator/build_recent_surfaces.py --review-only --all
```

Use `--ages 0 11700 21000` to build a custom set. `--all` selects all 230 scheduled dates, including the 121 native Toronto dates. Without `--draft` each date produces 8192 × 4096 masters. `--workers` accepts 1–4 and defaults to 1. Each process separately loads the input data and holds several full-size arrays, so parallel 8K bakes require substantial memory. Use `--bake-only` for one changed date and rebuild the viewer with the full selection using `--review-only`. The selection determines the contents of the new review page. Old exports for other dates remain on disk.

A typical master folder is `texture_generator/output/recent/surfaces/8192/21000bp/masters/`. Use the 16-bit diffuse PNG as sRGB. Use normal and roughness as non-colour data. In Blender, connect the normal image through a tangent-space Normal Map node. Start at strength 2.0 for comparison. The diffuse and normal exports share a 4K, 2K or 1K grid. Roughness is 2K, 1K or 1K respectively. The 2K proofs are rendered directly, so the medium tier in that set can differ from downsampled 8K results.

Paint corrections in `texture_generator/overrides/recent/21000bp/` using the [usual override conventions](overrides/README.md). The age folder uses at least five digits plus `bp`. The oldest date is `2580000bp`. Use 8192 × 4096 even for drafts. In addition to the usual masks, `satellite.png` adjusts the modern land weight. White maximizes the modern material and black selects procedural colour. It is always clipped to eligible land. The output masks `satellite_support`, `ice_cover` and `new_land` are diagnostic. To edit glacier extent use `ice.png`. A final RGBA channel patch takes precedence over computed materials.

## How the transition works

1. Reconstruct the selected age independently. Use the same signed elevation, grounded and floating ice, and land masks as Phase 1. **Preview today** uses ETOPO for consistency across the sequence. **App today** uses the existing PaleoDEM coastline. Retaining both as comparison options makes this difference visible.
2. Build the annual modern material from the existing Blue Marble inputs. Admit it only where both modern grids and the requested reconstruction agree on dry ground, excluding modern and reconstructed glaciers. Feather the modern weight inward at exposed shelves and glacial margins. New land and deglaciated terrain use procedural colour immediately.
3. Derive a continuous vegetation target from the Beyer biome class and annual net primary production. Interpolate these cover targets between source dates. Annual temperature, rainfall and vegetation changes reduce the local modern weight. For unchanged land its upper bound is `max(0, 1 - age / 100000)^1.5`. This is an artistic fade curve. The curve reaches zero at 100,000 BP. The seed and mineral texture coordinates are held steady so detailed patterns do not jump as the climate changes.
4. Calculate snow, lake, rock, vegetation and aridity weights before compositing the land, glacial ice and ocean materials. The reviewed ice extent is saved as `ice.png`. The finer `ice_cover.png` estimates partial cover over mountainous terrain and at terrestrial margins. The same cover drives albedo, roughness and normal attenuation. Bedrock beneath deep water contributes no bump shading. Floating shelves retain their surface relief.
5. The builder checks source masks, satellite exclusion and ice coverage before tier export. Each date has a `bake.json` with settings, source hashes and date brackets. The viewer builder decodes and checks every exported JPEG. Its `review.json` records area-weighted absolute RGB differences between successive medium maps and between the two installed references. These differences measure visual change, not scientific accuracy.

## Interpretation

The broad ice and coastline limits from [Phase 1](RECENT.md) still apply. The 8K grid records fine terrain and material detail. Ice thickness and climate have much coarser native grids. Local glacier shapes, windblown snow and fractional cover are illustrative. The sea-ice treatment extends the modern annual OISST pattern equatorward by up to 5° as the global sea-level reference falls. It is a visual proxy. Inland lakes come from modern imagery where the terrain remains eligible. No new lake history is reconstructed.

The climate archive has 72 terrestrial snapshots through 120 ka. Older frames use [younger spatial analogues](RECENT.md#older-pleistocene-estimates). The colour model uses a vegetation response to that data. It does not impose a separate Green Sahara footprint or infer specific human land use. Regional climate and vegetation changes can therefore look conservative.
