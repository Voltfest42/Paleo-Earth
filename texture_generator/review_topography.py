"""Build a self-contained map comparison, with optional 4K candidate and overlays."""
import argparse
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

import review
from frames import FRAMES, frame_key, texture_key, parse_age
from reference_data import HERE

ROOT = HERE.parent
SAMPLES = (0, .021, 10, 20, 30, 65, 100, 150, 250, 305, 445, 540)
RECENT_BP = (0, 6000, 12000, 15000, 18000, 21000, 40000, 64000, 120000,
             125000, 140000, 630000, 1460000, 2580000)


def candidate_schedule(folders, references=()):
    """Keep local candidates out of the application's frame manifest."""
    from build_reconstruction import candidate_index, verify
    rows = FRAMES.copy()
    ages = set(references)
    roots = {}
    events = {}
    if ages - FRAMES.keys():
        raise ValueError("Reference ages must exist in the application schedule")
    for folder in folders:
        meta = json.loads((folder / "bake.json").read_text())
        age, idx = meta["ma"], meta["index"]
        candidate_index(age, idx)
        if age in roots or idx in {r["index"] for a, r in rows.items() if a != age}:
            raise ValueError("This candidate conflicts with a scheduled frame")
        if verify(folder, idx) != meta["output_sha256"]:
            raise ValueError(f"Candidate textures changed after baking at {age} Ma")
        for anchor in meta["anchors"]:
            if anchor not in FRAMES:
                raise ValueError(f"Missing anchor {anchor} Ma")
            ages.add(anchor)
        roots[age] = folder
        if "event" in meta:
            events[age] = meta["event"]
        ages.add(age)
        # A same-age background comparison must not inherit the event key.
        winter = age == 66 and any(path.endswith("/065_temp.csv") for path in meta.get("input_sha256", {}))
        rows[age] = {**FRAMES.get(age, {}), "ma": age, "index": idx, "exactOnly": True,
                     "scenario": FRAMES.get(age, {}).get("scenario") if age in events or winter else None}
    return sorted(ages), [rows[a] for a in sorted(rows)], roots, events


def build(target, initial=0, *, candidate=None, series=(), references=(), recent=False, pliocene=False):
    ages, rows, roots = SAMPLES, list(FRAMES.values()), {}
    links, events = {}, {}
    manifest = None
    if pliocene:
        from recent_schedule import MANIFEST, pliocene_years
        manifest = json.loads(MANIFEST.read_bytes())
        ages = [2.58, *(year / 1e6 for year in pliocene_years()), 5, 5.5, 6]
        initial = 3.2 if 3.2 in ages else ages[1]
    if recent:
        from recent_schedule import MANIFEST, map_years
        if candidate or series or references or any(set(RECENT_BP) - set(v) for v in map_years().values()):
            raise ValueError("The Quaternary comparison needs shared recent dates")
        manifest = json.loads(MANIFEST.read_bytes())
        ages = [y / 1e6 for y in RECENT_BP]
        if initial not in ages:
            raise ValueError("Choose a recent sample for the initial age")
    if candidate or series:
        from build_reconstruction import candidate_path
        ages, rows, roots, events = candidate_schedule([candidate] if candidate else series, references)
        initial = min(roots)
        if series:
            for age, folder in roots.items():
                path = folder / "review.html"
                if not path.is_file():
                    raise FileNotFoundError(path)
                links[age] = quote(Path(os.path.relpath(path, target.parent)).as_posix())
    tier, size = ("high", 4) if candidate else ("medium", 2)
    ids = {row["ma"]: texture_key(row) for row in rows if row["ma"] in ages}
    candidate_ids = {row["ma"]: row["index"] for row in rows if row["ma"] in roots}
    if recent:
        ids = {year / 1e6: f"{year:05d}bp" for year in RECENT_BP}
    if pliocene:
        ids.update({age: f"{round(age*1e6)}bp" for age in ages if age < 5})
    imports, license_text = review.renderer(rows)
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
    for ma in ages:
        root = roots.get(ma, ROOT)
        suffix = ids[ma]
        period = "recent" if suffix.endswith("bp") else "deep_time"
        terrain = frame_key(5) if pliocene and 2.58 < ma < 5 else suffix
        def image(name, mime):
            source = candidate_path(root, name, candidate_ids[ma]) if ma in roots else name
            return review.url((root / source).read_bytes(), mime)

        for mode in ("surface", "topography", "temperature", "rainfall"):
            if mode == "topography" and terrain != suffix:
                continue  # The 5 Ma reference already supplies this file.
            for channel in ("diffuse", "normal", "roughness"):
                if mode != "surface" and channel != "diffuse":
                    continue
                k = size//2 if channel == "roughness" else size
                name = f"textures/{mode}/{period}/{tier}/earth_{channel}_{k}k_{suffix}.jpg"
                maps[name] = image(name, "image/jpeg")
        if roots or (pliocene and terrain == suffix):
            border = frame_key(0) if pliocene and ma <= 2.58 else suffix
            border_period = "recent" if border.endswith("bp") else "deep_time"
            for name in (f"textures/borders/{border_period}/{tier}/earth_borders_{size}k_{border}.png",
                         f"textures/continents_color_id/{period}/medium/earth_continent_id_2k_{suffix}.png",
                         f"textures/continents_outlines/{period}/medium/earth_continent_outline_2k_{suffix}.png"):
                maps[name] = image(name, "image/png")
    page = (HERE / "topography.template.html").read_text(encoding="utf-8")
    values = dict(INITIAL=json.dumps(initial), IMPORTS=imports, LICENSE=license_text, BUTTON=button, KEY=key, KEY_JS=key_js,
                  CSS=(ROOT / "style.css").read_text(encoding="utf-8"),
                  STOPS=json.dumps(palettes), AGES=json.dumps(ages), IDS=json.dumps(ids), MAPS=json.dumps(maps),
                  CANDIDATE=json.dumps(bool(roots)), REVIEWS=json.dumps(links), EVENTS=json.dumps(events),
                  PLIOCENE=json.dumps(pliocene),
                  SCENARIOS=json.dumps({row["ma"]: row["scenario"] for row in rows if row.get("scenario")}),
                  TIER=tier, SIZE=size, RECENT=json.dumps(manifest),
                  TITLE="Pliocene surfaces" if pliocene else "Quaternary maps" if recent else "Reconstruction series" if series else
                        "Plate reconstruction" if candidate else "Climate and topography")
    if pliocene:
        page = re.sub(r"<small>.*?</small>", '<small>PALEOMAP · <a href="https://doi.org/10.1111/geb.13683">'
                      'Barreto et al. (2023)</a> · Adapted <a href="https://zenodo.org/records/21327244">'
                      'PALEO-PGEM-Series</a> · <a href="https://creativecommons.org/licenses/by/4.0/">'
                      'CC BY 4.0</a> · 5 Ma terrain for Pliocene estimates</small>', page)
    if recent:
        page = page.replace("<small>Scotese", "<small>ETOPO 2022 &middot; Toronto ice &middot; "
                            "Beyer et al. &middot; Scotese")
    if series:
        page = page.replace("<small>Scotese", "<small>GPlates · Interpolated geography and climate · Scotese")
    if candidate is not None:
        link = (' · <a href="../validation/index.html">Validation</a>' if
                (target.parent.parent / "validation/index.html").exists() else '')
        if initial in events:
            event = events[initial]
            caption = (f'Model {event["model"]} at {event["model_ma"]} Ma'
                       if "model_ma" in event else "Illustrative water level · model context")
            link += f' · <a href="https://doi.org/{event["doi"]}" target="_blank" rel="noopener">{caption}</a>'
            original = candidate.parent / "background" / candidate.name / "review.html"
            if original.is_file():
                url = quote(Path(os.path.relpath(original, target.parent)).as_posix())
                link += f' · <a href="{url}" target="_blank" rel="noopener">Same age without drawdown</a>'
        page = re.sub(r"<small>.*?</small>", '<small>Scotese (2016) · PALEOMAP · GPlates · '
                      f'Interpolated elevation and climate{link}</small>', page)
    for name, value in values.items():
        page = page.replace(f"__{name}__", str(value))
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(page, encoding="utf-8")
    print(f"Saved {len(maps)} embedded maps at {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--recent", action="store_true", help="Compare 14 Quaternary dates at 2K")
    mode.add_argument("--pliocene", action="store_true", help="Compare the 2.58–6 Ma sequence at 2K")
    mode.add_argument("--candidate", type=Path, help="Local reconstruction folder to compare at 4K")
    mode.add_argument("--series", type=parse_age, nargs="+", help="Compare candidate ages in one 2K viewer")
    parser.add_argument("--references", type=parse_age, nargs="+", default=[],
                        help="Also include these scheduled ages alongside the series anchors")
    parser.add_argument("--initial", type=float, help="Initial sample in Ma")
    args = parser.parse_args()
    default = (args.candidate if args.candidate else HERE / "output/maps") / "review.html"
    if args.pliocene:
        build(args.out or HERE / "output/pliocene/review.html", pliocene=True)
    elif args.series:
        from build_reconstruction import OUTPUT, name
        build(args.out or OUTPUT / "index.html", series=[OUTPUT / name(a) for a in args.series],
              references=args.references)
    else:
        if args.references:
            parser.error("--references requires --series")
        if args.recent:
            default = HERE / "output/recent/maps/review.html"
        initial = args.initial if args.initial is not None else (.021 if args.recent else 0)
        if not args.recent and initial not in SAMPLES:
            parser.error(f"--initial must be one of {SAMPLES}")
        build(args.out or default, initial, candidate=args.candidate, recent=args.recent)
