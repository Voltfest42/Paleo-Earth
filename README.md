# Paleo Earth — Journey Through Deep Time

**Live Application:** [https://paleo-earth.com](https://paleo-earth.com)

**Paleo Earth** is an interactive 3D WebGL paleogeography, paleoclimate, and paleontology web application that lets users explore **540 million years of Earth's history** across the entire Phanerozoic eon—from the Cambrian Explosion (`540 Ma`) and the assembly of Pangaea to the Mesozoic age of dinosaurs, the Cenozoic Ice Ages, and the Holocene (`0 Ma`).

![Paleo Earth Preview](og-preview.jpg)

---

## Key Features

- **Interactive 3D Paleoglobe (Three.js / WebGL):**
  - Explore 109 background reconstructions from 0 to 540 Ma and the **Last Glacial Maximum** at 21 ka. Select **Ice age** beside the timeline to compare it with today. The [frame manifest](data/frames.json) controls their chronological order. See [the reconstruction notes](texture_generator/LGM.md) for sources and limitations.
  - Toggle **Modern Political Borders** projected onto ancient continental plates to track where modern countries sat in deep time.
  - Toggle **Interactive Paleocontinents** with outline overlays and real-time hover identification for ancient and modern landmasses (*Pangaea, Gondwana, Laurasia, Laurussia, Laurentia, Baltica, Siberia, Indian Subcontinent*, and modern continents).
  - Diffuse and OpenGL normal maps use matching widths of 4096, 2048 and 1024 pixels on High, Medium and Low. Surface roughness widths are 2048, 1024 and 1024. The surface uses normal strength 2.0.
  - **Topography**, **Temperature** and **Rainfall** each replace the surface with a single diffuse texture. Fixed scales show bedrock elevation and ocean depth, annual mean temperature or daily precipitation averaged over the year. Both climate maps trace the corrected PaleoDEM coastline and have separate land and sea colour keys. Choose **Surface** under **Map Type** to restore the natural globe.
  - **Layers** lets you combine political borders and paleocontinents. **Gauges** lets you show oxygen, carbon dioxide and global temperature individually. Counts show how many items are active. Changes to the map or timeline preserve these selections.
  - **Settings** and **About & Credits** sit at the bottom right of the globe. Choose **Start Tour** in Settings to replay the introductory tour.
- **Geologic Time Scale (GTS) Scrubber & Keyframe Engine:**
  - Choose **Deep time**, **Last 5 Ma**, **Last 500 ka** or **Last 100 ka**. The regular steps are 1 million, 10,000, 1,000 and 100 years respectively. Ma means millions of years ago and ka means thousands. Use the magnifiers for adjacent scales or **Full timeline** to zoom out. The selected date stays fixed whenever it fits, otherwise the new view starts at its oldest date.
  - Click the age to enter a date such as `14,500 years`, `8.2 ka` or `2.5 Ma`. Dates between ticks are preserved. Arrow keys move to the next tick or reconstruction. Left moves into the past and right toward today. Click the active playback button to pause. One pass takes 24 seconds plus pauses at special frames such as 21 ka.
  - The ribbon uses [ICS divisions](https://stratigraphy.org/ICSchart/ChronostratChart2024-12.pdf) appropriate to the visible time span. The colored periods are clickable. The selected age drives the summary and chat context independently of the available globe frames.
  - The **Globe** date appears when the rendered map represents another age. A finer timeline does not imply a new coastline, ice extent or climate simulation at every step.
  - **Surface** uses a [separate sequence](texture_generator/RECENT_SURFACES.md#temporal-detail-in-the-application) through the Pleistocene boundary at 2.58 Ma. Last 5 Ma selects 93 recent samples, Last 500 ka selects 121 and Last 100 ka selects 111. Beyond 120 ka the **Estimated globe** label flags ice and vegetation inferred from younger maps. Deep time only loads the original schedule. Zooming preserves the chosen age even when the globe switches samples.
- **Paleoclimate Gauges ($\text{O}_2$, $\text{CO}_2$, Global Temperature):**
  - Gauges show atmospheric oxygen, carbon dioxide and global mean surface temperature for dates in the climate series. A dash indicates missing data. At present, readings are available at whole Ma and at 21 ka.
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
  - When Paleocontinents mode is active, pointer movement casts a `THREE.Raycaster` ray against the globe mesh to obtain the exact spherical `uv` intersection.
  - The `uv` coordinate is sampled against an offscreen 2D `<canvas>` holding the current time slice's `earth_continent_id_2k_<index>.png` map, using Euclidean RGB distance matching to identify and highlight ancient continents in $O(1)$ time without needing 3D polygon meshes for each time step.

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
│   ├── slider.js               # Timeline scrubber, GTS ribbon builder, & playback loop
│   ├── timeline.js             # Time windows, navigation steps and date parsing
│   ├── gauges.js               # SVG arc gauges (desktop) & bar gauges (mobile) for O2/CO2/Temp
│   ├── chat.js                 # Context-aware AI chat controller & context divider management
│   └── tts.js                  # Hybrid static/dynamic Amazon Polly audio playback controller
├── data/
│   ├── keyframes.json          # Period and event anchors, optional climate readings and AI context
│   ├── summaries.json          # Concise era & event summaries
│   └── wiki.json               # Illustrated multi-section encyclopedia articles & image credits
├── lambda/
│   ├── handler.py              # AWS Lambda entry point for /chat and /tts endpoints
│   └── requirements.txt        # Python Lambda dependencies
├── textures/
│   ├── surface/                # Diffuse, normal and roughness JPEGs by time group and quality
│   ├── borders/                # Political border PNGs in high, medium and low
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

The globe loads one base map at a time. Surface, topography, temperature and rainfall share 110 main frames per quality tier (4K, 2K and 1K). Surface also has 230 recent frames per tier. Political borders remain optional on all four maps. See [map sources and limitations](texture_generator/README.md#topography-and-climate-maps) for grid resolution, the 65 Ma temperature correction and the change of precipitation source at 0 Ma.

The four base maps and both continent layers use `textures/<layer>/<time group>/<quality>/`. The time group is `deep_time` for numbered frames, including frame 110 at 21 ka, and `recent` for dates ending in `bp`. Each has `high`, `medium` and `low` folders. The continent layers share the 2K files in `medium` at every quality setting. Rainfall, temperature and topography use `deep_time` at all zoom levels until their recent maps are available. Borders and legacy surfaces retain their existing quality folders.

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

- **Paleogeographic Reconstructions & PaleoDEMs:** Based on the **PALEOMAP Project** by Christopher R. Scotese and Nicky Wright.
- **Atmospheric Oxygen ($\text{O}_2$) Curve:** Mills et al. (2023) / GEOCARBSULF.
- **Paleotemperature Curve:**
  - Scotese, C. R., Song, H., Mills, B. J. W., & van der Meer, D. G. (2021). *Phanerozoic paleotemperatures: The earth's changing climate during the last 540 million years.* Earth-Science Reviews, 215, 103503.
  - Valdes, P. J., Scotese, C. R., & Lunt, D. J. (2021). *Deep Ocean Temperatures through Time.* Climate of the Past Discussions.
- **Atmospheric $\text{CO}_2$ Trajectory:** CenCO2PIP Consortium (2023) and Foster et al. (2017).
- **Paleoart & Fossil Photography:** Sourced via Wikimedia Commons under Creative Commons licenses, with individual artist attributions embedded in each article caption.

---

## Author

Created by **Axel Eriksen**
- **X:** [@axeleriksendev](https://x.com/axeleriksendev)
- **GitHub:** [Voltfest42](https://github.com/Voltfest42)
- **Support the Project:** [Buy Me a Coffee](https://buymeacoffee.com/paleoearth)
