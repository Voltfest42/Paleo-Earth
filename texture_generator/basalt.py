"""An offline, non-emissive flood-basalt material. All distances are in km."""
import cv2
import numpy as np

from earth import saturate, smooth
from materials import mix, noise_source


def field(x, y, relief, edge, sheets, seed, weather):
    """Sample successive lobes on a plate-fixed tangent plane, +y south.

    edge is positive inside mapped volcanic rocks. The illustrative flow
    margins can recede within that area without moving the geological outline.
    weather is a dimensionless art control, not a rate or a vegetation census.
    """
    tile = noise_source(seed)

    def noise(km, offset):
        return cv2.remap(tile, x / km + offset, y / km + 2 * offset,
                         cv2.INTER_CUBIC, borderMode=cv2.BORDER_WRAP)

    hills = noise(112, 90)
    ridges = noise(43, 251)
    blocks = noise(16, 377)
    grain = noise(6, 125)
    # Warp successive sheets in the same drainage direction. A local
    # positive elevation anomaly resists flooding more than a nearby hollow.
    dx = 28 * hills + 11 * ridges + 4 * blocks
    dy = 25 * noise(127, 175) + 10 * noise(45, 70) + 4 * noise(14, 238)
    obstacle = np.clip(relief * .105, -28, 35)
    ground = edge - 10 + 11 * ridges + 5 * blocks + 3 * grain - obstacle
    margin = smooth(0, 7, edge) * smooth(-6, 7, ground)
    # Ancient bare ground can show through even far from the outer margin.
    breaks = .58 * hills + .49 * ridges + .31 * blocks + .16 * grain + obstacle / 35
    exposed = 1 - smooth(.55, 1.65, breaks)
    # Each younger flow covers part of the preceding sheet. The edge of the
    # uppermost sheet alone contributes a broken scarp to the surface.
    fresh = np.zeros_like(x)
    rim = np.zeros_like(x)
    height = np.zeros_like(x)
    for i, (tone, lobes) in enumerate(sheets):
        depth = np.full_like(x, -1e4)
        for cx, cy, a, b, angle in lobes:
            ca, sa = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
            u, v = x + dx - cx, y + dy - cy
            along, across = (u*ca + v*sa)/a, (v*ca - u*sa)/b
            depth = np.maximum(depth, b * (1 - np.hypot(along, across)))
        depth += 6 * noise(31, 310 + i*31) + 2.8 * grain - obstacle
        cover = smooth(-4, 4, depth)
        height += cover * 16
        fresh += (tone - fresh) * cover
        rim = rim * (1-cover) + smooth(-12, -1, depth) * (1 - smooth(-1, 7, depth))
        exposed = np.maximum(exposed, cover)
    # Weathering first breaks up thin edges and low ground. Retain islands
    # of resistant rock instead of applying a uniform fade at later ages.
    resistance = (.71 * noise(78, 64) + .40 * blocks + .25 * grain
                  + .40 * fresh + .33 * smooth(0, 85, edge) + relief * .0014)
    cover = smooth(-1.9, -.38, resistance - 2.2 * weather)
    alpha = margin * exposed * cover
    patina = saturate(.34 + .22 * hills + .17 * ridges + .14 * blocks + weather * .49)
    old = mix((63, 63, 62), (104, 78, 58), patina)
    young = mix((27, 30, 34), (66, 59, 52), np.full_like(x, weather))
    rgb = mix(old, young, fresh)
    texture = 3.8 * hills + 3.6 * ridges + 4.1 * blocks + 5.2 * grain
    rgb += (texture + 23 * rim * saturate(.65 + .3 * ridges))[..., None]
    roughness = saturate(.86 - .12 * fresh + .044 * blocks + .025 * grain + .04 * rim)
    # Metres of small-scale relief for the normal map alone.
    bump = (height + 9 * blocks + 8 * grain + 10 * rim) * (1 - .5 * weather)
    return dict(coverage=alpha, fresh=fresh * alpha, rgb=saturate(rgb / 255),
                roughness=roughness, bump=bump)


def composite(master, channel, material, km_per_pixel, strength):
    """Blend in the same channels as generate.bake. Preserve zero-weight texels."""
    alpha = material["coverage"]
    base = master.astype(np.float32) / 65535
    if channel == "diffuse":
        # Retain underlying high-frequency albedo detail through the flows.
        value = base.mean(axis=2)
        contrast = value - cv2.GaussianBlur(value, (0, 0), 3)
        color = mix(base, material["rgb"] + .48 * contrast[..., None], alpha)
    elif channel == "roughness":
        color = base + (material["roughness"] - base) * alpha
    elif channel == "normal":
        dx, dy = km_per_pixel
        south, east = np.gradient(material["bump"])
        vector = base * 2 - 1
        factor = strength * .001 * alpha * vector[..., 2]
        vector[..., 0] -= east * factor / dx
        vector[..., 1] += south * factor / dy
        vector /= np.maximum(1e-8, np.linalg.norm(vector, axis=2, keepdims=True))
        color = vector * .5 + .5
    else:
        raise ValueError(f"Unknown surface channel {channel}")
    active = alpha > 0
    master[active] = np.rint(saturate(color[active]) * 65535).astype(np.uint16)
