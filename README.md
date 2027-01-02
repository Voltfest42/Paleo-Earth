# Paleo Earth — Journey Through Deep Time

**Live Application:** [https://paleo-earth.com](https://paleo-earth.com)

**Paleo Earth** is an interactive 3D WebGL paleogeography, paleoclimate, and paleontology web application that lets users explore **540 million years of Earth's history** across the entire Phanerozoic eon—from the Cambrian Explosion (`540 Ma`) and the assembly of Pangaea to the Mesozoic age of dinosaurs, the Cenozoic Ice Ages, and the Holocene (`0 Ma`).

![Paleo Earth Preview](og-preview.jpg)

---

## Key Features

- **Interactive 3D Paleoglobe (Three.js / WebGL):**
  - Explore 109 background reconstructions from 0 to 540 Ma, seven exact dates and seven extra dates on Last 6 Ma. Click the displayed age and enter `21 ka` to visit the [Last Glacial Maximum](texture_generator/LGM.md) or `0` to return to today. The [frame manifest](data/frames.json) controls chronological order.
  - Enter `5.5 Ma` for the [Messinian lowstand](texture_generator/RECONSTRUCTION.md#messinian-lowstand-at-55-ma). Centre the Mediterranean. Switch to Deep time and focus the slider. Step left to 6 Ma or right to 5 Ma to compare shorelines. Topography distinguishes exposed seabed from the water that remained. The Late Neogene article provides broader context. Gauges show a dash at 5.5 Ma because there is no reading for this date.
  - Enable **Layers → Regional events** and select **Browse events**. **On this globe** finds a highlighted place at the selected age. **All events** jumps to a featured date, even from a shorter time scale. Selecting a list entry pauses playback and brings the site into view. Drag to take over. On a small screen, use the chevron to expand the card.
  - Select **Chicxulub impact** or **Deccan Traps** to compare 67, 66 and 65 Ma. At 66 and 65 Ma, switch between the two sites from either card. The date, map and K–Pg article stay in place. Only the 66 Ma map shows the brief impact winter.
  - Choose **Siberian Traps** to compare northern Pangaea at 255, 252, 251 and 250 Ma. Look for dark basalt and pale ash on Surface at 252 Ma. Follow the remaining rocks as they weather and open the Permian–Triassic mass extinction article from the card.
  - Compare the **Messinian salinity crisis** at 6, 5.5 and 5 Ma or scrub **Last 6 Ma** from 5.60 to 5.33 Ma. For the **Bering land bridge**, follow the shorelines from 21 to 10 ka on **Last 100 ka**. Compare 21 ka, 11 ka and Today. At 21 ka the card links to the Last Glacial Maximum article. Comparison buttons hold the camera still. Escape closes the card. Turning off the layer leaves the reconstructed terrain in place.
  - Toggle **Modern Political Borders** projected onto ancient continental plates to track where modern countries sat in deep time.
  - Toggle **Interactive Paleocontinents** with outline overlays and real-time hover identification for ancient and modern landmasses (*Pangaea, Gondwana, Laurasia, Laurussia, Laurentia, Baltica, Siberia, Indian Subcontinent*, and modern continents).
  - Diffuse and OpenGL normal maps use matching widths of 4096, 2048 and 1024 pixels on High, Medium and Low. Surface roughness widths are 2048, 1024 and 1024. The surface uses normal strength 2.0.
  - **Topography**, **Temperature** and **Rainfall** each replace the surface with a single diffuse texture. Fixed scales show elevation and ocean depth, annual mean temperature or daily precipitation averaged over the year. Both climate maps trace the reconstructed coastline and have separate land and sea colour keys. Choose **Surface** under **Map Type** to restore the natural globe.
  - **Layers** lets you combine political borders and paleocontinents. **Gauges** lets you show oxygen, carbon dioxide and global temperature individually. Counts show how many items are active. Changes to the map or timeline preserve these selections.
  - **Settings** and **About & Credits** sit at the bottom right of the globe. Choose **Start Tour** in Settings to replay the introductory tour.
- **Geologic Time Scale (GTS) Scrubber & Keyframe Engine:**
  - Choose **Deep time**, **Last 6 Ma**, **Last 500 ka** or **Last 100 ka**. The regular steps are 1 million, 10,000, 1,000 and 100 years respectively. Ma means millions of years ago and ka means thousands. Use the magnifiers for adjacent scales or **Full timeline** to zoom out. The selected date stays fixed whenever it fits, otherwise the new view starts at its oldest date.
  - Click the age to enter a date such as `14,500 years`, `8.2 ka` or `2.5 Ma`. Dates between ticks are preserved. Arrow keys move to the next tick or reconstruction. Left moves into the past and right toward today. Click the active playback button to pause. One full pass takes 24 seconds in either direction.
  - The ribbon uses [ICS divisions](https://stratigraphy.org/ICSchart/ChronostratChart2024-12.pdf) appropriate to the visible time span. The colored periods are clickable. The selected age drives the summary and chat context independently of the available globe frames.
  - The **Globe** date appears when the rendered map represents another age. A finer timeline does not imply a new coastline, ice extent or climate simulation at every step.
  - All four maps use [recent reconstructions](texture_generator/RECENT_MAPS.md) through 2.58 Ma on the three zoomed timelines. Last 100 ka offers 111 surfaces, 77 topographic maps and 62 dates each for temperature and rainfall. From 120 ka to 2.58 Ma the **Estimated globe** label flags the use of younger ice and climate maps as analogues. Deep time uses its own age-labelled reconstructions. Zooming or changing maps preserves the selected age.
  - **Last 6 Ma** adds [12 Pliocene surface and climate maps](texture_generator/PLIOCENE.md) between 2.6 and 4.5 Ma. They use the 5 Ma terrain. Try 2.7 and 2.8 Ma over northern North America. From 6 Ma, move towards today through 5.59, 5.56 and 5.5 Ma to see the sea retreat. Compare 5.44 and 5.34 Ma with the refilled Mediterranean at 5.33 Ma. Arrow keys move in 10 ka steps here.
- **Paleoclimate Gauges ($\text{O}_2$, $\text{CO}_2$, Global Temperature):**
  - Gauges follow the selected date across all three recent timelines. **Gauge estimates** marks interpolated readings. The displayed map can have a different date. A dash indicates missing data.
- **Encyclopedia & Context-Aware AI Assistant:**
  - **Period Information Tab:** In-depth, illustrated articles covering Overview, Climate, Geography, Flora, Fauna, and evolutionary milestones, complete with lightbox-expandable paleoart and fossil photography from Wikimedia Commons.
  - **Ask Questions Tab:** A context-aware AI assistant powered by **AWS Lambda** and **Amazon Bedrock (Claude)** that anchors its answers to whichever geological era or extinction event the user is currently viewing on the globe.
- **Neural Text-to-Speech (TTS) Narration:**
  - Every summary card, encyclopedia article, and AI chatbot response can be read aloud using **Amazon Polly Neural Voices** (*Matthew* and *Joanna*), combining pre-synthesized static audio for instant wiki/summary playback with on-demand serverless synthesis for chat responses.

---

## Technical Architecture

### 1. Frontend & 3D Rendering Engine (`js/`)
The frontend is built with **native ES Modules** and **Three.js (`v0.168`)** via browser `<script type="importmap">`, requiring **zero bundler or build step**.

- **Custom GLSL Shader Pipeline ([`js/globe.js`](js/globe.js)):**
  - Extends Three.js's `MeshStandardMaterial` via `onBeforeCompile` to inject custom fragment shader stages directly into the PBR lighting pipeline:
    1. **Shadow-Lift Gamma Correction:** Applies a power curve (`GLOBE_SHADOW_LIFT_GAMMA = 0.80`) to diffuse albedo channels so deep topographic hillshade trenches remain legible under directional sunlight.
    2. **Political Border Compositing:** Samples a high-contrast border mask (`bordersMap`) and mixes crisp vector borders over the terrain.
    3. **Paleocontinent Outlines & Additive Hover Glow:** Samples `continentOutlineMap` and `continentIdMap` in the fragment shader, applying an additive highlight glow (`hoveredContinentUiColor`) to all pixels matching the currently hovered continent's RGB signature.
  - A secondary outer sphere mesh (`1.038×` radius, `THREE.BackSide`, additive blending) runs a custom vertex/fragment **Atmospheric Fresnel Shader** (`pow(1.0 - dot(vNormal, vViewDir), 2.8)`) to produce a physically inspired atmospheric limb glow.
- **GPU Texture Cache & Lookahead Preloader ([`js/globe.js`](js/globe.js), [`js/config.js`](js/config.js)):**
  - Manages a bounded **LRU GPU Texture Cache** (`TEXTURE_CACHE_SIZE = 16` full frames, where each frame comprises diffuse, normal, and roughness maps) and explicitly calls `.dispose()` on evicted Three.js textures to prevent WebGL VRAM exhaustion when scrubbing across the 4K frames.
  - Preloads one neighbouring frame in the direction of travel within the active schedule. During recent playback, a slow connection can skip intermediate samples to catch up with the current date.
- **Spherical UV Raycasting & Color-ID Picking ([`js/globe.js`](js/globe.js), [`js/app.js`](js/app.js)):**
  - Pointer movement casts a `THREE.Raycaster` ray against the visible side of the globe. [Regional events](js/regions.js) test that surface location against the same distance mask that the shader uses for the glowing outline. They take precedence over continent tooltips.
  - The `uv` coordinate is sampled against an offscreen 2D `<canvas>` holding the current time slice's `earth_continent_id_2k_<age>.png` map, using Euclidean RGB distance matching to identify and highlight ancient continents in $O(1)$ time without needing 3D polygon meshes for each time step.

### 2. Serverless Backend & Cloud Infrastructure ([`template.yaml`](template.yaml), [`lambda/handler.py`](lambda/handler.py))
- **Content Delivery & Security:**
  - Static assets, textures, images, and pre-baked audio are hosted in **private Amazon S3 buckets** (`BlockPublicAccess = true`) fronted by **Amazon CloudFront** using **SigV4 Origin Access Control (OAC)**, **Route 53** DNS, and **AWS Certificate Manager (ACM)** TLS certificates.
  - Environment-aware routing in [`js/config.js`](js/config.js) automatically directs `paleo-earth.com` to the Production API Gateway stage (`/prod`) and `dev.paleo-earth.com` / `localhost` to the Staging stage (`/staging`).
- **API Gateway & AWS Lambda ([`lambda/handler.py`](lambda/handler.py)):**
  - Defined as Infrastructure-as-Code via **AWS SAM** ([`template.yaml`](template.yaml)) running on **Python 3.11**.
  - **`POST /chat`**: Accepts the user's conversation history plus the active keyframe's `systemPromptContext`, constructs an era-grounded system prompt, and invokes **Claude** (via Amazon Bedrock / Anthropic API) to return paleontologically accurate responses.
  - **`POST /tts`**: Strips markdown formatting, chunks text safely under Amazon Polly's character limits, synthesizes neural speech via `polly:SynthesizeSpeech` (`Engine="neural"`, `OutputFormat="mp3"`), and returns base64-encoded audio to the client's [`TTSController`](js/tts.js).

### 3. Data & Asset Generation Pipeline (`scripts/`)
Offline Python scripts used to build the paleogeographic textures, climate curves, audio files, and image datasets:
- [`scripts/colorize_paleodem.py`](scripts/colorize_paleodem.py) & [`scripts/paleodem_heightmap.py`](scripts/paleodem_heightmap.py) — Converts PALEOMAP NetCDF (`.nc`) PaleoDEM elevation/bathymetry grids into 4K/2K/1K diffuse, normal, and specular roughness maps.
- [`scripts/process_border_svgs.py`](scripts/process_border_svgs.py) & [`scripts/generate_continent_outlines.py`](scripts/generate_continent_outlines.py) — Rasterizes paleocontinent color-ID maps and anti-aliased continent/border overlays across the 109 background frames.
- [`scripts/process_climate_data.py`](scripts/process_climate_data.py) — Extracts and interpolates Phanerozoic $\text{O}_2$, $\text{CO}_2$, and paleotemperature time series into [`data/keyframes.json`](data/keyframes.json).
- [`scripts/generate_summary_audio.py`](scripts/generate_summary_audio.py) & [`scripts/generate_wiki_audio.py`](scripts/generate_wiki_audio.py) — Batch-synthesizes Amazon Polly neural `.mp3` narrations for all 46 keyframes in both `Matthew` and `Joanna` voices.
- [`scripts/scrape_wikipedia_pages.py`](scripts/scrape_wikipedia_pages.py) & [`scripts/scrape_holocene_pages.py`](scripts/scrape_holocene_pages.py) — Fetches, sanitizes, and attributes Creative Commons paleoart and fossil imagery via the Wikimedia Commons API.

---

## Project Structure

```text
Paleo Earth/
├── index.html                  # Main application shell, SEO metadata, & JSON-LD schema
├── maintenance.html            # Standalone maintenance mode page
├── style.css                   # Responsive dark-space UI & mobile/desktop layout styles
├── template.yaml               # AWS SAM template (Lambda, API Gateway, IAM, CloudWatch)
├── robots.txt & sitemap.xml    # Search engine crawler configuration
├── js/
│   ├── app.js                  # Application bootstrap, UI wiring, wiki renderer, & continent picking
│   ├── config.js               # Environment routing, texture paths, continent RGB LUT, & GTS config
│   ├── globe.js                # Three.js WebGL globe, custom shaders, & LRU texture preloader
│   ├── regions.js              # Selectable geographic outlines and comparison cards
│   ├── slider.js               # Timeline scrubber, GTS ribbon builder, & playback loop
│   ├── timeline.js             # Time windows, navigation steps and date parsing
│   ├── gauges.js               # SVG arc gauges (desktop) & bar gauges (mobile) for O2/CO2/Temp
│   ├── chat.js                 # Context-aware AI chat controller & context divider management
│   └── tts.js                  # Hybrid static/dynamic Amazon Polly audio playback controller
├── data/
│   ├── keyframes.json          # Period and event anchors, optional climate readings and AI context
│   ├── regional-events.json    # Sites, visibility windows, mask files, comparison dates and sources
│   ├── summaries.json          # Concise era & event summaries
│   └── wiki.json               # Illustrated multi-section encyclopedia articles & image credits
├── lambda/
│   ├── handler.py              # AWS Lambda entry point for /chat and /tts endpoints
│   └── requirements.txt        # Python Lambda dependencies
├── textures/
│   ├── surface/                # Diffuse, normal and roughness JPEGs by time group and quality
│   ├── borders/                # Political border PNGs by time group and quality
│   ├── events/                 # Cropped greyscale outline masks grouped by event
│   ├── surface_legacy/         # Original JPEGs for offline comparison
│   ├── rainfall/               # Mean daily precipitation in mm/day
│   ├── temperature/            # Annual mean surface temperature in degrees Celsius
│   ├── topography/             # Bedrock elevation and ocean depth
│   ├── continents_color_id/    # 2K RGB color-ID lookup maps for paleocontinent picking
│   └── continents_outlines/    # 2K colored paleocontinent border overlays
├── images/
│   ├── paleo_art/              # Curated Wikimedia Commons paleoart & fossil reconstructions
│   └── wikipedia_images/       # Period- & event-specific Wikimedia Commons illustrations
├── audio/
│   ├── summaries/              # Pre-generated Polly neural MP3s for keyframe summaries
│   └── wiki/                   # Pre-generated Polly neural MP3s for encyclopedia articles
├── scripts/                    # Asset processing, loader checks and staging deployment
└── texture_generator/          # Surface generation, overrides and offline review
```

The globe loads one base map at a time. Surface, topography, temperature and rainfall share 114 `deep_time` frames per quality tier (4K, 2K and 1K). Each tier adds 249 `recent` surfaces, 203 topographic maps and 200 maps each for temperature and rainfall. These totals include the 12 [Pliocene dates](texture_generator/PLIOCENE.md) that share the 5 Ma topography. Political borders remain optional on all four maps. See [main map sources](texture_generator/README.md#topography-and-climate-maps) and [recent map sources and limitations](texture_generator/RECENT_MAPS.md).

The four base maps, political borders and both continent layers use `textures/<layer>/<time group>/<quality>/`. Files take the age of the reconstructed map. For example, `earth_diffuse_4k_252ma.jpg` is the 252 Ma surface. The two 21 ka maps use `deep_time` with `000.021ma` and `recent` with `21000bp`. Both timelines share `005ma`, `005.5ma` and `006ma`. The seven extra Last 6 Ma maps use `recent`, including `5340000bp` and `5330000bp` on either side of the flood. See the [naming rules](texture_generator/README.md#runtime-texture-names).

The continent layers share the 2K files in `medium` at every quality setting. The offline `surface_legacy` comparison retains its original filenames. The [regional masks](textures/events/) use one resolution across all three tiers. See [how to regenerate them](texture_generator/RECONSTRUCTION.md#messinian-lowstand-at-55-ma).

See the [staging instructions](texture_generator/README.md#preparing-a-staging-release) for package validation and deployment.

---

## Running Locally

Because the frontend uses native ES modules and an import map, no build step or `npm install` is required to run the client:

```bash
python scripts/serve_local.py
```

On Windows, you can also double-click `start-local.cmd` to open the app in your default browser. Run the server from your own desktop or terminal and keep the window open. Press Ctrl+C to stop it.

Use the address printed by the server, usually `http://127.0.0.1:8000/index.html`. It checks the page before announcing the address and picks another port if 8000 is occupied. If refreshing an old tab produces no `GET` in the terminal, open the printed address directly.

Both `127.0.0.1` and `localhost` use the staging API Gateway endpoint. Set `DEV_MODE = true` in [`js/config.js`](js/config.js) for mock API responses. The browser still loads Three.js from the CDN.

---

## Data Sources & Scientific Credits

### Geological time and geography

- **Timeline** — The recent time scales follow the International Commission on Stratigraphy’s [International Chronostratigraphic Chart, December 2024](https://stratigraphy.org/ICSchart/ChronostratChart2024-12.pdf). Map dates are selected snapshots within these divisions.
- **Land and ocean relief** — Christopher R. Scotese and Nicky M. Wright’s [PALEOMAP PaleoDEMs](https://doi.org/10.5281/zenodo.5460860) supply elevation, bathymetry and coastlines. Paleo Earth resamples the grids, repairs local artefacts and applies its own colours and materials. PALEOMAP atlas images guide ancient ice margins.
- **Borders and continents** — Modern political boundaries are projected through time using [GPlates](https://www.gplates.org/) and Scotese’s [PALEOMAP PaleoAtlas](https://www.earthbyte.org/paleomap-paleoatlas-for-gplates/). Paleo Earth derives continent outlines from its own region masks. Assignments on exposed shelves are approximate.

### Deep-time climate and modern imagery

- **Temperature** — [Scotese’s temperature grids](https://doi.org/10.5281/zenodo.8238875) draw on climate simulations by [Valdes, Scotese and Lunt (2021)](https://doi.org/10.5194/cp-17-1483-2021) and the reconstruction by [Scotese, Song, Mills and van der Meer (2021)](https://doi.org/10.1016/j.earscirev.2021.103503). The 65 Ma map averages the 60 and 70 Ma grids. At 66 Ma alone, the original cold grid labelled 65 Ma illustrates an [impact winter](https://www.nature.com/articles/s41561-023-01290-4). Its global mean of 8.1 °C is a scenario estimate. Rainfall, CO₂ and oxygen keep their background values.
- **Precipitation** — C. R. Scotese, C. Vérard, L. Burgener, R. P. Elling and A. T. Kocsis, [The Cretaceous World](https://doi.org/10.1144/SP544-2024-28), [Phanerozoic supplement, file 6b2](https://doi.org/10.5281/zenodo.10659112). Paleo Earth smooths and resamples the rainfall grids for the maps and vegetation estimates.
- **Map adaptations** — The PaleoDEMs and deep-time climate grids are credited under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The colour scales, shoreline rendering and interpolated frames are Paleo Earth adaptations.
- **Modern Earth** — Reto Stöckli and NASA Earth Observatory’s [Blue Marble Next Generation](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-map/) monthly composites supply surface colour, snow and lake detail. [GEBCO_08 relief via NASA](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/topography-bathymetry-maps/) guides modern terrain.
- **Modern climate** — NOAA Physical Sciences Laboratory provides the 1991–2020 monthly climatologies for [OISST v2.1 sea-ice concentration](https://psl.noaa.gov/data/gridded/data.noaa.oisst.v2.highres.html) and [GPCP v2.3 precipitation](https://psl.noaa.gov/thredds/catalog/Datasets/gpcp/catalog.html).

### Quaternary ice, sea level and climate

- **Coastlines** — [NOAA ETOPO 2022](https://doi.org/10.25921/fd45-gt74) supplies modern bedrock at 60 arc seconds. Recent maps apply global sea-level changes and add grounded ice to the relief. Local crustal rebound is omitted.
- **Sea level** — [Spratt and Lisiecki (2016)](https://doi.org/10.5194/cp-12-1079-2016) supply the sea-level stacks from 6 to 798 ka. Paleo Earth interpolates the last 6,000 years to today. Earlier sea levels come from [Bintanja and van de Wal (2008)](https://doi.org/10.1038/nature07158), whose [NOAA archive](https://doi.org/10.25921/revb-da37) also supplies northern temperatures and regional ice volumes.
- **Ice thickness** — The [University of Toronto](https://www.atmosp.physics.utoronto.ca/~peltier/data.php) 1° archive names the file ICE-6G_C and identifies the model as ICE-6G_D in its metadata. See [Argus et al. (2014)](https://doi.org/10.1093/gji/ggu140), [Peltier et al. (2015)](https://doi.org/10.1002/2014JB011176) and [Peltier et al. (2018)](https://doi.org/10.1002/2016JB013844).
- **Climate and vegetation** — [Beyer, Krapp and Manica (2020)](https://doi.org/10.1038/s41597-020-0552-1), distributed through [pastclim](https://doi.org/10.1111/ecog.06481) as [Beyer2020 v1.0.0](https://doi.org/10.6084/m9.figshare.19723405.v1), provide 72 snapshots over 120,000 years. Temperature, precipitation, biome and plant productivity grids guide land climate, vegetation and ice margins.
- **Last Glacial Maximum** — Paleo Earth digitised and smoothed figures 2b and 6a from [Kageyama et al. (2021)](https://doi.org/10.5194/cp-17-1065-2021) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). These PMIP4 estimates inform the 21 ka climate and, together with modern fields, fill gaps over oceans and ice. The Deep Time event also uses PALEOMAP atlas map 2a for ice extent.
- **Estimated globe** — Beyond 120 ka in the recent sequence, sea level, northern cooling and ice volumes guide the choice of younger ice and climate maps. Local climates, habitats and ice margins are approximate.

### Global climate gauges

- **Gauge estimates** — The gauges follow the selected date, even when the map shows a nearby year. Paleo Earth interpolates between samples and keeps its existing values at whole millions of years and 21 ka. Oxygen has only these widely spaced reference values. It cannot resolve changes within individual ice ages.
- **Recent temperature** — Through 2.58 Ma, the gauge uses area-weighted changes in the temperature maps, scaled to the existing estimates for today and 21 ka. Beyond 120 ka the maps use younger climates with similar conditions. Older than 2.58 Ma, the gauge returns to the broad global curve.
- **Recent CO₂** — Through 800 ka, the gauge uses the Antarctic ice-core composite by [Bereiter et al. (2015)](https://doi.org/10.1002/2014GL061957), archived by [NOAA NCEI](https://www.ncei.noaa.gov/access/paleo-search/study/17975) ([dataset](https://doi.org/10.25921/n8y4-bp27), accessed 29 December 2026). Older estimates use the broad CO₂ curve.
- **Oxygen** — The [Mills et al. (2023) dataset](https://github.com/bjwmills/AREPS_2023_O2_estimate) supplies the central oxygen curve from [figure 6](https://doi.org/10.1146/annurev-earth-032320-095425).
- **Temperature** — The global curve uses area-weighted means of Scotese’s gridded surface temperatures. The 21 ka estimate uses the adapted PMIP4 temperature field.
- **Carbon dioxide** — Paleo Earth interpolates selected values informed by the [CenCO₂PIP Consortium (2023)](https://doi.org/10.1126/science.adi5177), [Foster et al. (2017)](https://doi.org/10.1038/ncomms14845), Berner’s GEOCARB III and the COPSE model. At 21 ka, CO₂ follows the [PMIP4 experiment setting](https://pmip4.lsce.ipsl.fr/doku.php/exp_design:lgm) of 190 ppm and oxygen is an illustrative 20.9%.

### Paleoart and fossil photography

- **Images** — The collection includes illustrations by [Nobu Tamura (Spinops)](https://spinops.blogspot.com/) and work by contributors to [Wikimedia Commons](https://commons.wikimedia.org/). Individual image credits and licences vary. See the article captions and image records for attribution.

### Interpolated reconstructions

- **Pliocene climate** — Paleo Earth adapts land temperature and rainfall from [PALEO-PGEM-Series](https://zenodo.org/records/21327244) by Holden, Edwards and Rangel ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [Barreto et al., 2023](https://doi.org/10.1111/geb.13683)). The 12 maps average nearby model dates and blend towards the 5 Ma climate. Coastlines and ice-sheet outlines stay fixed.
- **Additional dates** — Nine [Messinian and early Pliocene snapshots](texture_generator/RECONSTRUCTION.md#last-6-ma) use GPlates and PALEOMAP rotations between the 5 and 10 Ma references. The Caspian region uses a local water outline, an approximation of one sector of the [Eastern Paratethys](https://www.nature.com/articles/s41598-021-91001-z).
- **Northern Yucatán** — The [shelf correction](texture_generator/RECONSTRUCTION.md#northern-yucatán-shelf) follows the [Chicxulub location](https://impact.uwo.ca/impact-craters/map/?crater_id=26) through plate motion. The 67 and 66 Ma maps interpolate between the 65 and 70 Ma grids. [Seismic evidence](https://doi.org/10.1016/j.margeo.2021.106594) and [drill site evidence](https://cp.copernicus.org/articles/16/1889/2020/) guide an approximate marine platform and later basin.
- **Chicxulub and the Deccan Traps** — The [flooded crater and staged basalt](texture_generator/RECONSTRUCTION.md#chicxulub-and-the-deccan-traps) draw on [drilling at Chicxulub](https://doi.org/10.1073/pnas.1909479116), [Malwa Plateau dates](https://doi.org/10.1029/2023GC011137) and [Western Ghats dating](https://gchron.copernicus.org/articles/3/181/2021/). The Deccan outlines rotate, clip and simplify the eight mapped western Indian polygons in the same EarthByte compilation credited below. The stages are illustrative.
- **Siberian Traps** — The [252 and 251 Ma maps](texture_generator/RECONSTRUCTION.md#siberian-traps-study) interpolate between the 250 and 255 Ma references. The outline uses a rotated and simplified extrusive rock polygon from [EarthByte Volcanic Provinces](https://www.earthbyte.org/gplates-2-5-software-and-data-sets/) ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)) by [Johansson et al. (2018)](https://doi.org/10.1029/2017GL076691), with [Bryan & Ernst (2008)](https://doi.org/10.1016/j.earscirev.2007.08.008) and [Courtillot & Renne (2003)](https://doi.org/10.1016/S1631-0713(03)00006-3). The individual flows, ash and later ground cover illustrate a possible sequence. See the [volcanic deposits](https://doi.org/10.1130/B31108.1) and [eruption chronology](https://www.nature.com/articles/s41467-017-00083-9).
- **Bering land bridge** — The [regional masks](texture_generator/LGM.md#bering-land-bridge) follow the reconstructed crossing from 21 to 10 ka. The [USGS](https://www.usgs.gov/geology-and-ecology-of-national-parks/geology-bering-land-bridge-national-preserve) and [National Park Service](https://www.nps.gov/subjects/beringia/about.htm) describe the exposed shelf and the wider region. [Pico et al. (2020)](https://doi.org/10.1126/sciadv.aay2935) suggest that a shallow connection preceded the main flooding. [Jakobsson et al. (2017)](https://cp.copernicus.org/articles/13/991/2017/) report evidence of Pacific water in Herald Canyon around 11 ka.
- **Messinian salinity crisis** — The regional outline follows the Mediterranean basin in the reconstructed terrain and includes both exposed seabed and surviving lakes. The 5.5 Ma map shows one possible Mediterranean shoreline using water levels from model M0 at 5.546 Ma in [García-Castellanos et al. (2025)](https://doi.org/10.1126/sciadv.ads9752). The other lake stages and salt beds are illustrative. The [Zanclean flood](https://www.nature.com/articles/s43247-024-01972-w) appears in one slider step. [Chlorine isotope estimates](https://doi.org/10.1038/s41467-024-53781-6) suggest a different drop in water level, especially in the west.

---

## Author

Created by **Axel Eriksen**
- **X:** [@axeleriksendev](https://x.com/axeleriksendev)
- **GitHub:** [Voltfest42](https://github.com/Voltfest42)
- **Support the Project:** [Buy Me a Coffee](https://buymeacoffee.com/paleoearth)
