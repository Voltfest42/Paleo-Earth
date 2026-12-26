# Retouching a surface

Use the age subfolder here, for example `0Ma` or `305Ma`. The generator creates it automatically on the first bake. Nothing in that directory is overwritten by the generator. Git ignores personal edits except for the two Pacific correction files at `10Ma/deep_ocean.png` and `15Ma/deep_ocean.png`.

For the Carboniferous sample, use `../output/samples/305Ma/masks/ice.png` as the reference. Save the edited layer as `305Ma/ice.png`. From the generator folder run `py -3.14 samples.py --ages 305` followed by `py -3.14 gallery.py`. The same steps work for the other sample ages. The ice mask adjusts material coverage. Large changes to the shape of the ice dome also need a change to the height model in `paleoland.py`.

### Paint deep ocean over false land or shallow water

1. Use the 8192 × 4096 `output/timeline/10Ma/masters/diffuse.png` or `masks/land.png` as a reference. Paths here start at the generator folder. For another age, substitute its folder name throughout.
2. Open the existing `overrides/10Ma/deep_ocean.png` over the reference to keep earlier fixes. For an age without a mask, create a black grayscale image or a transparent RGBA layer at the same size.
3. Paint **white** with a hard, opaque brush to force deep water. Black or transparent pixels retain the original reconstruction. To undo an existing stroke, erase it or paint black in the mask. The cutoff is 50% of red multiplied by alpha. This keeps land binary. In Blender, use Non-Color and save the image externally.
4. For a seam edit, paint on the sphere or roll both reference and mask horizontally by 4096 pixels with wrapping. Roll the mask back before export. The two edges meet on the globe. Paint both sides wherever the artifact crosses the join.
5. Save just the mask as `overrides/10Ma/deep_ocean.png` in 8-bit or 16-bit PNG. Keep the original orientation and dimensions. Run these commands from the generator folder, listing only edited ages in the first command.

```powershell
py -3.14 timeline.py --ages 10 15 --jobs 2
py -3.14 check_timeline.py
py -3.14 review_timeline.py
```

Reopen `output/timeline/review.html` and select **Prototype**. The **North Pacific** and **New Zealand** views are available for 10, 15 and 20 Ma. A full bake is required for mask changes. The export-only option reuses the old masters.

The brush applies the local deep-water color, flat normal and ocean roughness. It clears land, ice, snow, lake and biome weights there. It also removes shelf tint in submerged areas. Final channel edits still take precedence. The generated land mask includes the edit. The original elevation grid, Blender reference and separate geographic overlays stay unchanged. Remove the override and rebake to restore the source.

### Trim an ice margin

1. Open `../output/0Ma/masks/ice.png` as a reference layer in your editor. Keep the 8192 × 4096 canvas at its original orientation.
2. Add a transparent layer. Paint black to remove ice or white to add it. Lower opacity blends back toward the generated result. Leave the rest transparent.
3. Hide the reference layer and export the new layer as a straight-alpha RGBA PNG to `0Ma/ice.png`.
4. Run the draft or full generator. The corrected margin changes color, roughness and normal response together. Seasonal snow and sea ice are separate, so inspect their masks if the exposed terrain still looks white.

For full replacement, copy a generated mask into `0Ma` and edit the copy as a grayscale PNG. Transparent edits are preferable when tuning the generator because unpainted areas follow future changes. Both 8-bit and 16-bit PNGs are supported. Scalar layers use the red channel when saved as RGB. Treat masks as data and avoid applying display transforms to them.

| File | Meaning of white |
| --- | --- |
| `deep_ocean.png` | Force open deep water, including over land, ice and shallows |
| `ice.png` | Persistent glacial or shelf ice, including over water |
| `sea_ice.png` | Full ice cover on remaining sea |
| `lake.png` | Inland water on positive-elevation terrain |
| `snow.png` | Snow on exposed land |
| `vegetation.png` | Higher vegetation contribution |
| `aridity.png` | Drier soil and more desert coloration |
| `rock.png` | More exposed rock |

`land.png` is a read-only diagnostic. The program refuses to load it as an override. The biome masks influence the procedural portion of the material mix. Reduce `satellite_weight` in the settings to increase their influence.

### New Zealand seam repairs

The staged 10, 15, 20, 25 and 30 Ma frames each use three matching 16-bit RGBA overrides in their age folder. Keep `diffuse.png`, `normal.png` and `roughness.png` together. These files are local and ignored by Git. Back them up alongside any personal retouches. Keep the 10 and 15 Ma `deep_ocean.png` files in place when updating a clone patch.

The 10 Ma patches come from the painted Blender mask in `../output/clone-study/`. The four older frames use different contours and sample their own masters. The 30 Ma patch also covers the dashed extension south of New Zealand with neighboring ocean. These are surface repairs. The land mask and source elevations still contain the original cut.

The unpatched masters are in `../output/nz-clone/before/`. Each age under `../output/nz-clone/brushes/` contains its 8K coverage mask and a table of target and donor pixels in `coordinates.npz`. Coordinates use a top-left origin and wrap across the date line. Use the unpatched masters as the source for further cloning to avoid copying an existing repair into itself. The **New Zealand** camera preset in the timeline viewer covers all five ages.

### Final channel corrections

- `diffuse.png` takes sRGB color strokes in RGBA format.
- `normal.png` takes OpenGL tangent-space RGBA strokes. Flat is approximately RGB (128, 128, 255). Vectors are renormalized after blending.
- `roughness.png` accepts grayscale or RGBA. White is rough and black is smooth.

These corrections are applied last. They can visually paint across a coast and affect only their own channel. Use the geographic material masks whenever the edit needs consistent shading. Move a correction out of `0Ma` and rerun to disable it.
