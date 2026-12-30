"""One possible Messinian sequence. Keep bed and water datums separate."""
import cv2
import numpy as np

from earth import blur, smooth
from materials import mix
import paleoland


# García-Castellanos et al. (2025), reference run M0 at 5.546 Ma, Figs. 1–2.
# Apply the published water levels to this project's own interpolated relief.
AGE = 5.5
WEST, EAST = -1795, -1664
SCENARIO = dict(name="Messinian lowstand", model="M0", model_ma=5.546,
                doi="10.1126/sciadv.ads9752", west_m=WEST, east_m=EAST)


def illustration(name, level):
    # Equal surfaces during the shallower stages avoid a step in connected water.
    return dict(name=name, model="illustrative", west_m=level, east_m=level,
                doi=SCENARIO["doi"])


STAGES = {
    5.59: illustration("Messinian drawdown", -200),
    5.56: illustration("Messinian drawdown", -900),
    AGE: SCENARIO,
    5.44: illustration("Messinian lakes", -550),
    5.34: dict(name="Final Messinian lowstand", model="M0", model_ma=5.338,
               west_m=-864, east_m=-864, doi=SCENARIO["doi"]),
}


def close_gateway(bed):
    """Approximate the Gibraltar divide across the shallow passage in the PaleoDEM."""
    scale = bed.shape[1] / 360
    y = np.arange(round(53*scale), round(55*scale))
    x = np.arange(round(173.5*scale), round(175*scale))
    lon = (x + .5)/scale - 180
    lat = 90 - (y[:, None] + .5)/scale
    # Taper into the channel floor, joining the existing shores at a low sill.
    sill = 12 - 380*((lon + 5.75)/.36)**2 - 95*((lat - 36.04)/.69)**4
    cell = np.ix_(y, x)
    bed[cell] = np.maximum(bed[cell], sill)


def water_level(bed, stage=SCENARIO):
    """Find connected marine pixels from inside the basin on the final grid."""
    h, w = bed.shape
    if w != 2*h:
        raise ValueError("Expected a complete equirectangular grid")
    scale = w / 360
    y0, y1 = round(43*scale), round(61*scale)
    x0, x1 = round(172*scale), round(218*scale)
    sea = (bed[y0:y1, x0:x1] <= 0).astype(np.uint8)

    def point(lon, lat):
        return int((lon+180)*scale)-x0, int((90-lat)*scale)-y0

    # Flood both sides in case a land bridge separates them. Fail closed if
    # an edit opens a route into the Atlantic or another unmodelled basin.
    for seed in [point(5, 39), point(18, 35), point(29, 34)]:
        if not sea[seed[1], seed[0]]:
            raise ValueError("Unexpected dry Mediterranean seed")
        if sea[seed[1], seed[0]] == 1:
            cv2.floodFill(sea, None, seed, 2, flags=4)
    inside = sea == 2
    if inside[[0, -1]].any() or inside[:, [0, -1]].any() or inside[point(33, 43)[::-1]]:
        raise ValueError("Mediterranean escaped its divides. Inspect the gateway and source DEM.")
    lon = (np.arange(x0, x1)+.5)/scale - 180
    lat = 90 - (np.arange(y0, y1)+.5)/scale
    # Partition across shallow sills from Tunisia through Sicily to Calabria.
    # This boundary is on exposed ground, never a drawn edge across a lake.
    divide = np.interp(lat, [36.8, 37.6, 38.3, 39.5], [10.5, 13, 15.65, 16.4])
    level = np.zeros_like(bed, dtype=np.int16)
    level[y0:y1, x0:x1] = np.where(inside, np.where(lon < divide[:, None],
                                                    stage["west_m"], stage["east_m"]), 0)
    return level


def prepare_surface(inputs, level):
    """Use local depths for water optics and real bed slopes for normals."""
    bed = inputs["dem"]
    # The ordinary height field already includes land relief above zero.
    # Continue below it down to each lake surface, keeping residual water flat.
    depression = np.minimum(0, np.maximum(bed, level))
    inputs["height"] += blur(depression, max(.65, bed.shape[1]/6600))
    inputs["dem"] = bed - level
    inputs["coastal"][level < 0] = 1
    inputs["water_level"] = level
    inputs["land_shader"] = evaporites
    return inputs


def evaporites(inputs, settings, band, mask, above, t, rain, h, rugged, variability, fine):
    """Bare sediment and patchy pale salt in low, gently sloping areas."""
    level = inputs["water_level"][band]
    dry = (level < 0) & (above > 0)
    if not dry.any():
        return paleoland.ancient_land(inputs, settings, band, mask, above, t, rain, h,
                                     rugged, variability, fine)

    def mineral_mask(name, auto, support):
        # Set the automatic weights before applying the artist's overrides.
        if name in ("vegetation", "snow", "aridity"):
            auto = np.where(dry, np.float32(name == "aridity"), auto)
        return mask(name, auto, support)

    rgb, snow, plants, arid, rock = paleoland.ancient_land(
        inputs, settings, band, mineral_mask, above, t, rain, h, rugged, variability, fine)
    depth = h / np.minimum(level, -1)
    salt = smooth(.12, 1.05, depth + .26*variability + .08*fine) * (1 - .85*rock)
    crust = mix((191, 157, 118), (241, 238, 219), salt)
    crust *= np.clip(1 + .067*variability + .036*fine - .09*rugged, .68, 1.16)[..., None]
    weight = dry * arid * (1 - plants) * (.42 + .54*salt)
    return mix(rgb, crust, weight), snow, plants, arid, rock
