"""Fetch terrain and annual fields for the Pleistocene workspace.

The reconstruction itself never downloads anything. Re-running verifies and
reuses completed files. PMIP4 names and checksums are from the ICE-6G_C table.
"""
import argparse
import gzip
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from reference_data import HERE, SOURCES, digest

ROOT = SOURCES / "recent"
ICE = {name: md5 for md5, name in (line.split() for line in
       (HERE / "ice6g.md5").read_text().splitlines())}
ETOPO = "ETOPO_2022_v1_60s_N90W180_bed.nc"
GEOTIFF = ETOPO[:-3] + ".tif"
TIFF_URL = "https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/60s_bed_elev_gtif/" + GEOTIFF
# Pin the complete v1 GeoTIFF used by the initial build.
TIFF_SHA = "a2cc72f8a4292dee928f439069457cdefc1fba319876807c626edce40258ba7a"
PMIP = "https://pmip4.lsce.ipsl.fr/doku.php/data:ice_ice6g_c"
FIGSHARE = "https://ndownloader.figshare.com/files/"
BIO = "Beyer2020_all_vars_v1.0.0.nc"
BIO_MD5 = "79bd67e0c4d2ba07adfbe95fb691210e"
TORONTO = "https://www.atmosp.physics.utoronto.ca/~peltier/"
THICK = "ICE-6G_C_IceThickness_1deg.nc"
THICK_SHA = "11467ba5b7c5fb43956502c30e85072b63e057024971b127fc9b75cd848fb20a"
BED_BYTES = 491284376
MAGIC = (b"CDF", b"\x89HDF\r\n\x1a\n")


def request(url, timeout=30):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("Expected HTTPS download")
    return urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": "PaleoEarth/1.0 (paleogeography research)"}), timeout=timeout)


def check_nc(path, md5=None):
    with path.open("rb") as f:
        if not f.read(8).startswith(MAGIC):
            raise ValueError(f"{path.name} is not a NetCDF file")
        if md5:
            f.seek(0)
            if hashlib.file_digest(f, "md5").hexdigest() != md5:
                raise ValueError(f"Publisher checksum mismatch for {path.name}")


def fetch(url, name, md5=None, sha256=None):
    path = ROOT / name
    note = path.with_suffix(".source.json")
    if path.exists():
        check_nc(path, md5)
        expected = sha256 or (json.loads(note.read_text())["sha256"] if note.exists() else None)
        if expected and digest(path) != expected:
            raise ValueError(f"Local file changed: {path}")
        return
    print("Downloading", name, flush=True)
    part = path.with_suffix(".nc.part")
    try:
        with request(url, 180) as response, part.open("wb") as out:
            size = response.headers.get("Content-Length")
            compressed = url.endswith(".gz")
            source = gzip.GzipFile(fileobj=response) if compressed else response
            shutil.copyfileobj(source, out, length=1024**2)
        if not compressed and size and part.stat().st_size != int(size):
            raise ValueError(f"Short download for {name}")
        check_nc(part, md5)
        checksum = digest(part)
        if sha256 and checksum != sha256:
            raise ValueError(f"Unexpected data revision or damaged file: {name}")
        record = {"url": url, "sha256": checksum, "publisher_md5": md5}
        part.replace(path)
        note.write_text(json.dumps(record, indent=2))
    finally:
        part.unlink(missing_ok=True)
    print("Saved", name, flush=True)


def ice(base):
    if not base and not all((ROOT / name).is_file() for name in ICE):
        with request(PMIP) as response:
            page = response.read().decode("utf-8", "replace")
        links = re.findall(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', page, re.S | re.I)
        directories = [html.unescape(href) for href, label in links
                       if "ice_sheet download" in label.lower()]
        if not directories:
            raise ValueError("PMIP4 download directory unavailable. Supply --ice-base.")
        base = urllib.parse.urljoin(PMIP, directories[0])
        print("PMIP4 directory", base)
    for name in ICE:
        fetch((base or "").rstrip("/") + "/" + name, name, ICE[name])


def check_tiff(path, *, decode=False):
    from PIL import Image
    import math

    limit = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 21600 * 10800
        with Image.open(path) as im:
            if im.format != "TIFF" or im.mode != "F" or im.size != (21600, 10800):
                raise ValueError("Expected the global 60 arc-second NOAA bedrock GeoTIFF")
            scale = im.tag_v2.get(33550, ())
            tie = im.tag_v2.get(33922, ())
            if (len(scale) < 2 or len(tie) < 6
                    or not all(math.isclose(float(v), 1/60, abs_tol=1e-8) for v in scale[:2])
                    or not all(math.isclose(float(v), t, abs_tol=1e-6)
                               for v, t in zip(tie[:5], (0, 0, 0, -180, 90)))):
                raise ValueError("Unexpected NOAA GeoTIFF registration")
            if decode:
                import numpy as np
                return np.asarray(im)
    finally:
        Image.MAX_IMAGE_PIXELS = limit


def static_bed():
    """Same bedrock dataset, served independently of THREDDS."""
    path = ROOT / GEOTIFF
    part = path.with_suffix(".tif.part")
    if path.exists():
        check_tiff(path)
        if digest(path) != TIFF_SHA:
            raise ValueError("Local NOAA GeoTIFF changed")
        return
    print("NOAA bedrock GeoTIFF (456 MiB). Keep this window open until saved.")
    if os.name == "nt":
        curl = Path(os.environ["SystemRoot"]) / "System32/curl.exe"
        subprocess.run([str(curl), "-q", "--fail", "--location", "--proto", "=https",
                        "--connect-timeout", "25", "--speed-limit", "512", "--speed-time", "50",
                        "--retry", "2", "--retry-delay", "5", "--continue-at", "-", "--progress-bar",
                        "--output", str(part), TIFF_URL], check=True)
    else:
        with request(TIFF_URL, 120) as r, part.open("wb") as stream:
            shutil.copyfileobj(r, stream, length=2**20)
            if r.headers.get("Content-Length") and stream.tell() != int(r.headers["Content-Length"]):
                raise ValueError("Incomplete GeoTIFF transfer")
    check_tiff(part)
    record = {"url": TIFF_URL, "sha256": digest(part)}
    if record["sha256"] != TIFF_SHA:
        raise ValueError("Unexpected data revision or incomplete NOAA GeoTIFF")
    part.replace(path)
    path.with_suffix(".tif.source.json").write_text(json.dumps(record, indent=2))
    print("Saved", GEOTIFF)


def resume_bed():
    """Resume the THREDDS file only after confirming the server range."""
    url = "https://www.ngdc.noaa.gov/thredds/fileServer/global/ETOPO2022/60s/60s_bed_elev_netcdf/" + ETOPO
    path = ROOT / ETOPO
    if path.exists():
        if path.stat().st_size != BED_BYTES:
            raise ValueError(f"Wrong size for {path.name}")
        return fetch(url, ETOPO)
    part = path.with_suffix(".nc.part")
    offset = part.stat().st_size if part.is_file() else 0
    print(f"NOAA bedrock, {offset // 1048576} MiB on disk. Keep this window open until saved.")
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        if r.status == 206:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
            if not match or int(match[1]) != offset:
                raise ValueError("Unexpected server range")
            total = int(match[3])
        elif r.status == 200:
            total = int(r.headers.get("Content-Length", BED_BYTES))
            offset = 0
        else:
            raise ValueError(f"Unexpected response {r.status}")
        if total != BED_BYTES:
            raise ValueError(f"Unexpected NOAA file size {total}")
        with part.open("ab" if offset else "wb") as stream:
            while chunk := r.read(2**20):
                stream.write(chunk)
                offset += len(chunk)
                print(f"\rNOAA bedrock {offset/total:.1%}", end="", flush=True)
    if offset != total:
        raise ValueError("Incomplete transfer. Run again to resume.")
    check_nc(part)
    record = {"url": url, "sha256": digest(part)}
    part.replace(path)
    path.with_suffix(".source.json").write_text(json.dumps(record, indent=2))
    print("\nSaved", ETOPO)


def terrain():
    if (ROOT / GEOTIFF).exists():
        return static_bed()
    if (ROOT / ETOPO).exists():
        return resume_bed()
    try:
        static_bed()
        return
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"GeoTIFF unavailable ({exc}). Trying NOAA NetCDF.")
    for delay in (5, 15, None):
        try:
            return resume_bed()
        except OSError as exc:
            if delay is None or (isinstance(exc, urllib.error.HTTPError) and exc.code < 500):
                raise
            print(f"{exc}. Retrying in {delay} seconds.")
            time.sleep(delay)


def toronto():
    """Use the Windows certificate store for Toronto where available."""
    url = TORONTO + "datasets/" + THICK + ".gz"
    path = ROOT / THICK
    if os.name != "nt" or path.exists():
        return fetch(url, THICK, sha256=THICK_SHA)
    part = path.with_suffix(".curl.part")
    output = path.with_suffix(".validated.part")
    curl = Path(os.environ["SystemRoot"]) / "System32/curl.exe"
    print("Downloading", THICK, "with Windows curl")
    subprocess.run([str(curl), "-q", "--fail", "--location", "--proto", "=https",
                    "--connect-timeout", "25", "--speed-limit", "512", "--speed-time", "50",
                    "--retry", "2", "--output", str(part), url], check=True)
    with gzip.open(part) as stream, output.open("wb") as target:
        shutil.copyfileobj(stream, target)
    check_nc(output)
    if digest(output) != THICK_SHA:
        raise ValueError(f"Unexpected data revision or damaged file: {THICK}")
    output.replace(path)
    path.with_suffix(".source.json").write_text(json.dumps({"url": url, "sha256": THICK_SHA}, indent=2))
    part.unlink()
    print("Saved", THICK)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--bed-only", action="store_true", help="Only retrieve NOAA bedrock")
    source.add_argument("--skip-bed", action="store_true", help="Ice and climate only")
    parser.add_argument("--pmip", action="store_true", help="Use optional PMIP4 files instead of Toronto")
    parser.add_argument("--ice-base", help="HTTPS directory containing the PMIP4 originals")
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    jobs = {}
    if not args.skip_bed:
        jobs["NOAA bedrock"] = terrain
    if not args.bed_only:
        if args.pmip or args.ice_base:
            jobs["PMIP4"] = lambda: ice(args.ice_base)
        else:
            jobs["Toronto ice"] = toronto
        jobs["Beyer climate"] = lambda: fetch(FIGSHARE + "35116444", BIO, BIO_MD5)
    # Keep one transfer active so progress and errors can be read separately.
    lines = []
    failed = False
    for name, run in jobs.items():
        try:
            run()
            msg = f"{name} verified"
        except Exception as exc:
            failed = True
            msg = f"{name} failed: {exc}"
        print(msg)
        lines.append(msg)
        (ROOT / "download-status.txt").write_text("\n".join(lines), encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
