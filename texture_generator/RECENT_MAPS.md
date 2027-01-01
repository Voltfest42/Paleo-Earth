# Quaternary topography, temperature and rainfall

Open **Map Type** in the local app and choose **Last 100 ka**, **Last 500 ka** or **Last 6 Ma** on the timeline. Each map selects the nearest available reconstruction. The **Globe** date identifies a different displayed age, with midpoint ties going to the older frame. Text, events and gauges retain the selected age. When **Estimated globe** appears within the Quaternary, the map uses younger ice or climate patterns as analogues.

Try 12.5 ka on Last 100 ka. The surface and topography both show 12.5 ka. Temperature and rainfall show 13 ka, with the 13 ka shoreline and continent outlines. At 21 ka every recent view uses the same date. The [separate glacial event](LGM.md) remains available on Deep time.

## Sample counts per quality tier

| Selection | Surface | Topography | Temperature | Rainfall |
| --- | ---: | ---: | ---: | ---: |
| Last 100 ka | 111 | 77 | 62 | 62 |
| Last 500 ka | 121 | 121 | 116 | 116 |
| Last 6 Ma, through 2.58 Ma | 93 | 93 | 93 | 93 |
| Distinct Quaternary dates | 230 | 196 | 181 | 181 |

The zoom levels share dates. The [manifest](../data/recent-frames.json) stores integer years BP. The map schedules are subsets of the surface schedule so each map can use the existing land mask, continent IDs and outlines. Political borders use the modern reference. Each thematic frame loads one JPEG, with at most one adjacent date prefetched from that map's current zoom level. Deep time skips all recent assets. Last 6 Ma then uses the separate [Pliocene climate series](PLIOCENE.md) on 5 Ma relief, the 5 Ma reference and the exact Messinian and 6 Ma reconstructions.

## Sources and interpretation

See [recent geography](RECENT.md) for the source archive, citations, regional ice method and sea-level series. See [the main maps](README.md#topography-and-climate-maps) for the fixed colour keys and units.

- **Topography** uses the surface reconstruction at 8192 × 4096. It starts with NOAA ETOPO 2022 bedrock relative to the sea level for the date. Grounded ice contributes its estimated surface height. Floating shelves retain seabed depth relative to sea level. The same enclosed-basin conventions as the surface keep the land mask aligned. This approximates changing seas without local glacial rebound or evolving bedrock. Through 120 ka the sequence retains all whole-millennium dates in the Toronto record. A half-millennium date is included when sea level changed by at least 5 m during the surrounding millennium. This adds ten samples from 8.5 to 17.5 ka.
- **Temperature** is mean annual surface temperature in °C. **Rainfall** is annual precipitation divided by 365, in mm/day including the water equivalent of snow. Ice-free land uses the 0.5° BIO1 and BIO12 grids from [Beyer et al.](https://doi.org/10.1038/s41597-020-0552-1). The 72 source snapshots run from 0 to 21 ka at 1 ka spacing, followed by 22 to 120 ka at 2 ka spacing. These maps use the annual values directly. The natural surface uses anomalies to guide the appearance of vegetation. The present-day maps can therefore differ between Deep time and the recent views.
- **Oceans, ice and gaps** need estimates. Neighbouring land cells help fill narrow coastal gaps. The remaining coverage uses a blend of the project's modern Scotese temperature and GPCP precipitation fields with the [glacial climate estimates](LGM.md) adapted from Kageyama et al. (2021), figures 2b and 6a. The blend follows sea-level fall at the climate date relative to 21 ka, clamped to 0–1. Regional thickness increases can strengthen the glacial contribution over ice. These estimates illustrate broad patterns. They cannot resolve individual storms, past ocean currents or local ice-sheet weather. Land and ocean are sampled separately in physical units before applying the 8K shoreline and palette.
- **Beyond 120 ka**, all maps share 109 dates from the [surface sequence](RECENT_SURFACES.md). Regional ice volume guides ice geometry. Climate uses a younger analogue from 0–21 ka, selected by relative sea-level fall (65%) and northern cooling (35%). Interpolation between the two bracketing climate grids fills fractional dates. Similar conditions can reuse similar patterns. Coastlines still use the sea level for the actual reconstruction date. Treat these frames as illustrations of glacial cycles.

## Global gauges

The three gauges use the selected year on all recent timelines, independently of the visible map. [Recent samples](../data/recent-gauges.json) are pairs of years BP and values in ppm or °C. The browser linearly interpolates each series separately. [Existing readings](../data/climate.json) at whole Ma and 21 ka take priority, including as interpolation endpoints. In particular, at 1 and 2 Ma the gauge retains the deep-time mean even if the corresponding map depicts a colder interval. Oxygen uses only the existing readings. Its curve cannot resolve glacial cycles.

- **Temperature** uses the 181 dated temperature fields before colour mapping. For each half-degree grid cell, the 8K shoreline gives the land fraction. The generator blends the land and ocean temperatures by that fraction and weights each latitude by its cosine. It linearly rescales the resulting means to agree with the existing Today and 21 ka gauges. The same limitations as the maps apply, including the use of younger analogues beyond 120 ka. After 2.58 Ma the series joins the 3 Ma reading.
- **CO₂** uses gas ages in the [Bereiter et al. (2015) Antarctic composite](https://doi.org/10.1002/2014GL061957) from [NOAA NCEI](https://www.ncei.noaa.gov/access/paleo-search/study/17975) ([dataset](https://doi.org/10.25921/n8y4-bp27), accessed 29 December 2026). BP refers to 1950. The app reserves zero for Today. Samples at 1 and 50 BP bridge to century steps through 100 ka and millennium steps through 800 ka. These are interpolated values, with variable spacing and uncertainty in the original records. From 800 ka the curve joins the existing 1 Ma reading.

To rebuild just the gauges, save the [NOAA composite](https://www.ncei.noaa.gov/pub/data/paleo/icecore/antarctica/antarctica2015co2composite-noaa.txt) in `texture_generator/sources/recent/` with its original filename. Use the same offline inputs and 8K surface bakes as the climate maps. Run `py -3.14 texture_generator/build_recent_gauges.py` from the project root and then the Node check below. This writes only the small runtime JSON. The source archive stays local.

## Rebuild

Start in the repository root with the [offline sources](RECENT.md) and [8K surface bakes](RECENT_SURFACES.md#build-and-install) available. The generator checks input hashes against each surface report and verifies the topographic land mask before downsampling. If a land edit changes the mask, reconcile it with the terrain before rebuilding.

```powershell
py -3.14 texture_generator/build_recent_maps.py --jobs 4
py -3.14 texture_generator/review_topography.py --recent
node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs
```

Use fewer workers on machines with less RAM. To update a subset, pass `--ages 0 21000 140000` in years BP. Use `--group climate` for both climate maps or `--group topography` for relief. The default builds all scheduled maps for the requested dates. The generator writes 4K, 2K and 1K JPEGs under `textures/<mode>/recent/{high,medium,low}` with suffixes such as `21000bp`. The 1,674 images use about 1.33 GiB in total.

Local reports under `texture_generator/output/recent/maps/{topography,climate}` record the surface report and land-mask hashes, sea level, palette, value ranges and climate source dates where applicable. These reports, source grids and the [offline comparison](output/recent/maps/review.html) stay outside the deployment. Open the comparison from File Explorer for 14 shared dates at 2K. Use the arrow keys to step between dates and Space to compare the last thematic map with the natural surface.
