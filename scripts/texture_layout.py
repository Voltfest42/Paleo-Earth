"""Shared allowlist for the application texture package and staging upload."""

SURFACE = "textures/surface"
DIFFUSE_MAPS = ("textures/topography", "textures/temperature", "textures/rainfall")
BORDERS = "textures/borders"
TIERS = {"high": (4, 2), "medium": (2, 1), "low": (1, 1)}


def texture_layout():
    """Map each site-relative key to (format, pixel mode, width)."""
    files = {}
    for tier, (size, rough) in TIERS.items():
        for frame in range(1, 110):
            for channel in ("diffuse", "normal", "roughness"):
                k = rough if channel == "roughness" else size
                mode = "L" if channel == "roughness" else "RGB"
                files[f"{SURFACE}/{tier}/earth_{channel}_{k}k_{frame}.jpg"] = ("JPEG", mode, k * 1024)
            for folder in DIFFUSE_MAPS:
                files[f"{folder}/{tier}/earth_diffuse_{size}k_{frame}.jpg"] = ("JPEG", "RGB", size * 1024)
            files[f"{BORDERS}/{tier}/earth_borders_{size}k_{frame}.png"] = ("PNG", "RGBA", size * 1024)
    return files
