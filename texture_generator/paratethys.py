"""Regional water proxy for the Caspian sector of the Eastern Paratethys."""
import cv2
import numpy as np

AGES = (10, 15)


def basin(z):
    """Trace the enclosed first 40 m terrace from the south Caspian depression."""
    h, w = z.shape
    if w != 2*h:
        raise ValueError("Expected a complete equirectangular grid")
    scale = w / 360
    y, x = round(35 * scale), round(222 * scale)
    region = np.s_[y:round(56 * scale), x:round(239 * scale)]
    # Do not raise global sea level or pick up the Black Sea and other lowlands.
    low = (z[region] <= 40).astype(np.uint8)
    seed = int(231*scale)-x, int(50*scale)-y  # 51 E, 40 N
    if not low[seed[1], seed[0]]:
        raise ValueError("Caspian seed is outside the low terrace")
    cv2.floodFill(low, None, seed, 2, flags=4)
    wet = low == 2
    if wet[[0, -1]].any() or wet[:, [0, -1]].any() or wet.sum() < 30 * scale**2:
        raise ValueError("Unexpected extent of the Caspian terrace")
    return region, wet


def restore(z, age):
    """Encode the inferred lake at the 5 Ma grid's water datum. Retain deeper cells."""
    if age in AGES:
        region, wet = basin(z)
        np.minimum(z[region], 0, out=z[region], where=wet)


def correct_reference(source, age):
    """Apply the same single regional exception to the unedited Blender reference."""
    if age not in AGES:
        return source
    from earth import load_dem
    from frames import frame_id
    from reference_data import WORK
    path = WORK / f"paleodems/{frame_id(age)}_paleodem_{age}.nc"
    region, wet = basin(load_dem(source.shape[1], path))
    result = source.copy()
    result[region][wet] = 0
    return result
