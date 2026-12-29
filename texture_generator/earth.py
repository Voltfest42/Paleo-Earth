"""Build the 0 Ma input layers. All fields are north up, antimeridian at the edges."""
import calendar

import cv2
import numpy as np
from netCDF4 import Dataset
from PIL import Image

from reference_data import DEM, HEIGHT, ICE, RAIN, SOURCES, TEMP, marble

DAYS = np.array([calendar.monthrange(2001, m)[1] for m in range(1, 13)], np.float32)


def saturate(x):
    return np.clip(x, 0, 1)


def smooth(lo, hi, x):
    t = saturate((x - lo) / (hi - lo))
    return t * t * (3 - 2 * t)


def resize(field, width, method=cv2.INTER_LINEAR):
    return cv2.resize(field, (width, width // 2), interpolation=method)


def blur(field, sigma):
    """Wrap across the date line, never mix the poles."""
    n = int(np.ceil(4 * sigma))
    wrapped = cv2.copyMakeBorder(field, 0, 0, n, n, cv2.BORDER_WRAP)
    return cv2.GaussianBlur(wrapped, (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)[:, n:-n]


def sample(field, width, start, end, nodes=False):
    """Interpolate a global field to a stripe of pixel centres, including the seam."""
    h, w = field.shape[:2]
    x = (np.arange(width, dtype=np.float32) + .5) * (w / width)
    y = (np.arange(start, end, dtype=np.float32) + .5) * (2 / width)
    if nodes:  # Includes both poles, excludes duplicated longitude
        y *= h - 1
    else:
        x -= .5
        y = y * h - .5
    return cv2.remap(field, *np.meshgrid(x, np.clip(y, 0, h - 1)),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)


def load_dem(width, path=DEM):
    with Dataset(path) as ds:
        z = ds["z"][:-1, :-1].filled(0).astype(np.float32)
        if z.shape != (1800, 3600) or not np.isclose(ds["latitude"][0], 90) or not np.isclose(ds["longitude"][0], -180):
            raise ValueError(f"Unexpected PaleoDEM registration in {path}")
    # Match paleodem_heightmap.py exactly, including its half-cell convention.
    return resize(z, width)


def temperature(path):
    temp = np.loadtxt(path, delimiter=",", dtype=np.float32)
    if temp.shape != (181, 361) or not np.isfinite(temp).all():
        raise ValueError("Expected 1-degree temperature nodes")
    # The first two pole samples contain the colorbar limits 50/-55.
    temp[0] = np.median(temp[0])
    temp[-1] = np.median(temp[-1])
    temp[:, 0] = .5 * (temp[:, 0] + temp[:, -1])
    return temp[:, :-1]


def climate():
    temp = temperature(TEMP)

    def monthly(name, variable, shape):
        with Dataset(SOURCES / name) as ds:
            values = ds[variable][:]
            if values.shape != (12, *shape) or not np.isclose(ds["lon"][0], 180/shape[1]) or not np.isclose(ds["lat"][0], -90 + 90/shape[0]):
                raise ValueError(f"Unexpected grid in {name}")
            # OISST marks ice-free water as missing, as well as land. Average over
            # the full year, then clip to the independent surface masks.
            values = np.roll(values.filled(0)[:, ::-1], shape[1] // 2, axis=2)
            return np.tensordot(DAYS, values, axes=1).astype(np.float32)

    rain = monthly(RAIN, "precip", (72, 144))  # mm/day -> mm/year
    pack = monthly(ICE, "icec", (720, 1440)) / DAYS.sum()
    if not (0.90 < pack.max() <= 1.001 and 1000 < rain.max() < 15000):
        raise ValueError("Unexpected climate units")
    return temp, rain, blur(pack, .75)


def lake_coverage(peak_green, width):
    """Keep perennial dark components enclosed by brighter satellite land."""
    water = (peak_green < 17).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(water, connectivity=8)
    area = stats[:, cv2.CC_STAT_AREA]
    # Drop the ocean (including components split at the antimeridian), the
    # background label and isolated JPEG/shadow pixels.
    enclosed = (area >= 4) & (area < 6000)
    enclosed[0] = False
    enclosed[np.unique(labels[:, [0, -1]])] = False
    lakes = enclosed[labels].astype(np.float32)
    return resize(lakes, width)


def annual_land(width):
    """Estimate snow occurrence and the appearance of exposed land separately."""
    shape = (2700, 5400)
    color = np.zeros((*shape, 3), np.float32)
    weight = np.zeros(shape, np.float32)
    snow = np.zeros(shape, np.float32)
    weakest = np.ones(shape, np.float32)
    peak_green = np.zeros(shape, np.uint8)
    for m, days in enumerate(DAYS, 1):
        img = cv2.imread(str(SOURCES / marble(m)), cv2.IMREAD_COLOR)
        if img is None or img.shape[:2] != shape:
            raise ValueError(f"Unexpected image for month {m}")
        np.maximum(peak_green, img[..., 1], out=peak_green)
        b, g, r = [c.astype(np.float32) for c in cv2.split(img)]
        # Snow is bright in blue as well as red. Warm sand stays chromatic.
        white = smooth(55, 152, b) * (1 - smooth(10, 48, r - b))
        snow += white * days
        np.minimum(weakest, white, out=weakest)
        valid = smooth(7, 24, g) * smooth(-6, 9, g - b)
        w = (1 - white) ** 3 * valid * days
        weight += w
        for c, value in enumerate((r, g, b)):
            color[:, :, c] += value * w
    del img, b, g, r, w, valid, white
    # Propagate nearby land color onto coastal cells where the satellite mask
    # and PaleoDEM differ. No satellite ocean colors are sampled by the shader.
    for sigma in (1, 4, 12):
        missing = weight < 5
        den = blur(weight, sigma)
        for c in range(3):
            dst = color[:, :, c]
            dst[missing] = blur(dst, sigma)[missing]
        weight[missing] = den[missing]
    color /= np.maximum(1, weight[:, :, None])
    color[weight < 1] = [89, 85, 63]
    color = np.clip(color, 0, 255).astype(np.uint8)
    snow /= DAYS.sum()
    # Antarctica includes large floating shelves. Greenland and smaller land
    # glaciers are limited to exposed geography later, not to one latitude band.
    glacier = smooth(.70, .97, snow) * smooth(.08, .73, weakest)
    south = int(shape[0] * 150 / 180)
    glacier[south:] = smooth(.14, .75, snow[south:])
    return (resize(color, width), resize(snow, width), resize(glacier, width),
            lake_coverage(peak_green, width))


def relief(width):
    # This verified TIFF is larger than Pillow's default decompression guard.
    old_limit = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 21600 * 10800
        with Image.open(SOURCES / HEIGHT) as im:
            if im.size != (21600, 10800) or im.mode != "L":
                raise ValueError("Expected the grayscale GEBCO land elevation raster")
            # Convert to 16-bit before averaging to retain sub-level detail.
            encoded = np.asarray(im, dtype=np.uint8).astype(np.uint16) * 256
    finally:
        Image.MAX_IMAGE_PIXELS = old_limit
    # Approximate scale for visual relief only. GEBCO imagery is quantized.
    surface = resize(encoded, width, cv2.INTER_AREA).astype(np.float32) * (26.0 / 256)
    return blur(surface, max(.5, width / 12500))


def fine_detail(width):
    """High frequency summer land contrast. Suppress water, snow and hard edges."""
    output = np.empty((width // 2, width), np.float32)
    for month in (1, 8):
        photo = cv2.imread(str(SOURCES / marble(month, 21600)), cv2.IMREAD_GRAYSCALE)
        if photo is None or photo.shape != (10800, 21600):
            raise ValueError("Unexpected detail source")
        gray = resize(photo, width, cv2.INTER_AREA).astype(np.float32)
        del photo
        low = blur(gray, max(.8, width / 3500))
        signal = np.clip((gray - low) / (low + 30), -.32, .32)
        signal *= smooth(15, 40, low) * (1 - smooth(170, 212, low))
        signal *= smooth(9, 24, gray) * (1 - smooth(180, 214, gray))
        if month == 1:
            output[:] = signal
        else:
            north = smooth(-14, 14, 90 - (np.arange(width // 2, dtype=np.float32) + .5) * 360 / width)
            output += (signal - output) * north[:, None]
    return output
