"""Shared modern and reconstructed materials for the recent-past preview.

Age is always integer years BP here. Only the deep-time material function
receives Ma. No set of already rendered RGB maps is cross-faded.
"""
from functools import lru_cache

import cv2
import numpy as np

import earth
import materials
import paleoland
import recent
from earth import blur, sample, saturate, smooth
from reference_data import SOURCES, digest, marble

# Artistic cover targets for Beyer biome IDs. These encode the visual
# differences between canopy, grassland, sparse tundra and mineral ground.
# Water (0) and ice (28) have their own masks and never act as vegetation.
COVER = np.array([0, .98, .93, .78, .87, .87, .90, .85, .83, .78, .76, .68,
                  .58, .26, .27, .49, .55, .57, .41, .40, .37, .015, .18,
                  .27, .18, .10, .06, .015, 0], np.float32)


def cover_fields(biome, npp):
    """Continuous optical cover and confidence, preserving missing cells."""
    valid = np.isfinite(npp) & (biome > 0) & (biome < 28)
    classes = np.where(valid, biome, 0).astype(np.int32)
    productivity = np.sqrt(saturate(np.where(valid, npp, 0) / 1150))
    target = .57 * COVER[classes] + .43 * productivity
    support = blur(valid.astype(np.float32), .85)
    return blur(target, .85) / np.maximum(.001, support), saturate(support)


def ecology(now, then, baseline, data):
    """Weight changes locally so stable regions retain more satellite detail."""
    reference, known = now
    cover, confidence = then
    temp0, rain0 = baseline
    delta_t = np.abs(data["temperature_c"] - temp0)
    # A relative change is useful in dry climates. The offset suppresses
    # large ratios from tiny absolute changes in hyper-arid cells.
    delta_p = np.abs(np.log((data["precipitation_mm_year"] + 140) / (rain0 + 140)))
    changed = np.maximum(smooth(1.0, 10., delta_t), smooth(.12, 1.05, delta_p))
    changed = np.maximum(changed, smooth(.05, .50, np.abs(cover-reference)) * known * confidence)
    changed = blur(changed * data["climate_support"], 1.1)
    return cover, confidence, saturate(changed)


def retention(age, changed):
    # Gradual decline toward a fully procedural surface at 100 ka.
    return np.float32(max(0, 1 - age/100000)**1.5) * (1 - .92 * changed)


def photo_support(data, modern_ice):
    """Feather inward only where an old shoreline now adjoins dry ground."""
    support = data["satellite_support"]
    synthetic = (data["land"] & ~data["ice"] & ~support).astype(np.float32)
    nearby = blur(synthetic, max(.7, support.shape[1]/2400))
    # Do not let the shape of the low-resolution biome grid appear as
    # a colour boundary behind a partially glaciated mountain.
    expanded = data["ice"] & ~modern_ice & data["land"]
    edge = blur(recent.resize(expanded.astype(np.float32), 1440), 1.65)
    transition = recent.resize(smooth(.005, .42, edge), support.shape[1])
    return support * (1 - smooth(.01, .54, nearby)) * (1 - transition), edge


def mountain_ice(data, bed, modern_ice, thickness, fall):
    """Estimate fractional cover inside coarse, newly glaciated mountain cells."""
    w = bed.shape[1]
    h = np.maximum(0, bed + fall)
    # Fine terrain modulates the snow line where the model gives only tens
    # of metres of ice in a whole degree cell. Leave shelves and domes intact.
    coarse = recent.resize(h, 720)
    regional = recent.resize(blur(coarse, 1.5), w)
    # Include low valleys beside peaks. A single cell marked as ice in
    # a mountain range can span both a summit and a lowland plain.
    peaks = cv2.dilate(np.pad(coarse, ((0,0),(3,3)), mode="wrap"),
                       np.ones((7,7), np.uint8))[:,3:-3]
    high = recent.resize(blur(smooth(1050, 1850, peaks), .9), w)
    altitude = smooth(1850, 3550, h)
    metres = recent.resize(thickness, w)
    cover = smooth(60, 350, metres + 130 * altitude + .17 * (h - regional))
    cover = 1 - high * (1 - cover)
    # Give the coarse terrestrial margin a narrow transition inside the
    # approved extent. Preserve grounded marine basins and floating shelves.
    radius = max(2, round(w/950))
    padded = np.pad(data["ice"].astype(np.uint8), ((0,0),(radius,radius)), mode="wrap")
    inside = cv2.distanceTransform(padded, cv2.DIST_L2, 5)[:,radius:-radius]
    cover *= smooth(0., 1., (inside - .3) / radius)
    cover[~data["ice"] | modern_ice | data["floating_ice"] | (bed+fall <= 0)] = 1.
    return cover


def relief(data, modern, fall, cover, bed):
    """One elevation field for slopes, including marine shelves of glacial ice."""
    z = data["elevation_m"]
    width = z.shape[1]
    sigma = max(.55, width/12000)
    terrain = np.maximum(z, 0)
    # Retain modern mountain relief. Blend in measured coastal topography
    # near present sea level to avoid a ridge along the former shoreline.
    keep = smooth(0, 90, z-fall) * data["satellite_support"]
    terrain += (modern + fall - terrain) * keep
    terrain[data["ice"]] = np.maximum(0, bed[data["ice"]] + fall)
    ice = data["ice"].astype(np.float32)
    radius = max(1., width/1800)
    # Limit ice slopes near coarse margin pixels. Smooth the ice surface
    # independently of submerged bedrock, including on floating shelves.
    sheet = blur(data["ice_surface_m"], radius)
    sheet /= np.maximum(.001, blur(ice, radius))
    terrain += (sheet - terrain) * ice * cover
    return blur(terrain, sigma)


def pack_ice(modern, fall):
    """Illustrative extension of the annual OISST pack, separate from shelves."""
    if fall <= 0:
        return modern
    h, w = modern.shape
    # Sample closer to the pole as sea level falls. No claim of quantitative
    # past ocean climate is made from the terrestrial Beyer temperature grid.
    lat = 90 - (np.arange(h, dtype=np.float32)+.5) * (180/h)
    limit = smooth(43, 62, np.abs(lat))
    reach = np.sign(lat) * limit * min(fall / 125, 1) * 5.
    rows = (np.arange(h, dtype=np.float32) - reach * (h/180)).clip(0, h-1)
    shifted = cv2.remap(modern, *np.meshgrid(np.arange(w, dtype=np.float32), rows),
                        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return np.maximum(modern, .82 * shifted + .18 * modern)


class Detail:
    """Reuse the same mineral and forest coordinates throughout this short span."""
    def __init__(self, seed, bed):
        self.model = paleoland.LandDetail(seed, 0, paleoland.analogs()[-1])
        self.possible = bed > -150
        self.cache = {}

    def sample(self, above, start):
        key = (start, len(above))
        if key not in self.cache:
            area = self.possible[start:start+len(above)]
            self.cache[key] = self.model.sample(area, start)
        return self.cache[key]


def recent_land(inputs, settings, band, mask, above, t, rain, h, rugged, variability, fine):
    """Blend ice-free land materials before shared snow, water and PBR passes."""
    w, y, end = above.shape[1], band.start, band.stop
    sample_band = lambda a: sample(a, w, y, end)
    cover, confidence, changed = map(sample_band, inputs["ecology"])
    supported = inputs["eligible"][band] * above
    photo = mask("satellite", inputs["photo"][band] * retention(inputs["years"], changed), supported)
    # Render the modern endpoint with its own annual climate and satellite
    # details. Historical rainfall is in mm/year until the ancient shader.
    modern = inputs["modern"]
    temp0, rain0 = modern["climate"]
    def original(name, value, support):
        return np.minimum(saturate(value), support)
    present = materials.modern_land(modern, settings, band, original, above,
                                    sample(temp0, w, y, end, nodes=True), sample_band(rain0),
                                    h, rugged, variability, fine)

    def historical(name, value, support):
        if name == "vegetation":
            # Use terrestrial productivity without replacing the subgrid
            # contrast from terrain, water availability and local texture.
            value = value + .59 * confidence * (cover - value)
        elif name == "aridity":
            value = value * (1 - .83 * cover * confidence)
        return original(name, value, support)

    past = paleoland.ancient_land(inputs, settings, band, historical, above, t, rain/365.,
                                  h, rugged, variability, fine)
    # Paint the effective masks once. The existing final material pass uses
    # the very same values for snow, roughness and normal attenuation.
    names = ("snow", "vegetation", "aridity", "rock")
    ground = above * inputs["bare"][band]
    # Let the snow response follow temperature a bit ahead of colour fade.
    result = []
    colour = materials.mix(past[0], present[0], photo)
    for name, old, new in zip(names, present[1:], past[1:]):
        weight = photo * (1 - .35 * changed) if name == "snow" else photo
        value = new + (old - new) * weight
        if name == "snow":
            # Windblown seasonal snow on land beyond the expanding margin.
            # The glacier classification and coastline are left untouched.
            near = sample_band(inputs["near_ice"])
            frost = smooth(.015, .48, near)
            drift = smooth(-.25, .65, .56 * variability + .24 * fine + frost - .33)
            value += (1 - value) * .85 * frost * drift * (1 - smooth(5, 16, t))
        painted = mask(name, value, ground)
        if name != "snow":
            # A mask brush also needs to affect pigment on the satellite
            # branch. Leave the automatic result alone wherever unpainted.
            low, high = {"vegetation": ((140,115,74),(41,69,32)),
                         "aridity": ((85,89,61),(213,175,125)),
                         "rock": ((99,99,65),(133,123,105))}[name]
            delta = (painted - value) * ground
            colour = materials.mix(colour, high, np.maximum(delta, 0))
            colour = materials.mix(colour, low, np.maximum(-delta, 0))
        result.append(painted)
    return colour, *result


class Surfaces:
    """Load and verify inputs once per batch. Frames do not depend on order."""
    def __init__(self, width, settings):
        self.run = recent.Reconstruction(width, retain_colour=True)
        self.width = width
        self.settings = settings
        self.noise = materials.noise_source(settings["seed"])
        self.noise_maps = {}
        self.detail = Detail(settings["seed"], self.run.bed)
        self.modern = dict(land_color=self.run.regional.colour, snow=self.run.regional.snow,
                           detail=earth.fine_detail(width), climate=self.run.climate.baseline[:2])
        for path in (SOURCES / earth.ICE, SOURCES / marble(1,21600), SOURCES / marble(8,21600)):
            self.run.hashes[path.name] = digest(path)
        # Reuse fault-free, time-stable texture samples for the rock mask.
        self.grain = np.empty((*self.run.bed.shape, 3), np.int8)
        for start in range(0, width//2, 128):
            stripe = self.grain[start:start+128]
            fields = self.detail.sample(self.run.bed[start:start+len(stripe)], start)
            for i, field in enumerate(fields[:3]):
                stripe[...,i] = np.rint(field * 36).clip(-127,127).astype(np.int8)
        self.cover = lru_cache(maxsize=3)(self._cover)
        self.reference = self.cover(0)

    def _cover(self, age):
        read = self.run.climate.read
        return cover_fields(read("biome", age), read("npp", age))

    def prepare(self, age, data):
        climate = self.run.climate
        a, b, t = recent.bracket(recent.analogue_dates(age)[0], sorted(climate.series["npp"][2]))
        left, right = self.cover(a), self.cover(b)
        # Interpolate continuous cover, never the numerical biome IDs.
        weight = left[1]*(1-t) + right[1]*t
        cover = (left[0]*left[1]*(1-t) + right[0]*right[1]*t) / np.maximum(.001, weight)
        response = ecology(self.reference, (cover, weight), climate.today, data)
        fall = -recent.sea_level(age)
        pack = pack_ice(climate.baseline[2], fall)
        ice = mountain_ice(data, self.run.bed, self.run.regional.modern,
                           self.run.regional.thickness_at(age), fall)
        h = relief(data, self.run.regional.height, fall, ice, self.run.bed)
        bare = data["land"] & (~data["ice"] | (ice < 1))
        lakes = self.run.regional.lakes * data["satellite_support"]
        photo, edge = photo_support(data, self.run.regional.modern)
        return dict(years=age, age=age/1e6, dem=data["elevation_m"], height=h,
                    glacier=data["ice"].astype(np.float32), ice_cover=ice, lake=lakes, bare=bare,
                    eligible=data["satellite_support"], photo=photo, near_ice=edge,
                    ecology=response, modern=self.modern, land_shader=recent_land,
                    climate=(data["temperature_c"], data["precipitation_mm_year"], pack),
                    temp_nodes=False, rain_nodes=False, noise=self.noise,
                    noise_maps=self.noise_maps, land_detail=self.detail, detail=self.grain)
