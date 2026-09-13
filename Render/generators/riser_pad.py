"""
generators/riser_pad.py — Riser Pad slicer
Longboard Technology

Takes a master STL (full-height riser body, 0 ≤ Z ≤ master_height) and returns
a watertight STL clipped to the requested center height + wedge angle.

Implementation: 3D boolean subtract via `manifold3d`. The cap face is generated
implicitly by the boolean op — manifold3d guarantees the output is manifold
(watertight) when both inputs are manifold. No 2D triangulation, no Delaunay,
no cap tessellation algorithm.

Coordinate convention (must match master STLs):
    X — pad length, origin at the cutter pivot. NOT a fixed envelope: the
        contributed templates run 74-105 mm and are not all symmetric
        about the pivot. Read the real extent with master_metrics().
    Y — pad width,  origin at center  (-28 to +28 mm)
    Z — height, bottom at Z=0, top at Z=master_height

Cutting plane:
    Defined by (plane_point, plane_normal). For a flat cut, plane_point =
    (0, 0, center_height) and plane_normal = (0, 0, 1). For a wedge, the plane
    is rotated around the Y axis through plane_point by `angle_deg`. After
    rotation, plane_normal = (sin α, 0, cos α). At α > 0 the +X end of the
    pad gets cut more aggressively (becomes thinner). Masters are expected to be
    drawn to match this, not the other way round.

Public surface:
    read_stl(path)                          → list of (v0, v1, v2) tuples
    master_metrics(path)                    → {'height', 'x_min', 'x_max'}
    validate(center_h, angle_deg, metrics)  → raises ValueError on failure
    slice_master(path, center_h, angle_deg) → manifold3d.Manifold (watertight)
    to_stl_bytes(manifold)                  → bytes (binary STL)
    min_center_height(angle_deg, metrics)   → minimum valid center height
    thin_end_height(center_h, ang, metrics) → height at the thin end
    thick_end_height(center_h, ang, metrics)→ height at the thick end
    filename_for(style, center_h, angle)    → standard download filename
"""

import math
import struct
import numpy as np
import manifold3d as m3d


# ── Constants ─────────────────────────────────────────────────────────────────
MIN_WALL_MM   = 0.5     # minimum thickness at the thin end of a wedge
MAX_ANGLE_DEG = 20.0

# Cutter sizing — must extend well past the master in X/Y so a wedge cut
# doesn't leave a fringe on the perimeter.
CUTTER_PAD    = 50.0    # mm of buffer past the master bbox
CUTTER_HEIGHT = 100.0   # mm of cutter height above the cut plane

# STL vertex deduplication tolerance when ingesting a master STL.
SNAP = 1e-4


# ── STL I/O ───────────────────────────────────────────────────────────────────

def read_stl(path):
    """Read a binary STL → list of (v0, v1, v2) triangle tuples."""
    tris = []
    with open(path, 'rb') as f:
        f.read(80)
        n = struct.unpack('<I', f.read(4))[0]
        for _ in range(n):
            f.read(12)
            v0 = struct.unpack('<fff', f.read(12))
            v1 = struct.unpack('<fff', f.read(12))
            v2 = struct.unpack('<fff', f.read(12))
            f.read(2)
            tris.append((v0, v1, v2))
    return tris


def master_metrics(path):
    """Everything validation needs to know about a master's geometry.

    Returns {'height', 'x_min', 'x_max'}. The X extent replaced a hard-coded
    PAD_HALF_LEN = 39.0: contributed templates run 74-105 mm long, so a fixed
    half-length under-estimated the thin end by up to 4.9 mm at 20 degrees and
    let cuts that breach MIN_WALL_MM pass validation.

    x_min and x_max are kept SEPARATELY rather than collapsed to a half-length,
    because a master is not necessarily symmetric about the cutter's pivot: 15
    of the current templates reach materially further one way than the other
    (Valkyrie Mk2-Mk3.5 adjustable is 65.3 mm one side, 39.7 the other). Which
    end goes thin therefore depends on the SIGN of the angle, and the legal
    range is direction-dependent.

    Measured in the master's own coordinates, so this is correct whatever frame
    the file is in — the cutter pivots at x = 0 of that same frame.
    """
    tris = read_stl(path)
    xs = [v[0] for t in tris for v in t]
    zs = [v[2] for t in tris for v in t]
    return {'height': max(zs), 'x_min': min(xs), 'x_max': max(xs)}


# ── Manifold construction ────────────────────────────────────────────────────

def build_manifold(tris):
    """
    Convert a list of (v0, v1, v2) triangles into a manifold3d.Manifold.
    Deduplicates vertices using SNAP tolerance. Raises ValueError if the
    resulting mesh is not manifold.
    """
    vmap = {}
    verts = []
    indices = []
    for tri in tris:
        for v in tri:
            key = (round(v[0] / SNAP), round(v[1] / SNAP), round(v[2] / SNAP))
            if key not in vmap:
                vmap[key] = len(verts)
                verts.append(v)
            indices.append(vmap[key])

    vert_arr = np.array(verts,   dtype=np.float32)
    tri_arr  = np.array(indices, dtype=np.uint32).reshape(-1, 3)

    mesh     = m3d.Mesh(vert_properties=vert_arr, tri_verts=tri_arr)
    manifold = m3d.Manifold(mesh)
    if manifold.status() != m3d.Error.NoError:
        raise ValueError(
            f"Master STL is not manifold (status: {manifold.status()}). "
            "The boolean cut requires a watertight master body."
        )
    return manifold


def build_cutter(center_height, angle_deg, master_bbox):
    """
    Build a half-space cutter that occupies the region above the cutting plane.

    Constructed as a large box whose bottom face passes through (0, 0, center_height)
    and is rotated around the Y axis by angle_deg.

    Order: cube(center) → translate up by H/2 (bottom face at z=0)
         → rotate around Y (rotation pivots about the bottom-center, at the origin)
         → translate up by center_height (rotation pivot becomes the cut reference).
    """
    xmin, ymin, _, xmax, ymax, _ = master_bbox
    xspan = (xmax - xmin) + 2 * CUTTER_PAD
    yspan = (ymax - ymin) + 2 * CUTTER_PAD

    box = m3d.Manifold.cube([xspan, yspan, CUTTER_HEIGHT], center=True)
    box = box.translate([0, 0, CUTTER_HEIGHT / 2])    # bottom face at z=0
    if angle_deg != 0:
        # This is the ONLY place the wedge sign is applied server-side; the
        # client's single choke point is signedAngle(). Keep the module
        # docstring's stated convention in step with it. (Briefly negated in
        # session 42 to compensate for contributed masters drawn the other way
        # round; reverted once the operator chose to fix orientation at export
        # instead, so this file stays the reference the masters are cut to.)
        box = box.rotate([0, angle_deg, 0])           # tilt around Y through origin
    box = box.translate([0, 0, center_height])        # lift to cut height
    return box


# ── Slicing ──────────────────────────────────────────────────────────────────

def slice_master(input_path, center_height, angle_deg):
    """
    Read the master STL, clip at the cutting plane, return a manifold3d.Manifold.
    Caller is responsible for converting to STL bytes via to_stl_bytes().
    """
    tris   = read_stl(input_path)
    body   = build_manifold(tris)
    cutter = build_cutter(center_height, angle_deg, body.bounding_box())
    result = body - cutter
    if result.status() != m3d.Error.NoError:
        raise RuntimeError(
            f"Boolean subtract failed (status: {result.status()})."
        )
    return result


def to_stl_bytes(manifold, header_text=b"Riser Pad - Longboard Technology"):
    """Serialize a manifold3d.Manifold to binary STL bytes."""
    mesh  = manifold.to_mesh()
    verts = mesh.vert_properties
    tris  = mesh.tri_verts

    header = header_text + b" " * (80 - len(header_text))
    buf = bytearray(header)
    buf += struct.pack('<I', len(tris))

    for tri in tris:
        v0, v1, v2 = verts[tri[0]], verts[tri[1]], verts[tri[2]]
        ax, ay, az = float(v1[0]-v0[0]), float(v1[1]-v0[1]), float(v1[2]-v0[2])
        bx, by, bz = float(v2[0]-v0[0]), float(v2[1]-v0[1]), float(v2[2]-v0[2])
        nx = ay*bz - az*by
        ny = az*bx - ax*bz
        nz = ax*by - ay*bx
        mag = math.sqrt(nx*nx + ny*ny + nz*nz)
        if mag > 1e-12:
            nx, ny, nz = nx/mag, ny/mag, nz/mag
        else:
            nx, ny, nz = 0.0, 0.0, 1.0
        buf += struct.pack('<fff', nx, ny, nz)
        for v in (v0, v1, v2):
            buf += struct.pack('<fff', float(v[0]), float(v[1]), float(v[2]))
        buf += struct.pack('<H', 0)

    return bytes(buf)


# ── Validation ───────────────────────────────────────────────────────────────

def _end_offsets(angle_deg, metrics):
    """(thin, thick) height offsets from the centre height, in mm.

    The cut plane is z = center_h + x*tan(a) (see the module header). Evaluating
    it at the master's two X extremes gives both ends directly, so no abs() or
    sign convention is needed here — whichever end comes out lower IS the thin
    one. This also stays correct for a master that lies entirely to one side of
    the pivot, where both ends are on the same side of the centre height.
    """
    t  = math.tan(math.radians(angle_deg))
    lo = metrics['x_min'] * t
    hi = metrics['x_max'] * t
    return (min(lo, hi), max(lo, hi))


def min_center_height(angle_deg, metrics):
    """Minimum legal center height for this angle on this master."""
    return MIN_WALL_MM - _end_offsets(angle_deg, metrics)[0]


def thin_end_height(center_h, angle_deg, metrics):
    """Height of the thinner end of the pad."""
    return center_h + _end_offsets(angle_deg, metrics)[0]


def thick_end_height(center_h, angle_deg, metrics):
    """Height of the thicker end of the pad."""
    return center_h + _end_offsets(angle_deg, metrics)[1]


def validate(center_h, angle_deg, metrics):
    """Raises ValueError on first failing constraint.

    angle_deg may be negative (flip direction). Constraints are NOT symmetric in
    the sign any more: on an asymmetric master the legal range differs between
    the two directions, because a different end goes thin.
    """
    if center_h <= 0:
        raise ValueError("Center height must be greater than zero.")
    abs_angle = abs(angle_deg)
    if abs_angle > MAX_ANGLE_DEG:
        raise ValueError(f"Wedge angle must be between -{MAX_ANGLE_DEG}° and {MAX_ANGLE_DEG}°.")
    master_height = metrics['height']
    thin = thin_end_height(center_h, angle_deg, metrics)
    # 1e-3 mm (one micron) slack absorbs FP noise from the JS round-trip
    # (.toFixed(3)) at exact constraint boundaries — the UI can present a value
    # as "right at the limit" while the literal float lands ~1e-15 below.
    if thin < MIN_WALL_MM - 1e-3:
        raise ValueError(
            f"Thin end would be {thin:.2f} mm — below {MIN_WALL_MM} mm minimum. "
            f"Minimum center height for {angle_deg:.1f}° is "
            f"{min_center_height(angle_deg, metrics):.2f} mm."
        )
    thick = thick_end_height(center_h, angle_deg, metrics)
    if thick > master_height:
        raise ValueError(
            f"Thick end ({thick:.2f} mm) exceeds master STL height "
            f"({master_height:.2f} mm). Use a taller master body or reduce height/angle."
        )


# ── Filename helper ───────────────────────────────────────────────────────────

def filename_for(style, center_h, angle_deg):
    """Standard STL filename for a generated riser pad."""
    slug       = style.lower().replace(' ', '_')
    angle_str  = f'{angle_deg:.1f}deg'.replace('.', 'p')
    height_str = f'{center_h:.1f}mm'.replace('.', 'p')
    return f'riser_{slug}_{angle_str}_{height_str}.stl'
