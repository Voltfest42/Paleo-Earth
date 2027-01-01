"""Install the approved Siberian Traps sequence in the local app."""
import json

from PIL import Image

from build_reconstruction import ROOT, scheduled_sources
from frames import frame_id
from reference_data import digest
from regional_footprints import build_siberia
from study_ash import ASH, CHANNELS
from study_siberia import FEATURE, OUTPUT, PLATE, WEATHER, background
from texture_layout import DEEP_SURFACE, install, surface_files


def surface_sources(age):
    base, _, index = background(age)
    rock = OUTPUT / f"{age}Ma"
    record = json.loads((rock / "study.json").read_text())
    if (record["ma"] != age or record["index"] != index or index != frame_id(age)
            or record["feature"] != FEATURE or record["plate"] != PLATE
            or record["weather"] != WEATHER[age]
            or record["terrain_sha256"] != digest(background(252)[0] / "geography.npz")
            or any(digest(base / f"masters/{k}.png") != sha for k, sha in record["input_masters"].items())):
        raise ValueError(f"Rebuild basalt on the scheduled background at {age} Ma")
    if age == 252:
        ash = ASH / "wide"
        wide = json.loads((ash / "study.json").read_text())
        if (wide["variant"] != "wide" or wide["ma"] != age or wide["index"] != index
                or wide["rock_sha256"] != digest(rock / "study.json")
                or any(digest(rock / f"masters/{k}.png") != wide["input_masters"][k] for k in CHANNELS)):
            raise ValueError("Rebuild wider ash on the reviewed basalt")

    for path, (fmt, mode, width) in surface_files(DEEP_SURFACE, index):
        # Ash changes the colour and roughness only. Use the same rock normals.
        rel = path.replace(DEEP_SURFACE, "textures")
        channel = rel.split("/")[-1].split("_")[1]
        folder, info = (ash, wide) if age == 252 and channel in CHANNELS else (rock, record)
        src = folder / rel
        sha = info["output_sha256"][rel]
        if digest(src) != sha:
            raise ValueError(f"Changed study texture at {src}")
        with Image.open(src) as image:
            if (image.format, image.mode, image.size) != (fmt, mode, (width, width//2)):
                raise ValueError(f"Unexpected image at {src}")
            image.load()
        yield path, (src, sha)


def build():
    # Keep every thematic map, border and picking asset from its own bake.
    sources = {}
    for age in WEATHER:
        if age != 250:
            sources.update(scheduled_sources(age))
        sources.update(surface_sources(age))
    events = json.loads((ROOT / "data/regional-events.json").read_text(encoding="utf-8"))
    build_siberia(next(e for e in events if e["id"] == "siberian-traps")["views"][0])
    changed = 0
    for path, (src, expected) in sources.items():
        changed += install(src, ROOT / path)
        if digest(ROOT / path) != expected:
            raise ValueError(f"Installed file differs from approved source at {path}")
    print(f"Verified {len(sources)} maps and layers, installed {changed} locally and rebuilt 3 rock outlines")


if __name__ == "__main__":
    build()
