"""Validate and package the base maps and political borders. No AWS calls."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from PIL import Image

from texture_layout import CONTINENTS, BORDERS, SURFACE, DIFFUSE_MAPS, EVENTS, texture_layout

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scratch/staging-release"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy(src, dest, expected):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        with src.open("rb") as inp, dest.open("xb") as out:
            shutil.copyfileobj(inp, out)
    if digest(dest) != expected:
        raise ValueError(f"Existing release file differs: {dest}")


def build():
    expected = texture_layout()
    actual = {p.relative_to(ROOT).as_posix() for group in (SURFACE, *DIFFUSE_MAPS, BORDERS, *CONTINENTS, EVENTS)
              for p in (ROOT / group).rglob("*") if p.is_file() and p.name != ".gitkeep"}
    if expected.keys() != actual:
        raise ValueError(f"Missing or unexpected filenames: {expected.keys() ^ actual}")
    hashes = {}
    for name, (fmt, mode, width) in expected.items():
        path = ROOT / name
        with Image.open(path) as im:
            if (im.format, im.size, im.mode) != (fmt, (width, width//2), mode):
                raise ValueError(f"Incorrect {fmt} format or size at {path}")
            im.load()
        hashes[name] = digest(path)
    print(f"Verified {len(hashes)} textures across the surface, thematic maps, borders, continents and events", flush=True)

    files = [*sorted((ROOT / "js").glob("*.js")), ROOT / "data/frames.json", ROOT / "data/summaries.json",
             ROOT / "data/recent-frames.json", ROOT / "data/recent-gauges.json", ROOT / "data/wiki.json",
             ROOT / "data/climate.json", ROOT / "data/keyframes.json",
             ROOT / "data/regional-events.json",
             ROOT / "data/topography.json", ROOT / "data/climate-maps.json", ROOT / "images/map-types.jpg", ROOT / "style.css"]
    index = (ROOT / "index.html").read_bytes()
    meta = {p.relative_to(ROOT).as_posix(): digest(p) for p in files}
    # A texture-only edit also needs its own package, even with stable URLs.
    revision = hashlib.sha256(index + json.dumps({**meta, **hashes}, sort_keys=True).encode()).hexdigest()[:12]
    prefix = f"releases/surface-{revision}"
    dest = OUT / revision
    site = dest / "site"
    manifest = {}
    for key, sha in hashes.items():
        copy(ROOT / key, site / key, sha)
        manifest[key] = sha
    for name, sha in meta.items():
        key = f"{prefix}/css/style.css" if name == "style.css" else f"{prefix}/{name}"
        copy(ROOT / name, site / key, sha)
        manifest[key] = sha
    bootstrap, count = re.subn(rb'src="js/app\.js(?:\?v=\d+)?"',
                               f'src="{prefix}/js/app.js"'.encode(), index)
    if count != 1:
        raise ValueError("Missing or ambiguous application entry point")
    bootstrap, count = re.subn(rb'href="style\.css(?:\?v=\d+)?"',
                               f'href="{prefix}/css/style.css"'.encode(), bootstrap)
    if count != 1:
        raise ValueError("Missing or ambiguous application stylesheet")
    bootstrap = bootstrap.replace(b'src="images/map-types.jpg"', f'src="{prefix}/images/map-types.jpg"'.encode())
    entry = site / "index.html"
    entry.write_bytes(bootstrap)
    manifest["index.html"] = digest(entry)
    if {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()} != manifest.keys():
        raise ValueError("Unexpected files in deployment directory")
    subprocess.run(["node", "--no-warnings", "--experimental-vm-modules",
                    str(ROOT / "scripts/check_surfaces.mjs"), str(site)], check=True)
    (dest / "manifest.json").write_text(json.dumps(dict(prefix=prefix, surface=SURFACE, diffuse_maps=DIFFUSE_MAPS, borders=BORDERS,
        files=manifest), indent=2), encoding="utf-8")
    print(f"Staging package ready at {dest}")
    return revision


if __name__ == "__main__":
    build()
