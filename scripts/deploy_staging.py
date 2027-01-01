"""Publish only the verified PaleoEarth surface release to dev.paleo-earth.com."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.request

from texture_layout import CONTINENTS, BORDERS, SURFACE, DIFFUSE_MAPS, EVENTS, texture_layout

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = "236501162611"
BUCKET = "paleo-earth-staging-" + ACCOUNT
HOST = "dev.paleo-earth.com"
REGION = "us-east-1"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def aws(*args):
    cmd = ["aws", *map(str, args), "--region", REGION, "--no-cli-pager", "--output", "json"]
    result = subprocess.run(cmd, check=True, stdout=subprocess.PIPE)
    return json.loads(result.stdout) if result.stdout.strip() else {}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def staging_distribution():
    require(aws("sts", "get-caller-identity")["Account"] == ACCOUNT, "Unexpected account")
    distributions = aws("cloudfront", "list-distributions")["DistributionList"]["Items"]
    found = [d for d in distributions if HOST in d["Aliases"].get("Items", [])]
    require(len(found) == 1, "Could not uniquely identify staging")
    dist = found[0]
    require(set(dist["Aliases"]["Items"]) == {HOST} and dist["Enabled"], "Unexpected aliases or disabled distribution")
    origin_id = dist["DefaultCacheBehavior"]["TargetOriginId"]
    origins = [o for o in dist["Origins"]["Items"] if o["Id"] == origin_id]
    allowed = {BUCKET + suffix for suffix in (
        ".s3-website-us-east-1.amazonaws.com", ".s3.us-east-1.amazonaws.com", ".s3.amazonaws.com")}
    require(len(origins) == 1 and origins[0]["DomainName"] in allowed
            and not origins[0].get("OriginPath"), "Default origin differs from staging bucket")
    aws("s3api", "head-bucket", "--bucket", BUCKET, "--expected-bucket-owner", ACCOUNT)
    return dist["Id"]


def check_package(revision):
    require(re.fullmatch(r"[a-f0-9]{12}", revision), "Invalid release name")
    dest = ROOT / "scratch/staging-release" / revision
    site = dest / "site"
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    prefix = manifest["prefix"]
    require(prefix == "releases/surface-" + revision
            and manifest.get("surface") == SURFACE and manifest.get("borders") == BORDERS
            and manifest.get("diffuse_maps") == list(DIFFUSE_MAPS),
            "Unexpected deployment prefixes")
    names = set(texture_layout())
    names.update(f"{prefix}/js/{n}.js" for n in ("app","chat","config","gauges","globe","regions","samsungFix","slider","timeline","tour","tts"))
    names.update((f"{prefix}/data/frames.json", f"{prefix}/data/summaries.json", f"{prefix}/data/wiki.json",
                  f"{prefix}/data/recent-frames.json", f"{prefix}/data/recent-gauges.json",
                  f"{prefix}/data/keyframes.json", f"{prefix}/data/climate.json",
                  f"{prefix}/data/regional-events.json",
                  f"{prefix}/data/topography.json", f"{prefix}/data/climate-maps.json", f"{prefix}/css/style.css",
                  f"{prefix}/images/map-types.jpg", "index.html"))
    require(names == set(manifest["files"]) == {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()},
            "Files have changed since validation")
    for name in names:
        path = site / name
        require(path.resolve().is_relative_to(site.resolve()) and sha(path) == manifest["files"][name],
                f"Release file changed: {name}")
    print(f"Validated {len(texture_layout())} textures, code, styles and data.", flush=True)
    return site, prefix, manifest["files"]


def check_cdn(key, expected, attempts=1):
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(f"https://{HOST}/{key}", timeout=25) as response:
                require(response.status == 200 and hashlib.sha256(response.read()).hexdigest() == expected,
                        f"Unexpected response for /{key}")
                if key.endswith(".js"):
                    require("javascript" in response.headers.get_content_type(), "Incorrect script content type")
                if key.endswith(".css"):
                    require(response.headers.get_content_type() == "text/css", "Incorrect stylesheet content type")
                if key.endswith((".jpg", ".png")):
                    mime = "image/png" if key.endswith(".png") else "image/jpeg"
                    require(response.headers.get_content_type() == mime, f"Incorrect image content type for /{key}")
            return
        except (RuntimeError, OSError):
            if attempt + 1 == attempts:
                raise
            time.sleep(5)


def invalidate(distribution, *paths):
    invalidation = aws("cloudfront", "create-invalidation", "--distribution-id", distribution,
                       "--paths", *paths)["Invalidation"]["Id"]
    aws("cloudfront", "wait", "invalidation-completed", "--distribution-id", distribution, "--id", invalidation)
    return invalidation


def publish(revision):
    site, prefix, files = check_package(revision)
    distribution = staging_distribution()
    print("Verified staging bucket and CloudFront distribution for", HOST, flush=True)
    previous = site.parent / ("index-before-" + time.strftime("%Y%m%d-%H%M%S") + ".html")
    require(not previous.exists(), "Backup path already exists")
    meta = aws("s3api", "get-object", "--bucket", BUCKET, "--key", "index.html",
               "--expected-bucket-owner", ACCOUNT, previous)
    old = previous.read_bytes()
    require(b'js/app.js' in old and b'globeContainer' in old, "Staging index is in maintenance or unrecognized")
    print("Previous entry point saved in", previous, flush=True)
    # Browsers may keep textures briefly during playback. Only versioned code and data are immutable.
    textures = "public,max-age=300,s-maxage=86400"
    immutable = "public,max-age=31536000,immutable"
    images = [(folder, "image/jpeg", textures) for folder in (SURFACE, *DIFFUSE_MAPS)]
    images.extend((folder, "image/png", textures) for folder in (*CONTINENTS, EVENTS))
    for folder, mime, cache in [*images,
                                (BORDERS, "image/png", textures), (prefix + "/css", "text/css", immutable),
                                (prefix + "/images", "image/jpeg", immutable),
                                (prefix + "/js", "text/javascript", immutable),
                                (prefix + "/data", "application/json", immutable)]:
        print("Uploading", folder, flush=True)
        aws("s3", "cp", site / folder, f"s3://{BUCKET}/{folder}/", "--recursive", "--no-follow-symlinks",
            "--only-show-errors", "--content-type", mime, "--cache-control", cache)
        listing = aws("s3api", "list-objects-v2", "--bucket", BUCKET, "--prefix", folder + "/",
                      "--expected-bucket-owner", ACCOUNT)
        objects = {o["Key"]:o["Size"] for o in listing.get("Contents", [])}
        for key in files:
            if key.startswith(folder + "/"):
                require(objects.get(key) == (site / key).stat().st_size, f"Remote size mismatch for {key}")
    print("Refreshing map paths in CloudFront before checking the release.", flush=True)
    texture_invalidation = invalidate(distribution, *(f"/{folder}/*" for folder in (SURFACE, *DIFFUSE_MAPS, BORDERS, *CONTINENTS, EVENTS)))
    for key in files:
        if key.startswith((prefix + "/", EVENTS + "/")) or key.endswith(("_000.021ma.jpg", "_000.021ma.png", "_000ma.jpg", "_065ma.jpg", "_540ma.jpg",
                                                         "_000ma.png", "_530ma.png", "_535ma.png", "_540ma.png",
                                                         "_005.5ma.jpg", "_005.5ma.png", "_5340000bp.jpg", "_5340000bp.png",
                                                         "_252ma.jpg", "_252ma.png",
                                                         "_00000bp.jpg", "_21000bp.jpg", "_140000bp.jpg",
                                                         "_2580000bp.jpg", "_21000bp.png", "_2580000bp.png")):
            check_cdn(key, files[key], attempts=2)
    if sha(previous) != files["index.html"]:
        # Abort if someone enabled maintenance or updated the page during the upload.
        aws("s3api", "put-object", "--bucket", BUCKET, "--key", "index.html",
            "--body", site / "index.html", "--expected-bucket-owner", ACCOUNT, "--if-match", meta["ETag"],
            "--content-type", "text/html; charset=utf-8", "--cache-control", "no-cache")
    print("Staging entry point published. Invalidating staging CloudFront cache.", flush=True)
    invalidation = invalidate(distribution, "/", "/index.html*")
    for key in ("", "index.html"):
        check_cdn(key, files["index.html"], attempts=3)
    print(f"Verified https://{HOST}/ release {revision}", flush=True)
    (site.parent / "published.json").write_text(json.dumps(dict(host=HOST,revision=revision,
        invalidation=invalidation, texture_invalidation=texture_invalidation, backup=previous.name)),encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--deploy", action="store_true", help="Publish to AWS staging after validation")
    args = parser.parse_args()
    try:
        if args.deploy:
            publish(args.revision)
        else:
            check_package(args.revision)
    except (OSError, RuntimeError, subprocess.CalledProcessError, KeyError) as err:
        sys.exit(f"Staging stopped. {err}")
