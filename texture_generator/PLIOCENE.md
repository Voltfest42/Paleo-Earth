# Pliocene surfaces on Last 6 Ma

[Open the local 2K comparison](output/pliocene/review.html) after building it. The viewer starts at 3.2 Ma over northern North America. Use the arrow keys to step between 16 dates at the same camera angle. Space switches between Surface and the last thematic map. Try **2.58 → 2.6 Ma** to see the change of geography, then **2.7 → 2.8 Ma** and **3.2 → 3.3 → 3.31 Ma** to compare snow cover and vegetation. Look at Australia and southern Africa as the series approaches 5 Ma.

## Choice of dates

The [schedule](../data/recent-frames.json) adds **2.6, 2.7, 2.8, 3, 3.2, 3.3, 3.31, 3.4, 3.8, 4, 4.2 and 4.5 Ma**. All twelve dates supply Surface, Temperature and Rainfall. Each date adds 15 JPEGs across three quality settings, about 105 MB for the whole series. Topography, borders, continent outlines and picking reuse 5 Ma (frame 2).

[The study](study_pliocene.py) compares 14 candidate 1K renders, including 3.6 and 4.75 Ma. For each possible subset it assigns each trial the closest retained date, including the 5 Ma reference. It breaks ties towards the older date, starts by 2.7 Ma and limits gaps to 0.5 Ma. The score averages the absolute difference in each colour channel over ice-free land, weighting by surface area and giving each trial equal weight.

| New dates | Mean difference on a 0–255 scale |
| ---: | ---: |
| 8 | 1.50 |
| 10 | 0.88 |
| 12 | 0.30 |
| 13 | 0.13 |
| 14 | 0.00 |

Twelve dates preserve the strongest contrasts while dropping two similar views. The 2.7 to 2.8 Ma pair changes at least one channel by more than ten levels across 35% of ice-free land. Even the closely spaced 3.3 and 3.31 Ma pair changes 20%. These comparisons measure how well the chosen frames represent the **trial images**. They cannot establish how accurate a reconstruction is or what happened between samples.

[Last 6 Ma](../js/config.js) keeps the Quaternary maps through 2.58 Ma and the existing change of plate positions immediately afterwards. The 5 Ma reference takes over at 4.75 Ma. Tests blending the 5 and 10 Ma climates on fixed terrain changed only 0.21% of ice-free land at 5.25 Ma and 4.08% at 5.75 Ma by the same threshold. Both tests stay offline. The [5–6 Ma sequence](RECONSTRUCTION.md#last-6-ma) now uses separate GPlates terrain and climate reconstructions, including five stages with lowered Mediterranean water. Deep time and the shorter scales keep their original maps.

## What changes on screen

- The [builder](build_pliocene.py) adapts the [PALEO-PGEM-Series data](https://zenodo.org/records/21327244) by Holden, Edwards and Rangel, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [Barreto et al. (2023)](https://doi.org/10.1111/geb.13683) and the [original files](https://doi.org/10.6084/m9.figshare.20379663.v5).
- Each date averages eleven model samples spaced 1,000 years apart, centred on the selected age. BIO1 gives annual mean temperature in °C. BIO12 gives annual precipitation in mm, divided by 365.25 for the renderer. The builder checks source hashes, grid registration and time coordinates. The 1° land grid runs from 83.5° N to 64.5° S.
- The model uses fixed geography. A Gaussian filter with a width of 0.6° smooths valid land values separately from their coverage. Where coverage runs out the fields revert to the 5 Ma background. Between 3.5 and 5 Ma the model contribution eases towards zero to soften the change of climate source. This blend is a visual approximation.
- The same fields drive the climate maps and the surface treatment of snow, vegetation and aridity. Coastlines, sea ice, ice-sheet outlines, oceans and relief stay at 5 Ma. The surface and thematic pipelines retain their respective polar edge handling. The [global gauges](RECENT_MAPS.md#global-gauges) use their own data. Interpolation ends at 5 Ma. The 6 Ma reading remains available.

## Reproduce the comparison

Run from the repository root with the [existing generator inputs](README.md) for 5 and 10 Ma. Keep the two source files and intermediate bakes out of Git and deployment. Download the files once if absent.

```powershell
New-Item -ItemType Directory -Force texture_generator/sources/pliocene
curl.exe -fL https://ndownloader.figshare.com/files/42383337 -o texture_generator/sources/pliocene/bio1.nc
curl.exe -fL https://ndownloader.figshare.com/files/42383343 -o texture_generator/sources/pliocene/bio12.nc
```

The optional study writes to `texture_generator/output/pliocene/`. It leaves the app unchanged.

```powershell
py -3.14 texture_generator/build_pliocene.py --draft --years 2600000 2700000 2800000 3000000 3200000 3300000 3310000 3400000 3600000 3800000 4000000 4200000 4500000 4750000 --jobs 3
py -3.14 texture_generator/study_pliocene.py
```

Build 8K masters from the schedule, check and install the full set locally, then create the standalone review from the installed images. Use fewer workers on machines with limited memory. The default is one.

```powershell
py -3.14 texture_generator/build_pliocene.py --jobs 4
py -3.14 texture_generator/build_pliocene.py --install
py -3.14 texture_generator/review_topography.py --pliocene
node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs texture_generator/output/pliocene/review.html
node --no-warnings --experimental-vm-modules scripts/check_surfaces.mjs
```
