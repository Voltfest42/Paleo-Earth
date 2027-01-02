"""Northern Yucatán shelf approximation. See RECONSTRUCTION.md for evidence and limits."""
import cv2
import numpy as np

import earth
from frames import frame_id
from plate_model import lonlat, xyz
from reference_data import WORK

REGULAR = (55, 60, 65, 70)
RECONSTRUCTED = (56, 66, 67)
CONTROLS = (75, 50)
# The reviewed plate 205 positions keep regular bakes independent of a GPlates install.
# Longitude, latitude, rotation of local east toward north (degrees). See test_yucatan
# for reproduction from the Impact Earth centre and PALEOMAP rotations, anchor 0.
POSE = {
    50: (-76.960662114, 23.704402506, -8.287116302),
    55: (-74.610237174, 24.412093079, -9.836893310),
    56: (-74.186504055, 24.481856110, -10.126420835),
    60: (-72.947248795, 24.780227355, -11.228637429),
    65: (-71.478105470, 25.115980170, -12.601702677),
    66: (-71.010944910, 25.388447753, -12.959885800),
    67: (-70.540571615, 25.657190163, -13.322584185),
    70: (-68.788534448, 25.790336202, -13.692768206),
    75: (-64.689614224, 26.914879597, -14.865816923),
}
NATIVE = 3600
RADIUS = 6371.0
# Generous crop with unchanged margins, in the same half-cell grid as earth.load_dem.
REGION = np.s_[480:840, 900:1350]


def source(age):
    return WORK / f"paleodems/{frame_id(age)}_paleodem_{age}.nc"


def axes(age):
    return local_axes(*POSE[age])


def local_axes(longitude, latitude, rotation):
    lon, angle = np.deg2rad([longitude, rotation])
    east = np.array([-np.sin(lon), np.cos(lon), 0])
    centre = xyz(np.array([[longitude, latitude]]))[0]
    north = np.cross(centre, east)
    return np.stack((np.cos(angle)*east + np.sin(angle)*north,
                     np.cos(angle)*north - np.sin(angle)*east, centre))


def coordinates(age):
    """Distances in km east and north in a plate-fixed azimuthal equidistant projection."""
    row, col = np.mgrid[REGION]
    ll = np.column_stack(((col.ravel()+.5)/10-180, 90-(row.ravel()+.5)/10))
    v = xyz(ll) @ axes(age).T
    angle = np.arccos(np.clip(v[:, 2], -1, 1))
    return (v[:, :2].T * (RADIUS / np.sinc(angle/np.pi))).reshape(2, *row.shape)


def control(age, x, y):
    """Sample an unaffected shelf at the same plate positions."""
    angle = np.hypot(x, y)/RADIUS
    scale = np.sinc(angle/np.pi)/RADIUS
    v = np.stack((x*scale, y*scale, np.cos(angle)), axis=-1)
    ll = lonlat(v.reshape(-1, 3) @ axes(age)).reshape(*x.shape, 2)
    u = (ll[..., 0]+180)*10 - REGION[1].start - .5
    v = (90-ll[..., 1])*10 - REGION[0].start - .5
    bed = earth.load_dem(NATIVE, source(age))[REGION]
    return cv2.remap(bed, u.astype('f'), v.astype('f'), cv2.INTER_LINEAR)


def weight(z, x, y, older, younger, radius):
    # Cover the displaced ridge, including its hollow centre. A native cell here
    # spans about 10.6 km. Taper into the southern coast where either control has land.
    high = (z > 280) & (np.hypot(x, y) < 265) & (x < 105) & (y < 95)
    contours, _ = cv2.findContours(high.astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = cv2.drawContours(np.zeros_like(z, 'uint8'), contours, -1, 1, cv2.FILLED)
    distance = 10.6*cv2.distanceTransform(1-filled, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    platform = np.hypot((x-.12*y)/1.07, y)
    w = np.maximum(1-earth.smooth(10, 65, distance), 1-earth.smooth(111, 165, platform))
    coast = cv2.GaussianBlur(((older > 0) | (younger > 0)).astype('f'), (9, 9), 1.25)
    edge = (1-earth.smooth(225, 287, radius))*earth.smooth(-297, -236, y)
    return cv2.GaussianBlur(np.maximum(w, (1-earth.smooth(.03, .93, coast))*edge), (7, 7), .9)


def restore(bed, age):
    """Lower the native bed once, after any plate interpolation and before resizing."""
    if age not in REGULAR + RECONSTRUCTED:
        return
    if bed.shape != (NATIVE//2, NATIVE):
        raise ValueError("The Yucatán correction requires the native 0.1 degree terrain")
    z = bed[REGION]
    x, y = coordinates(age)
    older, younger = (control(a, x, y) for a in CONTROLS)
    radius = np.hypot((x+15)/1.12, y)
    w = weight(z, x, y, older, younger, radius)

    # Gentle platform slope and a northward trough. The 66 Ma baseline represents
    # the seafloor before the strike. The later basin shoals toward the PETM.
    shape = .65*np.sin((x+y)/42) + .35*np.cos((y-1.6*x)/51)
    shallow = np.clip(-.5*(older+younger), 15, 145)
    shelf = 88 + 39*np.tanh((y+20)/98) + 10*shape
    shelf += (shallow-shelf)*earth.smooth(80, 240, radius)*.47
    channel = (x-19-.20*y-8*np.sin(y/68))/(77+.22*np.clip(y, 0, 320))
    along = earth.smooth(-50, 139, y)
    if age >= 66:
        ramp = 1010*along**1.5
    else:
        shoaling = earth.smooth(55, 60, age)
        basin = ((x+12+.10*y)/98)**2 + ((y-7)/105)**2
        shelf += (185+365*shoaling)*np.exp(-basin**1.65)
        ramp = (370+430*shoaling)*along**1.35
    depth = shelf + ramp*np.exp(-channel**2)
    corridor = earth.smooth(15, 100, y)*(1-earth.smooth(260, 380, y))
    corridor *= 1-earth.smooth(1.0, 1.8, np.abs(channel))
    # Even on a flat test bed, keep the widening Gulf connection local. In the
    # reviewed grids the unmodified seafloor is already deeper at this distance.
    corridor *= 1-earth.smooth(380, 400, np.hypot(x, y))
    change = np.minimum(-depth-z, 0)*np.maximum(w, corridor)
    if change[[0, -1]].any() or change[:, [0, -1]].any():
        raise ValueError("Yucatán correction reached edge of working region")
    z += change


def regular_dem(age, width):
    bed = earth.load_dem(NATIVE, source(age))
    restore(bed, age)
    return earth.resize(bed, width)


def correct_reference(land, age):
    """Remove only newly submerged cells from the original 8K Blender reference."""
    if age not in REGULAR:
        return land
    width = land.shape[1]
    bed = earth.load_dem(NATIVE, source(age))
    dry = earth.resize(bed, width) > 0
    restore(bed, age)
    return np.where(dry & (earth.resize(bed, width) <= 0), 0, land).astype(land.dtype)
