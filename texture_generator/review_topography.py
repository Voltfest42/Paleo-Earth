"""Build a self-contained, medium-quality comparison with the app's globe and key."""
import argparse
import json
from pathlib import Path
import re

import review
from reference_data import HERE

ROOT = HERE.parent
SAMPLES = (0, 10, 20, 30, 65, 100, 150, 250, 305, 445, 540)


def build(target):
    imports, license_text = review.renderer()
    app = (ROOT / "js/app.js").read_text(encoding="utf-8")
    key_js = app[app.index("function initViewMenus("):app.index("function initFullscreen(")]
    key_js = key_js.replace("new URL(`../data/${name}.json`, import.meta.url)", "name")
    palettes = {name: json.loads((ROOT / f"data/{name}.json").read_text(encoding="utf-8"))
                for name in ("climate-maps", "topography")}
    index = (ROOT / "index.html").read_text(encoding="utf-8")
    button = re.search(r'<div class="view-menu" id="mapTypeMenu">.*?</fieldset>\s*</div>', index, re.S)[0]
    previews = "images/map-types.jpg"
    button = button.replace(previews, review.url((ROOT / previews).read_bytes(), "image/jpeg"))
    key = re.search(r'<details id="mapLegend".*?id="mapNotice".*?</div>', index, re.S)[0]
    maps = {}
    for ma in SAMPLES:
        for mode in ("surface", "topography", "temperature", "rainfall"):
            for channel in ("diffuse", "normal", "roughness"):
                if mode != "surface" and channel != "diffuse":
                    continue
                size = 1 if channel == "roughness" else 2
                name = f"textures/{mode}/medium/earth_{channel}_{size}k_{ma//5+1}.jpg"
                maps[name] = review.url((ROOT / name).read_bytes(), "image/jpeg")
    page = (HERE / "topography.template.html").read_text(encoding="utf-8")
    values = dict(IMPORTS=imports, LICENSE=license_text, BUTTON=button, KEY=key, KEY_JS=key_js,
                  CSS=(ROOT / "style.css").read_text(encoding="utf-8"),
                  STOPS=json.dumps(palettes), AGES=json.dumps(SAMPLES), MAPS=json.dumps(maps))
    for name, value in values.items():
        page = page.replace(f"__{name}__", value)
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(page, encoding="utf-8")
    print(f"Saved {len(maps)} embedded JPEGs at {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "output/maps/review.html")
    build(parser.parse_args().out)
