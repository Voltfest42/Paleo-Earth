# Recent ice, coastlines and climate

The [surface review](RECENT_SURFACES.md) uses these fields to generate diffuse, normal and roughness maps. The [recent thematic maps](RECENT_MAPS.md) reuse the terrain and coastline masks and sample the annual climate fields directly.

The first stage of recent-past reconstruction builds the geographic masks and annual climate fields needed for surface painting. All ages here are **integer years before present**. For example, 21,000 BP corresponds to 0.021 Ma on the main timeline.

## Review on this computer

Open [review.html](output/recent/etopo-beyer/2048/review.html) from File Explorer after the build. The maps are embedded in the page. It opens at the Last Glacial Maximum. Use **Compare today** to switch back and forth at the same scale. Step toward today to watch the ice margins in Canada and Scandinavia and the flooding of Beringia, the North Sea and the Sunda Shelf. Gold means newly exposed, ice-free land relative to the modern bedrock grid. The climate views display unsupported areas in grey.

The slider steps through the selected dates in order. Intervals vary. Dates between source snapshots are estimates. The page identifies the source dates or the younger maps used to estimate older conditions. It does not publish assets, change frame IDs, add downloads to the globe or modify the existing 21 ka event.

## Build from the repository root

Use the [texture generator environment and modern inputs](README.md). Double-click `texture_generator/fetch-recent.cmd` to retrieve the additional inputs once. The launcher checks completed files and saves status in `texture_generator/sources/recent/download-status.txt`. To retry only the NOAA grid, use `texture_generator/fetch-terrain.cmd`. Keep the window open through verification. The default inputs take about 2 GB in the ignored sources directory. The regular builder never connects to a server.

```powershell
py -3.14 texture_generator/build_recent.py --width 2048 --save 0 6000 9000 12000 15000 18000 21000 24000 26000 27000 32000 46000 64000 80000 100000 120000 140000 400000 630000 1000000 2580000
py -3.14 texture_generator/build_recent.py --width 8192 --ages 21000 --save 21000
py -3.14 -m unittest discover -s texture_generator -p "test_recent.py"
```

With no `--ages`, the builder uses all 230 dates in the application schedule, from today through 2.58 Ma. The optional PMIP input still ends at 26 ka. To evaluate an arbitrary age, use e.g. `--ages 0 11700 21000`. The output directory is `texture_generator/output/recent/etopo-beyer/<width>/`. Each build replaces the review and validation report for that source selection and width. Only requested `--save` dates are written to compressed NumPy archives. Previously exported arrays stay on disk. Check the current report for the dates produced by this run.

## Reading the fields

Use `recent.Reconstruction(width).at(years_bp)` or load a saved archive with `numpy.load(path, allow_pickle=False)`. Grids are equirectangular, north up, with pixel centres between −180° and +180° longitude. The first and last columns are neighbours.

| Field | Interpretation |
| --- | --- |
| `years_bp` | Scalar age in the saved archive |
| `elevation_m` | Signed relief for the renderer. Positive values include grounded ice surfaces. Dry sub-sea basins retain a positive land flag. |
| `land`, `ice`, `floating_ice` | Land includes grounded ice. Ice includes estimated floating shelves. Open water is the complement of both land and ice. |
| `ice_surface_m` | Estimated surface height over ice, zero elsewhere. This is distinct from thickness. |
| `common_land`, `new_land` | Mutually exclusive masks that together cover ice-free land. They compare with the modern terrain. |
| `satellite_support` | Subset of common land also dry on the app's original modern grid, excluding modern and reconstructed glacier cover. Use it as the maximum extent of the modern colour layer. Repaint shelves and deglaciated areas procedurally. |
| `temperature_c`, `precipitation_mm_year` | Annual fields, 720 × 360 independent of terrain resolution. |
| `climate_support` | True where both climate fields are supported at the source dates. Other values are numerical extensions for interpolation. Mask them when displaying climate. |

The validation report includes source hashes, brackets, mask areas weighted by spherical cell area and sample windows. Area estimates describe these maps and depend on resolution. Only builds including both 0 and 21000 run all regional comparisons.

## Data and limits

- [NOAA ETOPO 2022](https://doi.org/10.25921/fd45-gt74) supplies modern **bedrock** at 60 arc seconds. Use the [GeoTIFF](https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/60s_bed_elev_gtif/) or the equivalent THREDDS NetCDF. Partial transfers remain separate because these are different file formats. No plate rotation is applied.
- [Spratt and Lisiecki (2016)](https://doi.org/10.5194/cp-12-1079-2016) supply the global sea-level reference through 798 ka. The [6–26 ka table](recent_sea_level.csv) and [27–100 ka continuation](recent_sea_level_27_100.csv) retain the NOAA short-stack central estimates at 1,000-year intervals. The [101–798 ka continuation](pleistocene_sea_level.csv) uses the same short stack through 430 ka and the long stack from 431 to 798 ka. Keeping them separate preserves the original file hash on the approved younger bakes. A simple illustrative ramp joins −4.01 m at 6 ka to −1 m at 4 ka and 0 m today. The default model uses a uniform shift over ocean-connected terrain. It omits regional relative sea level, local crustal rebound and evolving inland lake levels. Treat fine coastal details as approximate.
- [University of Toronto](https://www.atmosp.physics.utoronto.ca/~peltier/data.php) supplies the 1° ice thickness series. The archive filename says ICE-6G_C and the NetCDF Model attribute says **ICE-6G_D**. We identify the input by checksum and record the header in the report. Cite [Argus et al. (2014)](https://doi.org/10.1093/gji/ggu140), [Peltier et al. (2015)](https://doi.org/10.1002/2014JB011176) and see [Peltier et al. (2018)](https://doi.org/10.1002/2016JB013844). A simple flotation test estimates grounded and floating cover. The review does not model seasonal sea ice.
- [Beyer et al. (2020)](https://doi.org/10.1038/s41597-020-0552-1), distributed in [pastclim's Figshare package](https://doi.org/10.6084/m9.figshare.19723405.v1), provide 72 terrestrial snapshots at 0.5° from today through 120 ka. See also [pastclim](https://doi.org/10.1111/ecog.06481). Land ice uses biome class 28. Beyond 26 ka, the climate and biome fields are 2,000 years apart. The ice thickness grid has 1,000-year spacing between 21 and 32 ka, then 2,000-year spacing. Margins interpolate signed distances between snapshots. South of 60°S the thickness model supplies the changing margin. Modern permanent snow and relief use the generator's existing Blue Marble and GEBCO inputs. No high-resolution ice measurement is implied by an 8K output.
- Annual BIO1 and BIO12 anomalies are applied to the project's modern climate baseline. Newly exposed cells use absolute reconstructed climate where available. The optional Beyer companion topography has an index axis without verified calendar ages and is unused. Climate support is limited over ice and oceans. The surface stage uses the reconstructed vegetation and fades modern colour to zero at 100 ka. Event-specific retouching is separate.

Where both coarse maps already indicate ice, a modern satellite pixel can still show a fjord or narrow channel. The generator lets the reconstructed ice cover these gaps if modelled thickness has increased by more than 100 m. This threshold is a visual approximation. It preserves current detail at zero change.

## Older Pleistocene estimates

The last dated climate, biome and ice grids in this workflow are at **120 ka**. The next 109 frames use regional and global histories to choose younger spatial patterns. Their ice margins, vegetation and exposed shelves are illustrations of changing glacial conditions. An 8K output cannot establish the exact position of a glacier, coast or habitat.

The [regional table](pleistocene_volume.csv) contains every tenth sample from [Bintanja and van de Wal (2008)](https://doi.org/10.1038/nature07158), archived by [NOAA](https://doi.org/10.25921/revb-da37). It gives 1 ka samples of temperature anomaly over northern land, Eurasian and North American ice volumes in metres of sea-level equivalent, and sea-level fall. For dates older than 798 ka the modelled fall changes sign to give elevation relative to modern sea level. The two sea-level records have different uncertainties and can disagree around the join.

1. For each northern sector, integrate the Toronto thickness above its modern value over 0–21 ka with cell-area weights. Match the sector's modelled ice volume as a fraction of its own 21 ka value to the corresponding fraction on this growth curve. Cap growth at the reference maximum. Use the resulting dates for both thickness and signed margin distance. The weights change gradually near the Atlantic and the Bering Strait.
2. Elsewhere, including Antarctica, match sea-level fall to a younger date on the 0–21 ka curve. Independently estimate the climate analogue from 65% relative sea-level fall and 35% relative northern land cooling, each scaled to the 21 ka reference and bounded to 0–1. Use that date for temperature, precipitation and vegetation. These weights are visual choices. Northern temperatures are never applied as global temperature changes.
3. Use sea level for the **requested** date on the modern ETOPO bed. The method cannot reconstruct tectonic changes, regional rebound, glacial erosion or migration of rivers and lakes. Distinct glaciations may share similar shapes. The coarse sampling can miss short advances and retreats.

The diagnostic report and each older bake include an `analogue` object with the input values and chosen spatial dates. Only the surface, its picking IDs and the continent outlines use this reconstruction. The thematic maps and gauges retain their own source schedules.

## Optional input checks

`--paleo-dem` explicitly selects the older, coarser 0 Ma PaleoDEM for testing. It estimates sub-grid slopes inside the shallow 40 m contours to reduce abrupt shelf exposure. Results are written under `paleodem-beyer` and kept separate from NOAA builds.

For a separate experimental [PMIP4 ICE-6G_C](https://pmip4.lsce.ipsl.fr/doku.php/data:ice_ice6g_c) comparison, run `recent_sources.py --pmip` and `build_recent.py --pmip` from this folder. The 48 published 10-minute epoch files are checked against [ice6g.md5](ice6g.md5). This path uses relative changes in topography outside ice and model surface heights over ice. The global curve is then informational only. The optional archive was unavailable during the initial build, so this path has only synthetic test coverage.
