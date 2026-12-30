# Irregular ages with GPlates

Baking creates local candidates. The [application schedule](../data/frames.json) includes two of them, the **5.5 Ma Messinian lowstand** (115) and its **6 Ma comparison** (116). Both use the 5 and 10 Ma PaleoDEMs. Other candidates stay offline. The regular and LGM generators leave these two dates alone.

In the app, click the displayed age and enter `5.5 Ma`. Centre the Mediterranean, focus the Deep time slider and press Left to see 6 Ma. Press Right twice to step through 5.5 to 5 Ma. The two added maps appear only at their exact dates. Nearby selections such as 5.49, 5.51 and 6.01 Ma still show 5 Ma. The existing Late Neogene text covers the interval. There are no gauge readings for 5.5 Ma.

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
- `masters/` and `masks/` contain the same 8K surface channels and eight reference masks used by the regular generator. `textures/` holds all 23 runtime assets. New candidates follow the application's `deep_time` layout. Earlier private candidates keep their original paths when rebuilt or reviewed. The completed `bake.json` records the model, settings, ages, coverage and file hashes.
- `review.html` compares the candidate with the two current application frames. `bake.json` is a record of this experiment, separate from the application's frame manifest.

## How the reconstruction works

1. GPlates reconstructs PALEOMAP terrane polygons and political boundaries at the target age, anchored on plate 0. For every plate in the rotation file it also reconstructs three orthogonal basis vectors at each of the three ages. Their columns give the equivalent finite rotation matrix. The reconstruction engine handles the plate hierarchy and switches in parent plate.
2. A target position on plate *p* samples the source at **R(source, p) × R(target, p)ᵀ × position**. This inverse mapping avoids gaps from forward-splatting a raster. It uses short spherical arcs, wraps longitude and handles pole-enclosing rings. Smaller terranes take precedence in overlaps. A smoothed rotation field bridges narrow gaps and tapers toward fixed geographic samples in unmapped areas.
3. The two neighbouring grids can disagree with the motion model. Compare their local elevation and land/water mismatch at zero, half and full motion, favouring the model in a tie. Smooth the resulting weights and adjust sample locations before interpolating heights. This is a visual approximation. The original GPlates rotations remain available through `Model.stage(source, target, plate_id)` for known plate IDs.
4. Transport annual climate fields and available ice masks using the same sample locations. The original surface shader, thematic palettes and shoreline tests use the shared terrain. Continent IDs come from the nearer transported categorical map, extended to uncovered land, with outlines regenerated from the result. Political lines are GPlates geometry. Segments without a plate assignment are omitted.

The plate model does not reconstruct vanished ocean crust everywhere. Terrain movement near boundaries is approximate, and interpolation can suppress small islands or smooth ridges. Climate and glaciation come from the adjacent time slices. New climate simulations, impacts, eruptions and other short-lived events require independent evidence. The 8K render size describes the texture grid, not the geological accuracy.

## Validation

The default experiment withholds ten PaleoDEMs in turn. It predicts each from the surrounding 5 Ma frames before reading the withheld terrain. The resulting 10 Ma spans are wider than the usual 5 Ma gap for a new frame. The dashboard compares a geographic blend, the rotation field and the adjusted field.

Land/water disagreement and absolute elevation error use spherical area weights. Coast error samples land cells adjacent to water in four directions. The distance is the nearest great-circle distance to a shoreline cell on the opposite map in both directions. Each shoreline sample receives one vote. Inland water and small islands are included. Differences from the source series measure consistency, not true palaeogeographic error.

Run `py -3.14 -m unittest discover -s texture_generator -p "test_*.py"` to check projection, registration, polar closure, time selection, material synthesis and the native equivalent-pole comparison. Native integration tests skip if GPlates or its PALEOMAP model is missing.

## Sources

Scotese, C. R. (2016). [PALEOMAP PaleoAtlas for GPlates and the PaleoData Plotter Program](https://www.earthbyte.org/paleomap-paleoatlas-for-gplates/), PALEOMAP Project. The model files remain in the local [GPlates](https://www.gplates.org/) installation. See the [generator notes](README.md) for Scotese and Wright's PaleoDEMs, temperature and precipitation sources, modern imagery and their limitations.
