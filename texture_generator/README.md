# PaleoEarth texture generator

For the Holocene and Pleistocene through 2.58 Ma, see [Recent ice, coastlines and climate](RECENT.md) and [Recent surface previews and installation](RECENT_SURFACES.md). Baking stays offline. A separate install step prepares the textures for the zoomed timelines. See [Pliocene surfaces](PLIOCENE.md) for the separate 2.6–4.5 Ma series on Last 6 Ma.

The [manifest](../data/frames.json) schedules 109 background frames from 0 to 540 Ma and 14 additional dates. See [Northern Yucatán](RECONSTRUCTION.md#northern-yucatán-shelf) for the 67 and 66 Ma sequence and the corrections at 70, 65, 60 and 55 Ma. Run `py -3.14 texture_generator/build_event.py` from the repository root to rebuild and install only the [21 ka Last Glacial Maximum](LGM.md) locally. The [nine dates between 5 and 6 Ma](RECONSTRUCTION.md#last-6-ma) have their own builder and installer. The offline viewer reads original maps from `../textures/surface_legacy/`. All paths are relative to this folder unless otherwise specified.

For new ages between the existing PaleoDEMs, see [Irregular ages with GPlates](RECONSTRUCTION.md). The [127 Ma comparison](output/reconstructions/127Ma/review.html) and [validation dashboard](output/reconstructions/validation/index.html) are local previews. They leave the application timeline unchanged.

## Runtime texture names

The [schedule](../data/frames.json) stores the map age in `ma` and a stable source ID in `index`. Keep existing IDs for the offline bakes, original source grids, overrides and review records. The [browser](../js/config.js) and [installer](../scripts/texture_layout.py) derive the public name from the selected reconstruction. For example, choosing 249 Ma uses the 250 Ma map and its `250ma` suffix.

| Map | Folder | Example suffix |
| --- | --- | --- |
| Background and exact Deep time maps | `deep_time` | `000ma`, `000.021ma`, `065ma`, `252ma` |
| Maps shared between Deep time and Last 6 Ma | `deep_time` | `005ma`, `005.5ma`, `006ma` |
| Seven `detailOnly` reconstructions in the main schedule | `recent` | `5160000bp`, `5340000bp` |
| Quaternary and Pliocene series | `recent` | `00000bp`, `21000bp`, `3200000bp` |

Use three digits before the decimal point in Ma and at least five digits for integer years BP. Use the same key for each [event mask](../data/regional-events.json) and its matching frames. A shared mask takes the key of the first frame in its list. The [regional exporter](regional_footprints.py) keeps masks in `textures/events/<event>/`. Source IDs never determine the date or order on the timeline.

## Full timeline

The staged output is in [output/timeline](output/timeline/). Open [review.html](output/timeline/review.html) alongside its `review-assets` and `textures` folders. Use the left and right arrow keys to step through time at the same camera angle, **N** to compare normal strengths 1.0 and 2.0, and **Space** to compare the original and new surfaces. The viewer loads only the selected age and quality. [overview.jpg](output/timeline/overview.jpg) shows every diffuse map in age order.

- Each age has a folder named for its age in Ma, such as [305Ma](output/timeline/305Ma/). It holds three 16-bit 8192 x 4096 PNG masters, eight editable reference masks and the render metadata. Preserve changes in `overrides/<age>Ma/` using the [painting guide](overrides/README.md).
- [textures](output/timeline/textures/) collects 990 private JPEGs in three quality folders keyed by source ID. Frame 1 corresponds to 0 Ma and frame 109 to 540 Ma. Frame 110 is the 21 ka event and uses the legacy 0 Ma map as its comparison. Normal and diffuse widths match at every tier. The shader applies the 2.0 scale once.
- [inventory.csv](output/timeline/inventory.csv) records the source ages and mean weights of the masks after validation. These are averages over map pixels, not fractions of Earth's surface area.

Use the local working data and downloaded sources described below. Run these commands from the **repository root**. The first command rebuilds the 109 background frames and 21 ka. It leaves the GPlates reconstructions alone. Choose the worker count according to available memory and CPU capacity. A single worker is the default.

```powershell
py -3.14 texture_generator/timeline.py --jobs 4
py -3.14 texture_generator/check_timeline.py
py -3.14 texture_generator/review_timeline.py
```

For a correction, use `timeline.py --ages 120 125` to replace only those two ages. Add `--export-only` to rebuild JPEGs from staged masters. Rerun the check and review commands to refresh the inventory and viewer. The output folder is ignored by Git.

### Topography and climate maps

Open **Map Type** and choose **Topography**, **Temperature** or **Rainfall** to replace the surface. Select **Surface** to restore it. The previews use the present-day maps at a fixed viewing angle. The three thematic maps each load one diffuse JPEG per frame. They share the surface resolution settings of 4096 x 2048, 2048 x 1024 and 1024 x 512. The biome surface keeps its normals and roughness. Political borders and continent outlines work independently on any map.

For the three zoomed timelines, see [Quaternary maps](RECENT_MAPS.md). The following sources and commands describe the main background frames and the Deep time glacial map.

For the 109 background frames, all three maps use the same signed PaleoDEM sampled on the surface generator's 8192 x 4096 grid. The original elevation grid has 0.1-degree spacing. The working copy suppresses isolated wrap spikes surrounded by deeper water and uses the reviewed Pacific masks and New Zealand clone coordinates. The five compact files in `topography_edits/` contain the original target coordinates, donor coordinates and opacity from `output/nz-clone/brushes/`. These visual repairs leave the source DEMs intact. Strictly positive elevation counts as land. This shows bedrock geography, so the outline can differ from ice-covered areas and lakes on the surface map.

- **Topography** uses fixed gradients in `data/topography.json`. Land colours saturate at 6,000 m, ocean colours at 8,000 m depth. Ancient basins with little reconstructed relief may look flat. Some younger ocean floors have abrupt transitions at the edges of the available data.
- **Temperature** shows estimated annual mean surface temperature in degrees Celsius. The source switches to ten-million-year spacing beyond 450 Ma. Nine ages from 455 to 535 Ma use the mean of their neighbours. The 65 Ma background map averages 60 and 70 Ma to match the surface and climate gauge. Its elevation uses the 65 Ma grid with the local Yucatán correction. Precipitation stays at 65 Ma.
- **Rainfall** shows annual mean daily precipitation, including snow as water equivalent. The prehistoric NetCDF files lack a unit attribute. We interpret them as mm/day following Figure 3B of [The Cretaceous World](https://doi.org/10.1144/SP544-2024-28). The same small smoothing filter used for surface moisture is applied. Present-day precipitation is the day-weighted GPCP v2.3 climatology for 1991-2020 on a 2.5-degree grid. The change to modelled precipitation at 5 Ma can cause a visible jump.

Climate fields span land and ocean. Prehistoric climate nodes have 1-degree spacing. Interpolation gives regional gradients, with limited detail on small islands or in mountain rain shadows. Elevation supplies the antialiased shoreline and land fraction only. Both colour strips in `data/climate-maps.json` use the same value thresholds. Ocean colours are muted. Values beyond the end labels retain the endpoint colours. The keys and generators share the palette files. Illumination can affect brightness on the globe.

Run these commands from the repository root to rebuild the same 110 ages and an offline comparison of 12 ages at 2K. Add `--ages 10 15 20` to either bake command to update selected frames. The generators write directly to the quality folders in `textures/topography/deep_time/`, `textures/temperature/deep_time/` and `textures/rainfall/deep_time/`. Use `build_recent_maps.py` for the separate `recent` folders.

```powershell
py -3.14 texture_generator/topography.py --jobs 4
py -3.14 texture_generator/climate_maps.py --jobs 4
py -3.14 texture_generator/review_topography.py
```

Open [the offline map review](output/maps/review.html) directly in a browser. Use **Space** to compare the last selected thematic map with the surface at a fixed camera angle. The arrow keys step through the samples. The flat map also works without WebGL.

### Preparing a staging release

Work from the **repository root** with Node.js 24 and the generator dependencies available. For an approved background bake, run `py -3.14 texture_generator/check_timeline.py --ages 305 --install` with the selected age or ages. This checks the private bakes and installs the surfaces under their public names. Use the dedicated [GPlates and event installers](RECONSTRUCTION.md) for reconstructed dates and the weathered 250 Ma surface. Use the [recent installer](RECENT_SURFACES.md#build-and-install) for year-based surfaces and continent maps. Then [bake recent topography and climate](RECENT_MAPS.md#rebuild).

For each base map, border and continent layer, put the time group (`deep_time` or `recent`) before the quality folder. Both continent layers currently share their 2K maps in `medium`. Quaternary maps borrow the `000ma` political borders and Pliocene maps borrow the `005ma` geography. The seven Last 6 Ma detail frames have their own political lines in `textures/borders/recent/`. Empty tiers have a `.gitkeep` file so that Git preserves them. Packaging skips these markers and leaves the application folders unchanged.

Run `py -3.14 scripts/package_surfaces.py` to validate 3,267 surface JPEGs, 2,835 thematic JPEGs, 363 border PNGs, 702 continent PNGs and 39 event masks and create `scratch/staging-release/<revision>/site`. Changes to any included texture, stylesheet, module, data file or entry page change the revision. The package includes the continent maps and uses existing audio and other media on staging. It excludes the legacy set and future overlays. The loader test checks the main schedule, every recent map across all tiers, zoom changes, layers, slow playback and failed requests. Run `node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs` to test the root app independently.

Use `py -3.14 scripts/deploy_staging.py <revision>` to check package hashes locally. Adding `--deploy` publishes to `dev.paleo-earth.com` using the active AWS CLI credentials. The command verifies the staging destination, backs up the old HTML, uploads the active folders and versioned JS and data, refreshes the texture paths in CloudFront and checks file sizes and sample downloads before replacing the page. Browsers can cache textures for five minutes.

For the Phase 5.5 migration, keep the old numbered objects available for the previous release during staging review. The new names all include units. The uploader leaves older objects in place. Later updates overwrite the same surface, thematic and border keys. To roll those back, republish the previous package including the textures. Restoring the HTML alone only changes which code and data the browser loads.

### Comparing surface detail over time

Open [the study globe](output/sequence/review.html) with its adjacent folders in place. Choose **Desert** or **Forest** at 195 Ma. Use the arrow keys to step through 190–235 Ma with the camera fixed. **Space** switches between the previous and updated bakes at the same age. Both use a normal strength of 2.0. Select 65 Ma to compare the climate correction as well.

The main timeline now uses the layered materials for every prehistoric frame, including the corrected 65 Ma reconstruction. The earlier full render is archived in `output/timeline-previous/`. The standalone study keeps the previous JPEGs for both comparisons in `output/sequence/baseline/textures/`, with the original cold 65 Ma masters in `output/sequence/baseline/65Ma/`. Keep that snapshot when rebuilding the study. The comparison requires the earlier bakes.

```powershell
py -3.14 texture_generator/timeline.py --study --jobs 4
py -3.14 texture_generator/review_sequence.py --portable PaleoEarth-Material-Study.html
```

The optional portable file plays synchronized crops from the 4K diffuse maps and shows both 65 Ma global maps at 2K. It works offline. Newly rendered prehistoric frames use [biomes.py](biomes.py) to vary the mix and coordinates of surface detail smoothly over time. Each age is reproducible in isolation. The fields operate on the sphere and do not yet follow plate motion. Only land color uses this new material treatment. Rebuilding the entire timeline will apply it to every prehistoric age.

### Interpreting the full sequence

Every age has its own PaleoDEM. The coastline must match its 8K reference pixel for pixel except where [deep ocean edits](overrides/README.md) or the [Caspian basin correction](RECONSTRUCTION.md#caspian-water) explicitly remove land. The 10 and 15 Ma masks correct Pacific seam artifacts. Every prehistoric age uses its own precipitation grid. Temperature is the mean of the two neighboring fields at 455, 465, 475, 485, 495, 505, 515, 525 and 535 Ma, where source spacing changes to 10 Myr.

For the 65 Ma background climate, the generator averages the 60 and 70 Ma temperature grids cell by cell before deriving snow, sea ice and vegetation. This gives an estimated global mean of 21.46 °C. The gauge follows this background trend from 61 to 69 Ma with one exception. At **66 Ma** the [impact winter](RECONSTRUCTION.md#chicxulub-and-the-deccan-traps) uses the cold grid labelled 65 Ma (8.09 °C) for temperature, snow and sea ice. The source files remain intact.

Persistent ice is a visual interpretation of bright regions on selected PALEOMAP originals. The 5 Ma rendering uses the nearby 6 Ma reference. For gaps between atlas maps the generator interpolates signed distances to ice margins in a south polar projection. Where only one end has ice it shrinks the outline toward its interior. Annual snow and sea ice are separate climate-based estimates. [paleoland.py](paleoland.py) lists the exact atlas ages. The vegetation recipe transitions from exposed terrain at 445 Ma through patchy moist lowlands at 390 Ma to widespread potential cover at 350 Ma. Climate controls the local result. These are illustrative estimates, especially for intermediate ages.

## Prehistoric samples

Open [review.html](output/samples/review.html) directly in a browser to rotate the globe and select an age. The viewer starts at 305 Ma. Press Space to switch between the original and the prototype with the same camera. The renderer and 1K maps are embedded for offline use. Keep the adjacent `review-assets` directory with the page for the original medium and high quality JPEGs. If a pack is missing, the viewer falls back to the embedded maps. If WebGL is unavailable, you can still compare fixed views and individual channels.

Open [overview.jpg](output/samples/overview.jpg) or [comparison.jpg](output/samples/comparison.jpg) for the full set of orthographic views. To share a smaller, single-file viewer, use `gallery.py --portable output/samples/preview.html` from the generator folder with a new filename. This edition uses 1K WebP copies of both sets at every age. The masters and application JPEGs are unchanged.

### Comparing mountain relief

Select **Prototype**, **High** and **Mountains**. Press **N** to compare strengths 1.0 and 2.0 on the same 4K normal map. The selector also offers the earlier 0.1 calibration and lower-resolution comparisons. The camera, diffuse texture, roughness and lighting stay fixed during this test. Space switches the entire surface to the original project textures, which use their own 0.1 calibration. The flat Normal view shows the exported file, independent of the shader scale.

[normal-comparison.jpg](output/samples/normal-comparison.jpg) compares close-ups under approximate diffuse lighting. For a single-file study with the exact high-tier JPEGs, run `py -3.14 gallery.py --portable output/samples/relief.html --focus-age 305` in this folder. Choose a new output name on subsequent runs. If WebGL is unavailable, the study still switches between fixed views.

| Age | Project frame | What to inspect |
| --- | --- | --- |
| 50 Ma | 11 | Eocene northern forests and dry continental interiors |
| 100 Ma | 21 | Cretaceous shallow seas and equatorial cover |
| 250 Ma | 51 | Pangaea and the arid interior near the Permian–Triassic transition |
| 305 Ma | 62 | Late Carboniferous equatorial vegetation and southern ice |
| 390 Ma | 79 | Patchy Devonian cover on moist lowlands |
| 445 Ma | 90 | Late Ordovician southern glaciation and exposed rock |
| 540 Ma | 109 | Mostly mineral surfaces near the onset of the Cambrian |

Use the modern setup below and keep the original project data under `working_files`. Also download archive 6b2, **Mean Annual Precipitation (nc)**, from [Zenodo](https://zenodo.org/records/10659112) and save the unchanged ZIP as `sources/paleo_precipitation.zip`. This workspace already has it. The generator verifies the archive and satellite files and records the exact input hashes for each age in `bake.json`.

Run these commands from the repository root. Omit `--ages` to build all seven. Run the gallery command after building the modern reference and all seven samples, and again after any changes to the exports.

```powershell
py -3.14 texture_generator/samples.py --draft --ages 250 305
py -3.14 texture_generator/samples.py
py -3.14 texture_generator/gallery.py
py -3.14 -m unittest discover -s texture_generator -v
```

The full outputs for each age follow the same layout as the modern reference. For example, [305 Ma](output/samples/305Ma/) has `masters`, `masks`, `textures` and `bake.json`. Use `--export-only` to rebuild JPEGs from existing masters. Drafts are separate 2K proofs in `output/samples/draft`. Put edits in the matching age folder, e.g. `overrides/305Ma/ice.png`, and run `samples.py --ages 305` then `gallery.py`. See [the painting guide](overrides/README.md).

### Reading the reconstructions

- The land mask follows the same strict PaleoDEM test as the modern benchmark. Each full bake compares it against its existing Blender mask when available. Atlas ice may cover submerged terrain. Underlying coastline steps and tiny islands remain as in the source.
- Temperature and precipitation are sampled at the nominal age. Rainfall is used as a relative moisture proxy because the NetCDF field lacks units. The procedure estimates aridity, snow, rock and vegetation using moisture, temperature, elevation and local contrast. Fine relief and color texture come from reprojected, filtered samples of barren terrain, forest and mountain relief. These details are illustrative. No directional lighting or political lines are baked into the maps.
- The 305 and 445 Ma recipes trace the main connected ice region on the corresponding PALEOMAP reference, filling small gaps from map markings. No atlas color is composited. A smooth dome supplies approximate ice relief. Sea ice and seasonal snow use annual temperature and precipitation proxies. Uncertainty is particularly high over polar oceans. No persistent sheet is prescribed for the other five samples. The source maps are snapshots near the project ages, and ice extent can vary greatly within one five-million-year interval.
- The two oldest samples have no visible vascular canopy. The Devonian recipe favors partial cover in humid lowlands. The 250 Ma recipe reduces cover in extreme heat. The recipes are visual interpretations for these individual ages. They do not model vegetation evolution or movement through the full timeline.

## Modern reference

### Inspect the result

- Open [comparison.jpg](output/0Ma/comparison.jpg) for a side-by-side look at Africa, the North Atlantic and Antarctica. These are illustrative orthographic renders of the high-tier JPEGs under matching lighting.
- Open [review.html](output/0Ma/review.html) directly in a modern browser for the project renderer with fixed camera presets. Drag to rotate, scroll to zoom, and press Space to switch between the original and the prototype. Use the flat map selector to compare individual channels. Newly generated viewers work offline and load higher resolution textures from the adjacent `review-assets` folder.
- The [masters](output/0Ma/masters/) are lossless 8192 × 4096 PNGs, 16 bits per channel. Import diffuse as sRGB. Treat the OpenGL tangent-space normal map (+Y north) and grayscale roughness as non-color data.
- The [masks](output/0Ma/masks/) are 8-bit grayscale PNGs at master resolution. See the [editing guide](overrides/README.md) for persistent corrections.

The web exports go to `output/0Ma/textures/` with the private source IDs. All quality tiers come from the same masters. They are staged for review only.

| Tier | Diffuse | Normal | Roughness |
| --- | --- | --- | --- |
| High | 4096 × 2048 | 4096 × 2048 | 2048 × 1024 |
| Medium | 2048 × 1024 | 2048 × 1024 | 1024 × 512 |
| Low | 1024 × 512 | 1024 × 512 | 1024 × 512 |

The globe defaults to normal scale 2.0 on both axes with the matched resolutions above. The legacy reference uses a scale of 0.1 in the offline comparison viewer.

## Run from the repository root

Use Python 3.11 or newer. This workspace has the input files and was tested with Python 3.14, NumPy 2.5.3, OpenCV 5.0.0, netCDF4 1.7.4 and Pillow 12.3.0. The full bake took about one minute on the development machine. Plan for several GB of free RAM.

```powershell
py -3.14 texture_generator/generate.py --draft
py -3.14 texture_generator/generate.py
py -3.14 -m unittest discover -s texture_generator -v
```

A draft generates a separate 2048 × 1024 proof under `output/draft/`. It samples the same source data at a smaller render size, so fine relief may differ from a downscaled master. The full command rebuilds all 8K files, JPEGs and comparisons. A new bake replaces generated files. Keep edits in `overrides/0Ma/`.

- To re-export existing 16-bit masters without recomputing the surface, run `py -3.14 texture_generator/generate.py --export-only`.
- To rebuild the HTML and still comparison from the current JPEGs and JavaScript, run `py -3.14 texture_generator/review.py`.
- The `normal_strength` in [settings.json](settings.json) controls the slopes baked into the master. It remains at 13. The renderer applies `NORMAL_MAP_SCALE` from [config.js](../js/config.js) at runtime. For the corresponding Blender comparison, use Non-Color data and a tangent-space Normal Map node with Strength 2.0.

### Fresh checkout

The original project's large working files are local. Restore these two inputs first.

- `../working_files/paleodems/1_paleodem_0.nc`
- `../working_files/climate_data_raw/Temperature, gmst_scotese02a_v21321_csv-grid/000_temp.csv`

The original 8K mask at `../working_files/blender_edits/sealevel/earth_sealevel_mask_8k_1.png` enables an additional automatic pixel comparison. The viewer also reads the original frame 1 JPEGs and project JavaScript.

```powershell
py -3.14 -m venv texture_generator/.venv
& .\texture_generator\.venv\Scripts\python.exe -m pip install -r texture_generator/requirements.txt
& .\texture_generator\.venv\Scripts\python.exe texture_generator/reference_data.py --fetch
& .\texture_generator\.venv\Scripts\python.exe texture_generator/generate.py
```

The optional fetch command downloads missing public files into `sources/` and checks them against [sources.sha256](sources.sha256). The generator verifies these same files locally without making network requests. Large inputs, output files, and personal overrides are ignored by Git. Back up overrides separately.

## How the reconstruction works

1. **Geography.** The 0.1° PaleoDEM is trimmed and bilinearly interpolated using the project's existing registration and strict positive elevation rule. Only `deep_ocean.png` can remove land from this binary mask. Land ice may cover submerged basins. Lakes may occupy positive-elevation terrain.
2. **Climate.** Use the spatial Scotese temperature field, correcting the two color-scale markers at the North Pole. Convert GPCP precipitation rates to a day-weighted annual total. Interpolate cells periodically across longitude and clamp at the poles. Rainfall and temperature provide a broad moisture estimate. Color and terrain refine aridity, vegetation and exposed rock. The weights represent visible materials, not surveyed biome boundaries.
3. **Ice.** Estimate optically visible snow from the twelve 2004 Blue Marble composites, with month-length weighting. Separate persistently bright ice from seasonal snow. Antarctic ice includes shelves. The ice mask does not establish a grounding line. OISST monthly long-term mean concentrations are weighted over a standard year with masked cells counted as zero and textured near the margins. The resulting appearance represents multiple reference periods, not a single date.
4. **Color.** Use the snow-free portions of the monthly composites for regional tones. Suppress neutral built-up pixels and attenuate summer detail on vegetated plains. This approach can retain traces of agriculture, settlement and managed waterways. The lake detector looks for persistent dark patches isolated from the ocean. Smaller lakes and wetlands can be missed or misclassified.
5. **Relief.** The 0 Ma GEBCO grayscale land elevation provides finer terrain and ice-surface slopes, scaled approximately for shading. East-west distances include latitude correction. Texture variation uses deterministic triplanar noise on a sphere. Ocean normals are flat and the ocean color loses all depth dependence by 140 m. Runtime lighting supplies directional shading.
6. **Delivery.** Albedo is downscaled in linear light. Normals are averaged and normalized again. The JPEG encoder keeps full chroma resolution. All master channels use a 16-bit container, while the satellite imagery and relief inputs have lower native precision.

The ancient provider in [paleoland.py](paleoland.py) supplies separate climate, relief and ice inputs to this shared pipeline.

## Data credits

- The offline viewer includes [Three.js 0.168.0](https://cdn.jsdelivr.net/npm/three@0.168.0/build/three.module.min.js) and [OrbitControls](https://cdn.jsdelivr.net/npm/three@0.168.0/examples/jsm/controls/OrbitControls.js) under the [MIT license](vendor/three-r168/LICENSE). Keep both files and their license together when updating the version to match the app.

- C. R. Scotese, C. Vérard, L. Burgener, R. P. Elling and A. T. Kocsis, [The Cretaceous World](https://doi.org/10.1144/sp544-2024-28), [Phanerozoic supplemental data](https://doi.org/10.5281/zenodo.10659112), file 6b2, CC BY 4.0. Precipitation grids are cropped, reoriented, smoothed and interpreted as moisture. The reference ice outlines are derived separately from the project's local PALEOMAP images. See each prehistoric frame's `bake.json` for the individual input files and hashes.

- Christopher R. Scotese and Nicky Wright, [PALEOMAP PaleoDEMs](https://doi.org/10.5281/zenodo.5460860). Project geography and reference coastline.
- C. R. Scotese, [Global Mean Surface Temperatures for 100 Phanerozoic Time Intervals](https://doi.org/10.5281/zenodo.8238875). Based on Valdes et al. simulations with adjustments by Scotese et al.
- NASA Earth Observatory, Reto Stöckli, [Blue Marble Next Generation base maps](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-map/). Twelve 5400 × 2700 monthly composites and the 21600 × 10800 January and August images. Colors, fine contrast, lake and snow estimates are derived here.
- NASA Earth Observatory / GEBCO, [land elevation](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/topography-bathymetry-maps/). GEBCO_08 elevation GeoTIFF at 21600 × 10800.
- NOAA Physical Sciences Laboratory, Boulder, Colorado, USA. [NOAA high-resolution OISST](https://psl.noaa.gov/data/gridded/data.noaa.oisst.v2.highres.html) and [GPCP v2.3 precipitation](https://psl.noaa.gov/thredds/catalog/Datasets/gpcp/catalog.html), monthly 1991–2020 climatologies. Both fields are resampled and used as surface controls.

Retain source attribution when publishing derived maps. Keep the About page and the [project credits](../README.md#data-sources--scientific-credits) in sync when changing inputs.
