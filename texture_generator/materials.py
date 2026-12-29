"""Shared masks, land materials and water/ice surface synthesis. RGB in sRGB space."""
import cv2
import numpy as np

from earth import sample, saturate, smooth

# The map filenames in overrides/0Ma use these keys. Land is read-only.
MASKS = ("land", "ice", "sea_ice", "lake", "snow", "vegetation", "aridity", "rock")


def mix(a, b, weight):
    if isinstance(a, tuple):
        a = np.array(a, dtype=np.float32)
    if isinstance(b, tuple):
        b = np.array(b, dtype=np.float32)
    return a + (b - a) * weight[..., None]


def noise_source(seed):
    return np.random.default_rng(seed).standard_normal((1024, 1024), dtype=np.float32)


def terrain_noise(source, lat, lon, km):
    """Triplanar sampling weighted away from grazing angles on a unit sphere."""
    x = np.cos(lat) * np.cos(lon)
    y = np.cos(lat) * np.sin(lon)
    z = np.broadcast_to(np.sin(lat), x.shape)
    return triplanar(source, x, y, z, km)


def triplanar(source, x, y, z, km):
    """Sample a wrapped tile at Cartesian coordinates on a unit sphere."""
    radius = 6371 / km
    def noise(u, v):
        p, q = u * radius, v * radius
        # Some OpenCV builds clamp coordinates beyond the first wrapped
        # tile. Keep the cubic kernel within one wrap even for small tiles.
        if radius >= min(source.shape) - 2:
            p %= source.shape[1]
            q %= source.shape[0]
        return cv2.remap(source, p, q, cv2.INTER_CUBIC, borderMode=cv2.BORDER_WRAP)
    wx, wy, wz = np.square(x*x), np.square(y*y), np.square(z*z)
    energy = np.sqrt(wx*wx + wy*wy + wz*wz)
    return (wx*noise(y, z) + wy*noise(z, x) + wz*noise(x, y)) / energy


def slopes(height, width, start, end):
    """Dimensionless slope east and north from heights in metres."""
    here = height[start:end]
    rows = np.arange(start, end)
    latitude = (90 - (rows.astype(np.float32) + .5) * (360 / width))[:, None]
    metres = 40030200 / width
    dx = (np.roll(here, -1, 1) - np.roll(here, 1, 1)) / (2 * metres)
    dx /= np.maximum(np.cos(np.deg2rad(latitude)), .03)
    dy = height[np.maximum(0, rows - 1)] - height[np.minimum(len(height) - 1, rows + 1)]
    dy /= 2 * metres
    return dx, dy


def normal_vectors(dx, dy, strength):
    """OpenGL tangent space, +U east and +V north."""
    x = -dx * strength
    y = -dy * strength
    z = 1 / np.sqrt(1 + x * x + y * y)
    return np.stack((x * z, y * z, z), axis=-1)


def modern_land(inputs, settings, band, mask, above, t, rain, h, rugged, variability, fine):
    # Snow fraction is based on optical occurrence, not a threshold on mean T.
    # Limit false detections in warm deserts and preserve mountain snow.
    cold = np.maximum(1 - smooth(6, 18, t), smooth(2800, 4900, h))
    seasonal = inputs["snow"][band] * cold
    snow = mask("snow", seasonal, above)

    rgb = inputs["land_color"][band].astype(np.float32)
    r, g, b = cv2.split(rgb)
    chroma = smooth(-.12, .20, (g - r) / np.maximum(18, g + r))
    # A relative moisture index for colors, not a quantitative water balance.
    available = rain / np.clip(510 + 39 * t, 300, 1800)
    dry = 1 - smooth(.10, .80, available)
    barren = smooth(45, 154, r) * (1 - chroma)
    arid = mask("aridity", .58 * dry + .42 * barren, above)
    canopy = chroma * (1 - smooth(88, 173, r))
    grows = smooth(-12, 4, t) * smooth(.08, .95, available)
    vegetation = mask("vegetation", .74 * canopy + .26 * grows, above)
    rock = mask("rock", saturate(.67 * rugged + .50 * smooth(1800, 4700, h))
                * (1 - .75 * vegetation), above)

    # Natural cover inferred from climate supplies a muted base. Spatial color
    # variation remains visible, with less photographic detail on settled plains.
    soil = mix((132, 112, 76), (214, 174, 124), arid)
    forest = mix((54, 72, 54), (32, 63, 32), smooth(-5, 23, t))
    biome = mix(soil, forest, vegetation)
    biome = mix(biome, (122, 113, 99), rock)
    # Gentle shadow lift and desaturation for the application's sRGB renderer.
    albedo = rgb * np.array([1.045, 1.075, 1.065], np.float32) + np.array([7, 11, 13], np.float32)
    albedo += .055 * (albedo.mean(axis=2, keepdims=True) - albedo)
    # Avoid reintroducing settlements from the detail pass. This attenuates
    # neutral built-up pixels, but cannot infer all pre-agricultural land use.
    neutral = 1 - smooth(4, 25, np.maximum(r, g) - b)
    settled = neutral * smooth(28, 72, g) * (1 - rock) * (1 - arid)
    fidelity = settings["satellite_weight"] * (1 - .66 * settled)
    land_rgb = mix(biome, albedo, fidelity)
    detail = inputs["detail"][band] * (.31 + .42 * arid + .72 * rock) * (1 - settled)
    modulation = .041 * variability + .018 * fine + detail
    land_rgb *= (1 + settings["detail"] * modulation)[..., None]
    # Ambient microcontrast only. Directional lighting belongs to the viewer.
    land_rgb *= (1 - .10 * rugged)[..., None]
    return land_rgb, snow, vegetation, arid, rock


def surface(inputs, settings, start, end, overrides):
    """Render a latitude stripe. Output masks are the effective material weights."""
    width = inputs["dem"].shape[1]
    band = slice(start, end)
    active = {}
    def mask(name, auto, support=1.0):
        val = auto
        if name in overrides:
            edit = overrides[name]
            if edit.ndim == 2:
                val = edit
            else:
                val = auto + (edit[..., 0] - auto) * edit[..., 1]
        active[name] = np.minimum(saturate(val), support)
        return active[name]

    z = inputs["dem"][band]
    # Apply before classification so all materials share the corrected coast.
    # Keep the source DEM and pixels outside the brush footprint untouched.
    ocean = overrides.get("deep_ocean")
    if ocean is not None:
        ocean = ocean >= .5
        z = np.where(ocean, -4000., z)
    above = (z > 0).astype(np.float32)
    active["land"] = above
    lat = (90 - (np.arange(start, end, dtype=np.float32) + .5) * 360 / width)[:, None]
    lon = (np.arange(width, dtype=np.float32) + .5) * 360 / width - 180
    coords = np.deg2rad(lat), np.deg2rad(lon)
    def noise(km):
        # These fields depend on the seed and coordinates alone. Each batch
        # worker may reuse its stripes across ages at the same resolution.
        cache = inputs.get("noise_maps")
        if cache is None:
            return terrain_noise(inputs["noise"], *coords, km)
        key = (settings["seed"], width, start, end, km)
        if key not in cache:
            cache[key] = terrain_noise(inputs["noise"], *coords, km)
        return cache[key]
    large, mid, fine = noise(86), noise(24), noise(7.5)
    variability = .46 * large + .33 * mid + .21 * fine

    temp, rainfall, mean_ice = inputs["climate"]
    t = sample(temp, width, start, end, nodes=inputs.get("temp_nodes", True))
    rain = sample(rainfall, width, start, end, nodes=inputs.get("rain_nodes", False))
    pack = sample(mean_ice, width, start, end)
    h = inputs["height"][band]
    dx, dy = slopes(inputs["height"], width, start, end)
    rugged = smooth(.013, .135, np.hypot(dx, dy))

    # Permanent ice is an independent surface over the underlying DEM. The
    # Antarctic margin can include marine basins and floating shelves.
    frozen = inputs["glacier"][band]
    if "age" in inputs:
        # Atlas sheet margins include submerged bedrock. Add irregularity
        # only within their narrow antialiased boundary.
        inferred = smooth(.18, .82, frozen + .11 * np.clip(variability, -1.5, 1.5))
        pack = smooth(.06, .95, pack + (.20 * variability + .11 * noise(420)) * (4 * pack * (1 - pack)))
    else:
        inferred = frozen * np.maximum(above, (lat < -60).astype(np.float32))
    ice = mask("ice", inferred, 1.0 if ocean is None else ~ocean)
    if "ice_cover" in inputs:
        # A coarse mountain glacier cell can include exposed valleys. Keep
        # the source extent for audit and apply fractional cover to all PBR
        # channels together. An ice brush takes precedence over that estimate.
        cover = inputs["ice_cover"][band]
        cover = smooth(.04, .96, cover + (.20 * variability + .12 * fine) * (4 * cover * (1 - cover)))
        if "ice" in overrides:
            brush = overrides["ice"]
            opacity = brush[..., 1] if brush.ndim == 3 else 1.
            cover = cover + (1 - cover) * opacity
        ice = active["ice_cover"] = ice * cover
    water = (1 - above) * (1 - ice)
    lake = mask("lake", inputs["lake"][band], above)
    ground = above * (1 - lake) * (1 - ice)
    # Break up the ice margin with a low-amplitude texture. Keep the underlying
    # concentration separate so an RGBA edit can affect just one small patch.
    # Soft edges and small leads in the pack, with no streaks at the pole.
    split = 1 - smooth(.02, .17, np.abs(mid + .31 * fine + .43 * large))
    breakup = (.055 * mid + .05 * fine + .055 * large) * (4 * pack * (1 - pack))
    floating = mask("sea_ice", (pack + breakup - .085 * split * pack) * water,
                    water if ocean is None else water * ~ocean)
    if "age" in inputs:
        # The final ice composite already attenuates the sea by 1 - ice.
        # Undo that factor here to avoid a dark hairline along shelf edges.
        floating = floating / np.maximum(.00001, 1 - ice)
    shader = inputs.get("land_shader", modern_land)
    land_rgb, snow, vegetation, arid, rock = shader(
        inputs, settings, band, mask, above, t, rain, h, rugged, variability, fine)

    # Shallow light scattering dies out completely below 140 m. Deep water
    # has neither bathymetric shading nor bathymetric normal perturbations.
    warm = smooth(7, 27, t)
    shallow = (1 - smooth(0, 140, -z)) ** 1.6
    if "coastal" in inputs:
        # Some ancient shelves are broad terraces at a single depth.
        # Confine turbid water to the shore and fade toward open water.
        shallow *= (.12 + .88 * inputs["coastal"][band]) * (1 + .08 * variability)
    sea = mix((8, 24, 43), (5, 26, 54), warm)
    shoal = mix((23, 55, 74), (19, 90, 110), warm)
    sea = mix(sea, shoal, shallow * settings["shelf"])
    sea *= (1 + .018 * large)[..., None]

    cloudless_ice = mix((180, 203, 214), (238, 244, 246), smooth(0, 1550, h))
    cloudless_ice += (3.3 * variability + 1.7 * fine - 13 * rugged)[..., None]
    ice_color = mix((211, 227, 234), cloudless_ice, smooth(0, 400, h))
    ice_color += (2.5 * variability + fine)[..., None]
    land_rgb = mix(land_rgb, (226, 233, 236), snow)
    lake_rgb = mix((10, 40, 60), (25, 68, 78), warm)
    lake_rgb = mix(lake_rgb, (185, 210, 221), .6 * (1 - smooth(-15, 3, t)))
    land_rgb = mix(land_rgb, lake_rgb, lake)
    sea = mix(sea, (196, 216, 225), floating)
    diffuse = mix(mix(sea, land_rgb, above), ice_color, ice)

    land_rough = .70 + .16 * vegetation + .08 * arid - .07 * rock + .022 * variability
    land_rough += (.83 - land_rough) * snow
    land_rough += (.095 - land_rough) * lake
    ocean_rough = .064 + .032 * shallow
    ocean_rough += (.52 - ocean_rough) * floating
    rough = ocean_rough * (1 - above) + land_rough * above
    rough += (.71 - rough + .023 * variability) * ice

    strength = settings["normal_strength"] * (ground * (1 - .40 * snow) + .33 * ice)
    normals = normal_vectors(dx, dy, strength)
    return active, diffuse / 255, normals, saturate(rough)
