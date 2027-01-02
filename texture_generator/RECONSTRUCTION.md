# Irregular ages with GPlates

Baking creates local candidates. The [application schedule](../data/frames.json) includes nine GPlates ages between 5.16 and 6 Ma, the [northern Yucatán shelf](#northern-yucatán-shelf) at 66 and 67 Ma and the [Siberian Traps](#siberian-traps-study) at 251 and 252 Ma. The regular and LGM generators leave them alone. Other GPlates candidates stay offline.

For the short comparison, enter `5.5 Ma`, centre the Mediterranean, switch to Deep time and focus the slider. Press Left to see 6 Ma and Right twice to return through 5.5 to 5 Ma. The existing Late Neogene text covers the interval. Gauge interpolation ends at 5 Ma and the existing 6 Ma reading is unchanged.

## Last 6 Ma

[Open the offline comparison](output/reconstructions/messinian.html) to step through the nine reconstructions with one camera angle. Choose **Caspian** and enable **Include reference frames** for 5, 10, 15 and 20 Ma. The outlines at 10 and 15 Ma are regional approximations.

| Age (Ma), older first | Source ID | Mediterranean treatment |
| --- | ---: | --- |
| 6, 5.8 | 116, 128 | Marine background. Restricted circulation and early salt accumulation need not produce a large exposed basin. |
| 5.59 | 127 | First exposed margins, illustrative level −200 m |
| 5.56 | 126 | Greater drawdown, illustrative level −900 m |
| 5.5 | 115 | Reviewed lowstand. Western and eastern levels from M0 at 5.546 Ma |
| 5.44 | 125 | Higher lake stage, illustrative level −550 m |
| 5.34 | 124 | Late lowstand using the M0 level of −864 m at 5.338 Ma |
| 5.33, 5.16 | 123, 122 | Restored connection to the Atlantic |
| 5 | 2 | Existing PaleoDEM reference |

The sequence illustrates one interpretation of [the timing of drawdown](https://www.nature.com/articles/23231) and [water-level fluctuations in model M0](https://doi.org/10.1126/sciadv.ads9752). There is [debate over the later stages](https://www.sciencedirect.com/science/article/abs/pii/S0012825225003411). The three illustrative levels are visual choices. The modelled examples also use the app's own bathymetry. [Evidence for rapid flooding](https://www.nature.com/articles/s43247-024-01972-w) motivates the single change of map at 5.333 Ma. On the slider, the water returns between 5.34 and 5.33 Ma.

The Last 6 Ma selector keeps the chosen age and borrows the nearest reconstruction, with ties going older. Bound the lowered sea to ages older than 5.333 through 5.60 Ma. The `exactOnly` flag applies on Deep time. The seven `detailOnly` frames add no Deep time keyboard stops. No extra playback pauses or article markers are needed.

All nine maps use plate rotations and interpolate the 5 and 10 Ma climate fields. Where the younger grid labels water as exactly 0 m and the older grid has land, linear interpolation alone loses whole shelves at once. The [builder](build_reconstruction.py) compares distances to the two transported coastlines to retain those flat shelves until the estimated coast reaches them. The Mediterranean keeps the reviewed regional bed treatment.

## Northern Yucatán shelf

[Compare the maps](output/reconstructions/yucatan.html) with the camera over northern Yucatán. Enable **Include reference frames** for 50, 55, 60, 65, 70 and 75 Ma. The application adds two exact dates, 67 Ma (source 130) and 66 Ma (source 118). Without 67 Ma the nearest map would already show the younger basin. The shelf provides the pre-impact seafloor. At 66 Ma the [impact treatment](#chicxulub-and-the-deccan-traps) reshapes the submerged bed after the correction. The [56 Ma study](output/reconstructions/56Ma/review.html) stays offline.

The original 70, 65, 60 and 55 Ma PaleoDEMs show a high ring near the projected site, even on the older side of the impact. The [regional correction](yucatan.py) follows the [Impact Earth centre](https://impact.uwo.ca/impact-craters/map/?crater_id=26) on PALEOMAP plate 205. It uses the unaffected 75 and 50 Ma coasts to constrain the southern shore, removes the displaced ridge and deepens the platform toward the Gulf. The stored positions come from GPlates 2.5.0 with anchor 0. [Tests](test_yucatan.py) compare them with the native plate rotations. Recheck these positions if the model changes.

[Seismic observations](https://doi.org/10.1016/j.margeo.2021.106594) support a pre-existing trough. We use about 170 m of water at the target, within the range in [Range et al. (2022)](https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2021AV000627). At 65 and 60 Ma the flooded basin has about 670 m of water at [IODP M0077A](https://publications.iodp.org/proceedings/364/201/364_201.html), consistent with [Paleocene estimates](https://cp.copernicus.org/articles/16/1889/2020/). The exact shore, slopes and later shallowing are illustrative.

Rebuild the four regular maps and their picking layers first. The correction runs on the 0.1° terrain before resizing. For intermediate ages the unmodified anchors are transported and blended first, keeping the younger basin out of earlier dates. The original source grids and projected modern borders stay intact. Generate the Deccan masks before baking the rock surfaces. The optional 56 Ma study uses source 117.

```powershell
py -3.14 texture_generator/regional_footprints.py --event deccan-traps
py -3.14 texture_generator/regional_footprints.py --event chicxulub
py -3.14 texture_generator/timeline.py --ages 55 60 65 70 --jobs 4
py -3.14 texture_generator/install_yucatan.py
py -3.14 texture_generator/build_reconstruction.py --age 56 --index 117
foreach ($age in 66, 67) { py -3.14 texture_generator/build_reconstruction.py --age $age }
py -3.14 texture_generator/review_topography.py --series 66 67 --references 50 55 60 75 --out texture_generator/output/reconstructions/yucatan.html
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/reconstructions/yucatan.html
foreach ($age in 66, 67) { py -3.14 texture_generator/build_reconstruction.py --age $age --install }
```

## Chicxulub and the Deccan Traps

[The K–Pg treatment](kpg.py) adds regional materials to the 8K masters before exporting all quality tiers. To repeat just the event pass after a shelf build, regenerate the masks above, run `timeline.py --ages 65` and `check_timeline.py --ages 65 --install`, then repeat the 66 and 67 Ma builds, comparison and installation above. Use `--background-only` with the reconstruction builder for a separate, unscheduled shelf without the event treatments.

**Deccan.** The eight western India polygons from the [Johansson v2 EarthByte compilation](#siberian-traps-study) are rotated with PALEOMAP plate 501, clipped to illustrative stages and simplified for the [outlines](../textures/events/deccan-traps/). Existing outcrops constrain location better than the progression of the lava fronts. The material uses the same masks, limited to dry land. Relief and plate-fixed noise break up successive lobes. [Early activity on the Malwa Plateau](https://doi.org/10.1029/2023GC011137) near 66.8 Ma rounds to a small northern patch at 67 Ma. [The main eruptions](https://gchron.copernicus.org/articles/3/181/2021/) span the boundary. The 66 Ma surface shows more extensive dark rock. At 65 Ma a larger area contains weathered remnants. Area does not measure erupted volume.

**Chicxulub.** The [locator and hit area](../textures/events/chicxulub/) extend 190 km from the plate 205 centre at 66 and 65 Ma, twice the approximate crater radius. This leaves the rim visible inside the circle. The [drill record](https://doi.org/10.1073/pnas.1909479116) supports rapid flooding. A depressed floor, broken submerged rim, peak ring and open northern channel modify the 66 Ma bed without moving the coastline. Suspended carbonate sediment and a coastal deposit illustrate disturbed conditions. Their extent, colour and timing relative to the cooling are approximate. At 65 Ma we show clear water over a basin accumulating sediment. [Exposed remnants of the rim](https://cp.copernicus.org/articles/16/1889/2020/) are possible, but their extent and location are uncertain.

**Impact winter.** Reserve Scotese’s [cold grid](https://doi.org/10.5281/zenodo.8238875) labelled `065_temp.csv` for exactly 66 Ma. Transport it from the younger anchor, preserving its area-weighted global mean of 8.09 °C. The temperature map, snow and sea ice use this field. Green cover is reduced over the background biomes. The brief episode adds no permanent ice sheets. [Impact-winter modelling](https://www.nature.com/articles/s41561-023-01290-4) supports severe cooling but does not fix a unique global temperature or spatial pattern. The gauge generator inserts the cold value **after** interpolation, keeping it out of the 65 and 67 Ma backgrounds. Rainfall and both gas gauges retain their longer-term estimates.

## Caspian water

The raw grid labels the central basin 0 m at 5 Ma and +40 m at 10 and 15 Ma. A straight blend gives +4 m at 5.5 Ma and +8 m at 6 Ma, removing the lake under the normal land test. See [Miocene palaeogeography](https://doi.org/10.1029/2021PA004298), [Palcu et al. (2021)](https://www.nature.com/articles/s41598-021-91001-z) and the [Messinian water budget](https://www.sciencedirect.com/science/article/pii/S0025322716300743) for regional context.

[The correction](paratethys.py) traces the enclosed low terrace at or below 40 m from a seed near 51° E, 40° N. Only the connected cells in this sector are lowered to the map's zero water datum. Deeper cells retain their elevation. The procedure sets an approximate footprint. Water depth, changes in lake level and links across the wider Eastern Paratethys remain unresolved. Global sea level is unchanged. The 5–6 Ma reconstructions inherit the corrected 10 Ma terrain.

Rebuild the two anchors first if changing the correction. The installer verifies the regular surface bakes, generates topography and climate maps, clears continent picking over water and refreshes the outlines. Political boundaries stay in place.

```powershell
py -3.14 texture_generator/timeline.py --ages 10 15 --jobs 2
py -3.14 texture_generator/install_paratethys.py
```

Rebuild each age, review the results and install locally. The examples below use the original fixed-camera comparison at 5.5 Ma as an additional control.

```powershell
$ages = 5.16, 5.33, 5.34, 5.44, 5.5, 5.56, 5.59, 5.8, 6
py -3.14 texture_generator/build_reconstruction.py --age 5.5 --background-only
foreach ($age in $ages) { py -3.14 texture_generator/build_reconstruction.py --age $age }
py -3.14 texture_generator/review_topography.py --series $ages --references 15 20 --out texture_generator/output/reconstructions/messinian.html
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/reconstructions/messinian.html
foreach ($age in $ages) { py -3.14 texture_generator/build_reconstruction.py --age $age --install }
node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs
```

## Install a reviewed date

The runtime files are included in the checkout. Use the following commands from the repository root only to reinstall the reviewed bakes after a change. Each requires a complete local candidate folder.

```powershell
py -3.14 texture_generator/build_reconstruction.py --age 5.5 --install
py -3.14 texture_generator/build_reconstruction.py --age 6 --install
node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs
```

The installer checks the scheduled GPlates ID, source dates, sea level and event settings against `bake.json`. It checks dimensions and hashes for all 23 assets per date before copying them into the [runtime layout](../scripts/texture_layout.py). It accepts older candidate paths, skips identical files and verifies the installed hashes. The 8K masters, source grids and previews stay in the local output folder.

## Review a candidate

Open [127Ma/review.html](output/reconstructions/127Ma/review.html) from File Explorer after the example build. Use the arrows to compare **125 Ma → 127 Ma → 130 Ma** at the same camera angle. Try the South Atlantic rift, island chains in the Tethys and the northern polar margin. The globe supports all four map types, political boundaries and continent outlines. The flat map also works without WebGL. All 27 images and the renderer are embedded. The optional [validation dashboard](output/reconstructions/validation/index.html) needs the neighbouring PNGs.

## Compare a series

Open the [series viewer](output/reconstructions/index.html) from File Explorer after building the series. Use the arrows to step through the candidates at a fixed camera angle. **Include reference frames** adds their neighbouring application maps and any extra ages requested with `--references`. **4K comparison** opens the selected candidate with its two source frames in a new tab. Keep the candidate folders beside the series page so these links work. The series itself embeds the medium (2K) maps for offline use.

The first batch uses candidate IDs 112 through 121 in the order below. The earlier 127 Ma example uses 111. To rebake one of the ten, give its existing ID, for example `--age 201 --index 119`. The 21 ka and 300 Ma maps are existing references. The 5.5 Ma candidate includes a regional lowstand. Other candidates show background conditions estimated from adjoining time slices.

Rebuild the combined page from completed candidates and check its texture routing from the repository root.

```powershell
py -3.14 texture_generator/review_topography.py --series 1 2 4 5.5 6 56 66 201 252 444 --references 0.021 300
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/reconstructions/index.html
```

## Messinian lowstand at 5.5 Ma

On **Last 6 Ma**, the **Regional events** layer outlines the affected Mediterranean from 5.60 through 5.33 Ma. The line follows the basin before drawdown. It encloses exposed shelves and surviving lakes, then the refilled sea at the last step. The [catalogue](../data/regional-events.json) sets this window separately from the historical interval and gives the card an observation for each map. Comparing 6 or 5 Ma keeps the card and camera in place and hides the outline.

After rebuilding any of these maps, run `py -3.14 texture_generator/regional_footprints.py --event messinian` from the repository root with the 8K bake outputs available. The [exporter](regional_footprints.py) repeats the connectivity calculation and checks the baked land masks. On refilled maps it closes Gibraltar only in the temporary grid used to trace the basin. The six Last 6 Ma views share the 5.5 Ma outline to avoid jitter. The exporter rejects a change affecting over 1% of its area. Deep time can show the 5 Ma map between exact dates, so it has a separate mask for that geography.

The [event textures](../textures/events/messinian/) are cropped greyscale PNGs. Each pixel encodes signed distance from the edge, with two grey levels per 8K grid cell. Values of 128 and above are selectable. The [shader](../js/regions.js) uses the same pixels to draw the line and fade a glow outwards. The halo stays outside the hit area. All quality tiers use the same masks.

The [4K viewer](output/reconstructions/5.5Ma/review.html) opens over the Mediterranean. **Same age without drawdown** (formerly **Before drawdown**) links to the [unmodified 5.5 Ma interpolation](output/reconstructions/background/5.5Ma/review.html) at the same camera angle. For an earlier sea use 6 Ma. In the combined viewer select **5.5 Ma · Messinian lowstand**, enable **Include reference frames** and use the **Mediterranean** camera preset to compare 5, 5.5 and 6 Ma.

The frame represents a lowstand near 5.5 Ma. [García-Castellanos et al. (2025)](https://doi.org/10.1126/sciadv.ads9752), reference run M0 at 5.546 Ma, gives levels of −1,795 m in the west and −1,664 m in the east. Water levels varied over time. Other estimates differ, especially in the west, as illustrated by [the chlorine isotope reconstruction](https://doi.org/10.1038/s41467-024-53781-6). The timing, shoreline and amount of exposed land here are scenario-dependent.

The [regional modifier](messinian.py) closes the shallow Gibraltar gateway with an approximate sill. It finds connected Mediterranean water in the interpolated PaleoDEM and assigns the two levels across the Sicily divide. The model supplies the water levels. The basin relief comes from PaleoEarth's 5 and 10 Ma sources. The modifier does not simulate river incision, sediment redistribution or changes in climate.

- In `geography.npz`, `elevation` remains relative to the global ocean. The additional `water_level` grid is zero outside the affected basin and negative inside. The land test is `elevation > water_level`. The 8K pass repeats the connectivity test on the final terrain.
- The surface uses the exposed bed for normals and a procedural mix of bare sediment and salt. The topographic key adds a separate scale for exposed terrain below global sea level. Water depths use the local water surface. The two climate maps use the revised coastline with the original climate fields.
- The scenario and the fraction of previously submerged basin area exposed by drawdown are recorded in `bake.json`. This fraction is area-weighted and excludes the small gateway sill.

To reproduce the comparison, build the same-age background first so the event viewer can link to it. Then rebuild the series with the command above. These commands produce offline files. Review them before running the installer. The lowstand assumes zero global sea-level offset.

```powershell
py -3.14 texture_generator/build_reconstruction.py --age 5.5 --index 115 --background-only
py -3.14 texture_generator/build_reconstruction.py --age 5.5 --index 115
py -3.14 texture_generator/build_reconstruction.py --age 6 --index 116
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/reconstructions/5.5Ma
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/reconstructions/6Ma
```

## Build from the repository root

Use the generator's existing Python packages and working files. The native GPlates command line is the only additional program. This was tested with GPlates 2.5.0 and the Scotese model bundled in its GeoData. No network connection or separate pyGPlates installation is required.

```powershell
py -3.14 texture_generator/validate_reconstruction.py
py -3.14 texture_generator/build_reconstruction.py --age 127
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/reconstructions/127Ma
```

The first command is an optional benchmark. The second runs the entire candidate build, including the 4K review page. Choose a new age strictly between 0 and 540 Ma, such as `--age 201.3`, or rebuild a scheduled GPlates age under its own ID. Only regular PaleoDEMs anchor reconstructions. An existing grid age can be evaluated with `validate_reconstruction.py --ages 125`.

- Set `GPLATES_EXE` to an executable path if GPlates is outside PATH and the default Windows installation. Set `PALEOMAP_MODEL` to the directory containing `PALEOMAP_PlateModel.rot`, `PALEOMAP_TerranePolygons.gpmlz` and `PALEOMAP_PoliticalBoundaries.gpmlz` if needed. The default is `GeoData/FeatureCollections/AltPlateReconstructions/Scotese_PALEOMAP_GlobalPlateModel` beside the executable.
- The example uses candidate ID 111. The builder reuses the scheduled ID or the ID in a completed bake. For a new folder it chooses an ID above the scheduled and completed candidates. Assign distinct IDs with `--index` if preparing multiple candidates concurrently. No candidate becomes active automatically.
- Default sea level comes from the signed source heights. Use `--sea-level 10` to raise it another ten metres or `--sea-level -10` to lower it. This is a uniform offset, applied before mask generation.
- Preserve manual [overrides](overrides/README.md) in `texture_generator/overrides/127Ma/`. Rerunning the same candidate replaces generated files. For an age between 0 and 5 Ma, retain the staged modern ice mask under `output/timeline/0Ma/masks/ice.png`.
- Regenerate only the viewer with `py -3.14 texture_generator/review_topography.py --candidate texture_generator/output/reconstructions/127Ma`. It verifies candidate hashes before embedding the files.

## Outputs and interpretation

Each folder in `output/reconstructions/` contains the following files.

- `geography.npz` holds the north-up 3600 × 1800 signed elevation in metres and the source land/water disagreement grid, before 8K paint edits. Temperature (°C) and total precipitation (mm/day) use a 720 × 360 grid. Plate IDs and conflict flags use 1800 × 900. All three are equirectangular with the western edge at 180°W and cell-centred samples. Plate ID −1 indicates no polygon.
- `masters/` and `masks/` contain the same 8K surface channels and eight reference masks used by the regular generator. `textures/` holds all 23 runtime assets. Private candidates retain their source IDs and recorded paths. Installation translates these to [age-labelled files](README.md#runtime-texture-names) across all layers, including the seven `detailOnly` dates in `recent`. The completed `bake.json` records the model, settings, ages, coverage and file hashes.
- `review.html` compares the candidate with the two current application frames. `bake.json` is a record of this experiment, separate from the application's frame manifest.

## How the reconstruction works

1. GPlates reconstructs PALEOMAP terrane polygons and political boundaries at the target age, anchored on plate 0. For every plate in the rotation file it also reconstructs three orthogonal basis vectors at each of the three ages. Their columns give the equivalent finite rotation matrix. The reconstruction engine handles the plate hierarchy and switches in parent plate.
2. A target position on plate *p* samples the source at **R(source, p) × R(target, p)ᵀ × position**. This inverse mapping avoids gaps from forward-splatting a raster. It uses short spherical arcs, wraps longitude and handles pole-enclosing rings. Smaller terranes take precedence in overlaps. A smoothed rotation field bridges narrow gaps and tapers toward fixed geographic samples in unmapped areas.
3. The two neighbouring grids can disagree with the motion model. Compare their local elevation and land/water mismatch at zero, half and full motion, favouring the model in a tie. Smooth the resulting weights and adjust sample locations before interpolating heights. This is a visual approximation. The original GPlates rotations remain available through `Model.stage(source, target, plate_id)` for known plate IDs.
4. Transport annual climate fields and available ice masks using the same sample locations. The original surface shader, thematic palettes and shoreline tests use the shared terrain. Continent IDs come from the nearer transported categorical map, extended to uncovered land, with outlines regenerated from the result. Political lines are GPlates geometry. Segments without a plate assignment are omitted.

The plate model does not reconstruct vanished ocean crust everywhere. Terrain movement near boundaries is approximate, and interpolation can suppress small islands or smooth ridges. Climate and glaciation come from the adjacent time slices. New climate simulations, impacts, eruptions and other short-lived events require independent evidence. The 8K render size describes the texture grid, not the geological accuracy.

## Siberian Traps study

The app uses **Wider ash** on the 252 Ma surface (#120), the weathered flows at 251 Ma (#129) and subdued remnants at 250 Ma (#51). Only #120 and #129 are new. They have exact dates, with their own thematic maps, borders and continent layers. The shared #51 background also appears at 248 and 249 Ma. The regional layer highlights the mapped rocks only at 252, 251 and 250 Ma. Its comparison starts at 255 Ma and links to the existing end-Permian chapter.

[Open the local viewer](output/siberia/review.html) with the adjacent `assets` folder, or compare the [basalt sequence](output/siberia/comparison.png) and [252 Ma ash treatments](output/siberia/ash-comparison.png). The viewer uses the app's Three.js lighting and regional outline shader. Select an age or step with ← and →. At 252 Ma choose **Regional ash** or **Wider ash** and press Space to compare with bare basalt. Selecting **Original** switches the comparison back to original versus basalt. The 255 Ma reference predates the main eruptions. **Rock outline** follows the mapped rocks at 252, 251 and 250 Ma independently of the visible ground cover.

The [study](study_siberia.py) reads original 8192 × 4096 masters from `output/reconstructions/{252,251}Ma` and `output/timeline/250Ma`. It writes separate masters, the three quality tiers, cropped material weights, outline masks and provenance in `output/siberia`. Build any missing original reconstructions first with `py -3.14 texture_generator/build_reconstruction.py --age 251` or the equivalent for 252 Ma. Use the same GPlates installation and PALEOMAP model for both. The viewer reads the original 250 Ma surface from `output/timeline/textures` so local installation preserves the comparison.

```powershell
py -3.14 texture_generator/study_siberia.py
py -3.14 texture_generator/study_ash.py
py -3.14 texture_generator/review_siberia.py
```

After review, run `py -3.14 texture_generator/install_siberia.py` from the repository root. This replaces the ordinary GPlates installation step for both dates. It verifies source bakes, model terrain, master inputs and selected JPEGs before installing 55 runtime assets and three outline masks. The 252 Ma surface takes its normals from the rock study. At 250 Ma only the nine surface files change. Rerun this installer after replacing the baseline 250 Ma surface. To refresh just the outlines use `py -3.14 texture_generator/regional_footprints.py --event siberian-traps`. It pads the plate-specific fields to the same 832 × 416 crop without resampling.

The largest present-day Siberian extrusive polygon in GPlates 2.5.0 comes from the Johansson v2 [EarthByte Volcanic Provinces compilation](https://www.earthbyte.org/gplates-2-5-software-and-data-sets/) ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)). The runtime outlines are rotated, simplified and rasterised. The bundled dataset credits [Johansson et al. (2018)](https://doi.org/10.1029/2017GL076691), [Bryan & Ernst (2008)](https://doi.org/10.1016/j.earscirev.2007.08.008) and [Courtillot & Renne (2003)](https://doi.org/10.1016/S1631-0713(03)00006-3). The survey located it on PALEOMAP plate 401. Each bake records its source feature ID and file checksum. The mapped extent is a guide subject to erosion and burial. See [field geology](https://doi.org/10.1126/sciadv.1500470) and [eruption timing](https://doi.org/10.1038/s41467-017-00083-9).

The [material](basalt.py) samples a fixed pattern in kilometres relative to 57.5° N, 44° E on the 252 Ma globe. The 8K master spacing there is about 4.9 km north–south and 2.6 km east–west. Edit `SHEETS` for illustrative flow geometry and `WEATHER` for the degree of weathering and ground cover. Their values are artistic choices. The [Tunguska plant record](https://www.frontiersin.org/journals/earth-science/articles/10.3389/feart.2021.635179/full) cannot constrain the percentage of exposed rock at these ages. There is no incandescent lava.

### Ground ash at 252 Ma

The [ash study](study_ash.py) writes two separate diffuse and roughness treatments to `output/siberia/ash`. Both reuse the 252 Ma basalt normals and outline. For ash adjustments rerun only the last two commands. The review script also works with a fresh basalt study before the ash directory exists.

The sample map uses Kotuy E and Angara C from [Black et al. (2015), tables 1 and 2](https://doi.org/10.1130/B31108.1), rotated on plate 401. The deposits could record airborne fallout or ground-hugging currents. [Field observations from northwestern Siberia](https://www.sciencedirect.com/science/article/pii/S0031018215002230) show substantial local variation. [Grasby et al. (2011)](https://www.nature.com/articles/ngeo1069) considered westerly transport of coal fly ash. The study adopts the direction as a visual hypothesis. Those particles cannot establish the extent of visible volcanic ash.

`PULSES` defines six hypothetical deposits and three additional broad ones in the wider version. The fans spread and thin downwind, following a general [ashfall pattern](https://www.usgs.gov/media/images/thickness-ash-and-larger-sized-particles-within-20-40-km). Seeded variations, relative elevation and slope break up the surface. The weight excludes water, ice and fully exposed basalt and decreases under snow. The map compares the two illustrations at 10% blend weight. For each outer edge texel at that threshold the script finds the nearest point on the rasterised rock outline by great-circle distance and reports the largest gap. These distances describe the rendering. No deposit thickness, vent locations or fallout limits can be inferred from them.

## Validation

The default experiment withholds ten PaleoDEMs in turn. It predicts each from the surrounding 5 Ma frames before reading the withheld terrain. The resulting 10 Ma spans are wider than the usual 5 Ma gap for a new frame. The dashboard compares a geographic blend, the rotation field and the adjusted field.

Land/water disagreement and absolute elevation error use spherical area weights. Coast error samples land cells adjacent to water in four directions. The distance is the nearest great-circle distance to a shoreline cell on the opposite map in both directions. Each shoreline sample receives one vote. Inland water and small islands are included. Differences from the source series measure consistency, not true palaeogeographic error.

Run `py -3.14 -m unittest discover -s texture_generator -p "test_*.py"` to check projection, registration, polar closure, time selection, material synthesis and the native equivalent-pole comparison. Native integration tests skip if GPlates or its PALEOMAP model is missing.

## Sources

Scotese, C. R. (2016). [PALEOMAP PaleoAtlas for GPlates and the PaleoData Plotter Program](https://www.earthbyte.org/paleomap-paleoatlas-for-gplates/), PALEOMAP Project. The model files remain in the local [GPlates](https://www.gplates.org/) installation. See the [generator notes](README.md) for Scotese and Wright's PaleoDEMs, temperature and precipitation sources, modern imagery and their limitations.
