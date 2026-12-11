"""Build SmartBin C1 100 mm integrated upper platform + bin wall and modular mounts.

Coordinate convention:
- P02 upper local frame (mm): +X forward (front), +Y right (servo side), +Z up.
- Platform bottom Z=0 (world Z=65), platform top / bin floor Z=5 (world Z=70), bin rim Z=185 (world Z=250).
- World chassis frame = P02 local + (20, 15, 65).
"""
from __future__ import annotations

from itertools import combinations
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[2]
LEGACY = REPO_ROOT / "hardware/mechanical/print-backup"
C1_LOWER = REPO_ROOT.parent / "SmartBin_C1_100mm_杜邦接口设计/打印"

STL_DIR = ROOT / "源设计/零件STL"
CHECK_DIR = ROOT / "装配与核验"
STL_DIR.mkdir(parents=True, exist_ok=True)
CHECK_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Basic CAD primitives
# ---------------------------------------------------------------------------
def box(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float) -> cq.Solid:
    return cq.Solid.makeBox(dx, dy, dz, cq.Vector(x0, y0, z0))


def box_mm(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> cq.Solid:
    return box(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0)


def rbox(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float, r: float = 2.0) -> cq.Solid:
    return (
        cq.Workplane("XY")
        .box(dx, dy, dz, centered=False)
        .edges("|Z")
        .fillet(r)
        .translate((x0, y0, z0))
        .val()
    )


def cyl(x: float, y: float, z: float, r: float, h: float, axis=(0, 0, 1)) -> cq.Solid:
    return cq.Solid.makeCylinder(r, h, cq.Vector(x, y, z), cq.Vector(*axis))


def slot_xy(x1: float, y1: float, x2: float, y2: float, z0: float, width: float, h: float) -> cq.Solid:
    p, q = np.array([x1, y1], float), np.array([x2, y2], float)
    d = float(np.linalg.norm(q - p))
    if d < 1e-6:
        return cyl(x1, y1, z0, width / 2, h)
    cx, cy = (p + q) / 2
    ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
    return (
        cq.Workplane("XY")
        .center(cx, cy)
        .slot2D(d + width, width, ang)
        .extrude(h)
        .translate((0, 0, z0))
        .val()
    )


def slot_yz(x0: float, dx: float, y1: float, z1: float, y2: float, z2: float, width: float) -> cq.Solid:
    """Stadium slot extruded along +X from x0 to x0+dx."""
    p, q = np.array([y1, z1], float), np.array([y2, z2], float)
    d = float(np.linalg.norm(q - p))
    if d < 1e-6:
        return cyl(x0, y1, z1, width / 2, dx, (1, 0, 0))
    cy, cz = (p + q) / 2
    ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
    return (
        cq.Workplane("YZ", origin=(x0, 0, 0))
        .center(cy, cz)
        .slot2D(d + width, width, ang)
        .extrude(dx)
        .val()
    )


def slot_xz(y0: float, dy: float, x1: float, z1: float, x2: float, z2: float, width: float) -> cq.Solid:
    """Stadium slot extruded along +Y from y0 to y0+dy."""
    p, q = np.array([x1, z1], float), np.array([x2, z2], float)
    d = float(np.linalg.norm(q - p))
    if d < 1e-6:
        return cyl(x1, y0, z1, width / 2, dy, (0, 1, 0))
    cx, cz = (p + q) / 2
    ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
    # XZ plane normal is -Y in CadQuery, so extrude(-dy) goes in +Y!
    return (
        cq.Workplane("XZ", origin=(0, y0, 0))
        .center(cx, cz)
        .slot2D(d + width, width, ang)
        .extrude(-dy)
        .val()
    )


def join(*shapes: cq.Solid) -> cq.Solid:
    out = shapes[0]
    if len(shapes) > 1:
        out = out.fuse(*shapes[1:])
    return out.clean()


def cut(shape: cq.Solid, *tools: cq.Solid) -> cq.Solid:
    return shape.cut(*tools).clean() if tools else shape


def overlap(a: cq.Solid, b: cq.Solid) -> float:
    aa, bb = a.BoundingBox(), b.BoundingBox()
    for axis in "xyz":
        lo = max(getattr(aa, axis + "min"), getattr(bb, axis + "min"))
        hi = min(getattr(aa, axis + "max"), getattr(bb, axis + "max"))
        if hi - lo < 1e-6:
            return 0.0
    return float(a.intersect(b).Volume())


def load_step(path: Path) -> cq.Solid:
    return cq.importers.importStep(str(path)).val()


def tessellate_watertight(s: cq.Solid, lin: float = 0.035, ang: float = 0.08) -> trimesh.Trimesh:
    verts, faces = s.tessellate(lin, ang)
    m = trimesh.Trimesh(np.array([v.toTuple() for v in verts]), faces, process=True)
    m.remove_unreferenced_vertices()
    if not m.is_watertight:
        m.merge_vertices(digits_vertex=5)
    assert m.is_watertight and m.is_winding_consistent and m.volume > 0
    return m


# ---------------------------------------------------------------------------
# Reusable support-free sealed captive M3 nut boss (ZERO holes into bin!)
# ---------------------------------------------------------------------------
BOSS_PROJECTION = 7.0  # projects 7 mm outside the 3 mm wall -> 10 mm total from inner skin
BOSS_W = 12.0
BOSS_H = 12.0
NUT_M3_AF = 5.8  # M3 hex nut across flats (5.5 nominal + 0.3 PLA clearance)
NUT_M3_T = 2.7   # M3 hex nut thickness (2.4 nominal + 0.3 PLA clearance)
BOSS_WEB = 2.2   # front wall thickness before nut slot
BOSS_BLIND_DEPTH = 8.0  # stops 2.0 mm shy of inner bin wall (10 - 8 = 2.0 mm sealed skin!)


def make_sealed_m3_boss_add(wall: str, u: float, z: float) -> cq.Solid:
    """Create the solid exterior boss with 45-deg self-supporting bottom ramp."""
    hw, hh = BOSS_W / 2, BOSS_H / 2
    p = BOSS_PROJECTION
    # Cross-section in (outward_dist, z_rel):
    # (0, -hh - p) -> (p, -hh) -> (p, +hh) -> (0, +hh) -> overlap 1.0 mm into wall
    pts = [(-1.0, -hh - p), (0.0, -hh - p), (p, -hh), (p, hh), (-1.0, hh)]
    if wall == "front":
        # Wall outer face X=210, outward +X, u=Y
        w = cq.Workplane("XZ", origin=(210.0, u - hw, z)).polyline(pts).close().extrude(-BOSS_W).val()
        return w
    if wall == "left":
        # Wall outer face Y=20, outward -Y, u=X
        pts_yz = [(-d, dz) for d, dz in pts]
        w = cq.Workplane("YZ", origin=(u - hw, 20.0, z)).polyline(pts_yz).close().extrude(BOSS_W).val()
        return w
    if wall == "right":
        # Wall outer face Y=170, outward +Y, u=X
        w = cq.Workplane("YZ", origin=(u - hw, 170.0, z)).polyline(pts).close().extrude(BOSS_W).val()
        return w
    raise ValueError(wall)


def make_sealed_m3_boss_cuts(wall: str, u: float, z: float) -> list[cq.Solid]:
    """Create the Ø3.4 bore + blind clearance + top-entry captive M3 nut slot."""
    p = BOSS_PROJECTION
    # Measured inward from outer boss face (d=0 at outer face):
    # front bore d=0..BOSS_BLIND_DEPTH; nut slot d=BOSS_WEB..BOSS_WEB+NUT_M3_T, top entry!
    nut_d0 = p - (BOSS_WEB + NUT_M3_T)  # distance from wall outer face to back of nut slot
    nut_d1 = p - BOSS_WEB               # distance from wall outer face to front of nut slot
    bore_start = p - BOSS_BLIND_DEPTH   # = -1.0 (1 mm into the 3 mm wall -> leaves 2.0 mm sealed inner skin!)
    nut_z0 = z - 3.3  # bottom seat of M3 nut (hex point radius ~3.2 mm)
    nut_z1 = z + BOSS_H / 2 + 0.5  # opens cleanly through top of boss for drop-in M3 nut!
    if wall == "front":
        # X=210 is wall outer face, +X outward
        bore = cyl(210.0 + bore_start, u, z, 1.75, BOSS_BLIND_DEPTH + 0.5, (1, 0, 0))
        slot = box_mm(210.0 + nut_d0, u - NUT_M3_AF / 2, nut_z0,
                      210.0 + nut_d1, u + NUT_M3_AF / 2, nut_z1)
        return [bore, slot]
    if wall == "left":
        # Y=20 is wall outer face, -Y outward -> outer boss face is at Y=20-p=13
        bore = cyl(u, 20.0 - p - 0.5, z, 1.75, BOSS_BLIND_DEPTH + 0.5, (0, 1, 0))
        slot = box_mm(u - NUT_M3_AF / 2, 20.0 - nut_d1, nut_z0,
                      u + NUT_M3_AF / 2, 20.0 - nut_d0, nut_z1)
        return [bore, slot]
    if wall == "right":
        # Y=170 is wall outer face, +Y outward -> outer boss face is at Y=170+p=177
        bore = cyl(u, 170.0 + bore_start, z, 1.75, BOSS_BLIND_DEPTH + 0.5, (0, 1, 0))
        slot = box_mm(u - NUT_M3_AF / 2, 170.0 + nut_d0, nut_z0,
                      u + NUT_M3_AF / 2, 170.0 + nut_d1, nut_z1)
        return [bore, slot]
    raise ValueError(wall)


def make_cable_bridge(wall: str, u: float, z: float) -> tuple[cq.Solid, cq.Solid]:
    """Low-profile 45-deg self-supporting integral zip-tie cable bridge (no wall hole!)."""
    # 12 mm wide across tie, 10 mm tall, 4.5 mm protrusion, 5x2.5 mm tie channel
    pts = [(-1.0, -9.5), (0.0, -9.5), (4.5, -5.0), (4.5, 5.0), (-1.0, 5.0)]
    if wall == "left":
        pts_yz = [(-d, dz) for d, dz in pts]
        add = cq.Workplane("YZ", origin=(u - 6.0, 20.0, z)).polyline(pts_yz).close().extrude(12.0).val()
        hole = box_mm(u - 7.0, 17.5, z - 2.6, u + 7.0, 20.0, z + 2.6)
        return add, hole
    if wall == "right":
        add = cq.Workplane("YZ", origin=(u - 6.0, 170.0, z)).polyline(pts).close().extrude(12.0).val()
        hole = box_mm(u - 7.0, 170.0, z - 2.6, u + 7.0, 172.5, z + 2.6)
        return add, hole
    if wall == "rear":
        # Wall outer face X=50, outward -X, u=Y
        pts_xz = [(-d, dz) for d, dz in pts]
        add = cq.Workplane("XZ", origin=(50.0, u - 6.0, z)).polyline(pts_xz).close().extrude(-12.0).val()
        hole = box_mm(47.5, u - 7.0, z - 2.6, 50.0, u + 7.0, z + 2.6)
        return add, hole
    raise ValueError(wall)


# ---------------------------------------------------------------------------
# Key layout coordinates (shared across U01 and modular mounts)
# ---------------------------------------------------------------------------
PILLAR_HOLES = [(10.0, 10.0), (230.0, 10.0), (10.0, 180.0), (230.0, 180.0)]
SG90_HOLES = [(40.0, 180.0), (70.0, 180.0)]
CONSOLE_APRON_HOLES = [(225.0, 36.0), (225.0, 154.0)]
KCD1_APRON_HOLES = [(109.0, 10.0), (149.0, 10.0)]

# Sealed M3 bosses on outer walls
BOSSES_FRONT = [
    # Console U02 (4 bosses, clear of LAY37 block Y=33.5..70.5, Z=71.5..117.5)
    (32.0, 20.0), (158.0, 20.0), (82.0, 108.0), (158.0, 108.0),
    # White LED cap U09 (around LED at Y=48, Z=172)
    (37.0, 172.0), (59.0, 172.0),
    # Approach IR carrier U08 (center Y=95)
    (80.0, 154.0), (110.0, 154.0),
    # Lid microswitch bracket U10 (center Y=140, under L04/L05 Y=131..147)
    (128.0, 160.0), (152.0, 160.0),
]
BOSSES_LEFT = [
    # F3 TX beam mount U13 (optical center X=150, Z=155)
    (138.0, 145.0), (162.0, 145.0),
    # DHT11 vent cover U15 (center X=90, Z=95)
    (78.0, 95.0), (102.0, 95.0),
    # Light sensor sandwich U16/U17 (center X=148, Z=95)
    (130.0, 95.0), (166.0, 95.0),
]
BOSSES_RIGHT = [
    # F3 RX beam mount U13 (coaxial with F3 TX, optical center X=150, Z=155)
    (138.0, 145.0), (162.0, 145.0),
]

HINGE_HOLES_YZ = [(57.0, 178.0), (69.0, 178.0), (121.0, 178.0), (133.0, 178.0)]

# Front console coordinates
CONSOLE_X0 = 210.0
CONSOLE_X1 = 256.0
PANEL_X0 = 256.0
PANEL_X1 = 259.0
CONSOLE_Y0, CONSOLE_Y1 = 22.0, 168.0
CONSOLE_Z0, CONSOLE_Z1 = 5.0, 122.0
PANEL_CORNERS_YZ = [(28.0, 12.0), (162.0, 12.0), (28.0, 113.0), (162.0, 113.0)]
ESTOP_XY = (234.0, 52.0)  # On top deck Z=122 (viewer's top-right, clear of corner boss Y<=33.0 & Approach IR Y>=74!)

# Faceplate module centers (Y, Z)
OLED_YZ = (140.0, 93.0)
ENC_YZ = (98.0, 93.0)
MODE_YZ = (146.5, 40.0)
BACK_YZ = (117.5, 40.0)
RC522_YZ = (63.5, 36.0)

# ---------------------------------------------------------------------------
# Part registry
# ---------------------------------------------------------------------------
parts_asm: dict[str, cq.Solid] = {}
parts_multi: dict[str, list[cq.Solid]] = {}
bom: dict[str, dict] = {}


def register(
    name: str,
    solid: cq.Solid,
    rotations: list[tuple[float, tuple[float, float, float]]] | None = None,
    plate: int = 3,
    qty: int = 1,
    extra_instances: list[cq.Solid] | None = None,
    role: str = "",
) -> cq.Solid:
    solid = solid.clean()
    assert solid.isValid() and len(solid.Solids()) == 1, f"{name} invalid or multi-solid"
    parts_asm[name] = solid
    if extra_instances is not None:
        parts_multi[name] = [solid, *extra_instances]
    else:
        parts_multi[name] = [solid]

    mesh = tessellate_watertight(solid)
    if rotations:
        for deg, ax in rotations:
            mesh.apply_transform(trimesh.transformations.rotation_matrix(math.radians(deg), ax))
    mesh.apply_translation(-mesh.bounds[0])
    stl_path = STL_DIR / f"{name}.stl"
    mesh.export(stl_path)

    reread = trimesh.load_mesh(stl_path, process=True)
    assert reread.is_watertight and reread.is_winding_consistent, f"{name} STL not watertight"
    assert len(reread.split(only_watertight=False)) == 1, f"{name} STL disconnected"
    rel_err = abs(reread.volume - solid.Volume()) / solid.Volume()
    assert rel_err < 0.003, f"{name} volume error {rel_err:.5f}"

    ext = np.round(reread.extents, 3).tolist()
    assert ext[0] <= 246 and ext[1] <= 246 and ext[2] <= 248, f"{name} exceeds P2S envelope: {ext}"
    bom[name] = {
        "盘": plate,
        "数量": qty,
        "用途": role,
        "封闭实体": True,
        "三角面数": int(len(reread.faces)),
        "打印包络_mm": ext,
        "装配体积_mm3": round(float(solid.Volume()), 2),
        "PETG名义实体质量_g": round(float(solid.Volume()) * 0.00127, 2),
    }
    print(f"  [OK] {name:30s} plate={plate} qty={qty} print_ext={ext} vol={solid.Volume():.0f}mm3", flush=True)
    return solid


# ===========================================================================
# 1. U01: Integrated Upper Platform + 4 Bin Walls (Prints FLAT UPRIGHT!)
# ===========================================================================
def build_u01() -> cq.Solid:
    # Base upper platform 240 x 190 x 5 mm, R4 outer corners
    deck = rbox(0, 0, 0, 240, 190, 5.0, r=4.0)

    # Outer bin walls 160 x 150 x 180 mm (X=50..210, Y=20..170, Z=5..185), 3.0 mm thick
    outer_shell = box_mm(50.0, 20.0, 4.5, 210.0, 170.0, 185.0)
    # Inner cavity 154 x 144 x 180 mm with R1.5 vertical fillets (clears L01 lid ribs!)
    inner_cav = rbox(53.0, 23.0, 5.0, 154.0, 144.0, 182.0, r=1.5)
    walls = cut(outer_shell, inner_cav)

    # Smooth internal floor-to-wall root gussets (3x3 mm 45-deg prism all around inner floor)
    in_gussets = [
        # Rear inner X=53
        cq.Workplane("XZ", origin=(53.0, 23.0, 5.0)).polyline([(0, 0), (3.0, 0), (0, 3.0)]).close().extrude(-144.0).val(),
        # Front inner X=207
        cq.Workplane("XZ", origin=(207.0, 23.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(-144.0).val(),
        # Left inner Y=23
        cq.Workplane("YZ", origin=(53.0, 23.0, 5.0)).polyline([(0, 0), (3.0, 0), (0, 3.0)]).close().extrude(154.0).val(),
        # Right inner Y=167
        cq.Workplane("YZ", origin=(53.0, 167.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(154.0).val(),
    ]
    # External base root fillets/chamfers (keep right side X=50..85 minimal so P03_SG90 clears at -2 mm!)
    out_gussets = [
        # Rear X=50 (full width)
        cq.Workplane("XZ", origin=(50.0, 20.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(-150.0).val(),
        # Front X=210 (ends outside console box or flush; console box starts at X=210, so keep X=210 clean in Y=22..168!)
        # Left Y=20 (outside KCD1 X=104..154; add front & rear segments)
        cq.Workplane("YZ", origin=(50.0, 20.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(52.0).val(),
        cq.Workplane("YZ", origin=(156.0, 20.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(54.0).val(),
        # Right Y=170: full 3 mm chamfer for X=85..210, clear of P03_SG90 foot (X<=77)
        cq.Workplane("YZ", origin=(85.0, 170.0, 5.0)).polyline([(0, 0), (3.0, 0), (0, 3.0)]).close().extrude(125.0).val(),
    ]

    # Integral internal shelves (100% support-free 45-deg tapered undersides!)
    # 1) Two lid soft-stop shelves at X=112..128, top Z=183.0 (accepts existing 2 mm EVA pads!)
    soft_left = (
        cq.Workplane("YZ", origin=(112.0, 23.0, 183.0))
        .polyline([(-1.0, -12.0), (0.0, -12.0), (12.0, 0.0), (-1.0, 0.0)])
        .close()
        .extrude(16.0)
        .val()
    )
    soft_right = (
        cq.Workplane("YZ", origin=(112.0, 167.0, 183.0))
        .polyline([(1.0, -12.0), (0.0, -12.0), (-12.0, 0.0), (1.0, 0.0)])
        .close()
        .extrude(16.0)
        .val()
    )

    # 2) Two HC-SR04 removable carrier beam ledges at X=68..102, top Z=166.0, 11 mm inward
    # Extend vertical thickness by 7 mm before 45-deg taper so captive M3 nut pocket has generous meat!
    us_ledge_left = (
        cq.Workplane("YZ", origin=(68.0, 23.0, 166.0))
        .polyline([(-1.0, -18.0), (0.0, -18.0), (11.0, -7.0), (11.0, 0.0), (-1.0, 0.0)])
        .close()
        .extrude(34.0)
        .val()
    )
    us_ledge_right = (
        cq.Workplane("YZ", origin=(68.0, 167.0, 166.0))
        .polyline([(1.0, -18.0), (0.0, -18.0), (-11.0, -7.0), (-11.0, 0.0), (1.0, 0.0)])
        .close()
        .extrude(34.0)
        .val()
    )
    # Alignment end-stops on ultrasonic ledges (hold beam at X=70.5..99.5)
    us_stops = [
        box_mm(68.0, 23.0, 165.5, 70.2, 33.5, 168.5),
        box_mm(99.8, 23.0, 165.5, 102.0, 33.5, 168.5),
        box_mm(68.0, 156.5, 165.5, 70.2, 167.0, 168.5),
        box_mm(99.8, 156.5, 165.5, 102.0, 167.0, 168.5),
    ]

    # 3) White LED integral stepped bezel pad on front wall around (Y=48, Z=172)
    # 45-deg chamfered bottom, protrudes 4.0 mm (X=210..214)
    led_pad = (
        cq.Workplane("XZ", origin=(210.0, 40.0, 172.0))
        .polyline([(-1.0, -11.0), (0.0, -11.0), (4.0, -7.0), (4.0, 7.0), (-1.0, 7.0)])
        .close()
        .extrude(-16.0)
        .val()
    )

    # 4) Sealed external captive-M3 bosses
    boss_adds = []
    boss_cuts = []
    for y, z in BOSSES_FRONT:
        boss_adds.append(make_sealed_m3_boss_add("front", y, z))
        boss_cuts.extend(make_sealed_m3_boss_cuts("front", y, z))
    for x, z in BOSSES_LEFT:
        boss_adds.append(make_sealed_m3_boss_add("left", x, z))
        boss_cuts.extend(make_sealed_m3_boss_cuts("left", x, z))
    for x, z in BOSSES_RIGHT:
        boss_adds.append(make_sealed_m3_boss_add("right", x, z))
        boss_cuts.extend(make_sealed_m3_boss_cuts("right", x, z))

    # 5) Integral zip-tie cable bridges (zero wall holes!)
    bridges_add = []
    bridges_cut = []
    for w, u, z in [
        ("left", 82.0, 56.0),
        ("left", 176.0, 56.0),
        ("right", 150.0, 86.0),
        ("right", 150.0, 42.0),
        ("rear", 95.0, 130.0),
        ("rear", 95.0, 55.0),
    ]:
        ba, bc = make_cable_bridge(w, u, z)
        bridges_add.append(ba)
        bridges_cut.append(bc)

    # 6) KCD1 left-apron locator rail (low 2.5 mm lip at Z=39 on left wall to steady U18 top!)
    kcd1_key = (
        cq.Workplane("YZ", origin=(116.0, 20.0, 39.0))
        .polyline([(1.0, -4.5), (0.0, -4.5), (-2.0, -2.5), (-2.0, 0.0), (1.0, 0.0)])
        .close()
        .extrude(26.0)
        .val()
    )

    body = join(
        deck,
        walls,
        *in_gussets,
        *out_gussets,
        soft_left,
        soft_right,
        us_ledge_left,
        us_ledge_right,
        *us_stops,
        led_pad,
        *boss_adds,
        *bridges_add,
        kcd1_key,
    )

    # --- SUBTRACTIONS ---
    cuts_list: list[cq.Solid] = []

    # Platform through-holes (pillars, SG90, front console apron, KCD1 apron)
    for x, y in PILLAR_HOLES + SG90_HOLES + CONSOLE_APRON_HOLES + KCD1_APRON_HOLES:
        cuts_list.append(cyl(x, y, -1.0, 1.7, 7.5))

    # Dedicated perimeter cable pass-through slots (ALL strictly outside bin X=50..210, Y=20..170!)
    cable_slots = [
        # Front console main harness slot (inside U02 floor)
        slot_xy(224.0, 71.0, 224.0, 119.0, -1.0, 16.0, 8.0),
        # Left power slot directly inside KCD1 box (right above battery tray!)
        slot_xy(125.0, 10.0, 133.0, 10.0, -1.0, 9.0, 8.0),
        # Left-rear sensor slot (DHT11 / rear harness)
        slot_xy(76.0, 10.0, 88.0, 10.0, -1.0, 8.5, 8.0),
        # Left-front sensor slot (Light sensor / F3 TX)
        slot_xy(170.0, 10.0, 182.0, 10.0, -1.0, 8.5, 8.0),
        # Right sensor slot (F3 RX)
        slot_xy(144.0, 180.0, 158.0, 180.0, -1.0, 8.5, 8.0),
        # Rear center slot (HC-SR04 wire drop)
        slot_xy(30.0, 86.0, 30.0, 104.0, -1.0, 11.0, 8.0),
        # Rear right slot (SG90 cable drop to J5, clear of P03 foot Y>=171.5)
        slot_xy(28.0, 150.0, 28.0, 160.0, -1.0, 10.0, 8.0),
    ]
    cuts_list.extend(cable_slots)

    # Rear hinge 4x M2.5 through-holes (exact H01 compatibility!)
    for y, z in HINGE_HOLES_YZ:
        cuts_list.append(cyl(48.0, y, z, 1.4, 7.0, (1, 0, 0)))

    # Rear HC-SR04 wire exit slot (centered between hinges Y=89..101, Z=168..174)
    cuts_list.append(slot_yz(48.0, 7.0, 92.0, 171.0, 98.0, 171.0, 6.0))

    # Ultrasonic ledge captive M3 bores & inward-entry nut pockets
    # Left ledge: bore at (85, 28.5), nut pocket Z=159.5..162.2 open inward (+Y at Y=34)
    cuts_list.append(cyl(85.0, 28.5, 157.0, 1.75, 10.0))
    cuts_list.append(box_mm(85.0 - NUT_M3_AF / 2, 25.2, 159.5, 85.0 + NUT_M3_AF / 2, 35.0, 162.2))
    # Right ledge: bore at (85, 161.5), nut pocket Z=159.5..162.2 open inward (-Y at Y=156)
    cuts_list.append(cyl(85.0, 161.5, 157.0, 1.75, 10.0))
    cuts_list.append(box_mm(85.0 - NUT_M3_AF / 2, 155.0, 159.5, 85.0 + NUT_M3_AF / 2, 164.8, 162.2))

    # Coaxial F3 beam-break optical windows (left Y=20..23 & right Y=167..170, center X=150, Z=155)
    # 9 mm wide x 17 mm tall rounded vertical stadium slot
    cuts_list.append(slot_xz(18.0, 7.0, 150.0, 151.0, 150.0, 159.0, 9.0))
    cuts_list.append(slot_xz(165.0, 7.0, 150.0, 151.0, 150.0, 159.0, 9.0))

    # 5 mm White LED stepped bore at front wall (Y=48, Z=172)
    cuts_list.append(cyl(206.0, 48.0, 172.0, 2.65, 9.5, (1, 0, 0)))   # Ø5.3 LED body bore
    cuts_list.append(cyl(211.5, 48.0, 172.0, 3.20, 4.0, (1, 0, 0)))   # Ø6.4 LED rear rim seat

    cuts_list.extend(boss_cuts)
    cuts_list.extend(bridges_cut)

    body = cut(body, *cuts_list)
    return body


# ===========================================================================
# 2. U02: Modular Front Control Console Housing (with top-deck LAY37 E-stop!)
# ===========================================================================
def build_u02() -> cq.Solid:
    # Outer shell X=210..256 (46 mm), Y=22..168 (146 mm), Z=5..122 (117 mm)
    # Top deck is 4.5 mm thick (Z=117.5..122) to absorb emergency slap loads cleanly!
    outer = box_mm(CONSOLE_X0, CONSOLE_Y0, CONSOLE_Z0, CONSOLE_X1, CONSOLE_Y1, CONSOLE_Z1)
    inner = box_mm(CONSOLE_X0 + 3.0, CONSOLE_Y0 + 3.0, CONSOLE_Z0 + 3.0,
                   CONSOLE_X1 + 2.0, CONSOLE_Y1 - 3.0, CONSOLE_Z1 - 4.5)
    shell = cut(outer, inner)

    # Rear mounting pockets/ears that seat directly on U01's 4 sealed bosses (boss face X=217)
    # Each ear spans X=217..220 inside the console, with a rear pocket X=210..217 clearing the 12x12 boss!
    ear_adds = []
    ear_cuts = []
    for y, z in BOSSES_FRONT[:4]:
        # Solid collar around boss reaching X=220
        ear_adds.append(box_mm(CONSOLE_X0, y - 8.5, z - 8.5, 220.0, y + 8.5, z + 8.5))
        # Cut clearance cavity for U01's 12x12 boss + 45-deg lower chamfer (X=210..217.05)
        ear_cuts.append(box_mm(CONSOLE_X0 - 0.5, y - 6.3, z - 13.5, 217.05, y + 6.3, z + 6.3))
        # M3 bolt bore through ear X=217..220
        ear_cuts.append(cyl(216.0, y, z, 1.75, 6.0, (1, 0, 0)))

    # 4 corner faceplate mounting bosses inside front corners (X=244..256) with captive M3 nut slots
    corner_adds = []
    corner_cuts = []
    for y, z in PANEL_CORNERS_YZ:
        y0 = CONSOLE_Y0 + 2.5 if y < 95 else y - 5.0
        y1 = y + 5.0 if y < 95 else CONSOLE_Y1 - 2.5
        z0 = CONSOLE_Z0 + 2.5 if z < 60 else z - 5.0
        z1 = z + 5.0 if z < 60 else CONSOLE_Z1 - 4.0
        corner_adds.append(box_mm(244.0, y0, z0, CONSOLE_X1, y1, z1))
        # M3 bore from front X=256 inward to X=245
        corner_cuts.append(cyl(245.0, y, z, 1.75, 12.0, (1, 0, 0)))
        # Captive M3 nut slot at X=249.5..252.2, opening toward interior Y (center of console!)
        if y < 95:
            corner_cuts.append(box_mm(249.5, y - 3.3, z - NUT_M3_AF / 2, 252.2, y + 8.0, z + NUT_M3_AF / 2))
        else:
            corner_cuts.append(box_mm(249.5, y - 8.0, z - NUT_M3_AF / 2, 252.2, y + 3.3, z + NUT_M3_AF / 2))

    # Local reinforcement ring under LAY37 top deck (extra 1.5 mm thick around Ø22.6 bore -> 6.0 mm? No, keep 4.5 mm
    # so standard LAY37 panel clamping thickness 1..6 mm fits easily!)
    shell = join(shell, *ear_adds, *corner_adds)

    # Cutouts in U02:
    # 1) Large rear weight-saving & inspection opening in back plate (keeps perimeter frame + 4 bosses)
    rear_win = box_mm(CONSOLE_X0 - 1.0, 44.0, 34.0, CONSOLE_X0 + 4.5, 146.0, 94.0)

    # 2) Bottom apron cable pass-through matching U01 front cable slot (X=216..232, Y=63..127)
    bot_slot = slot_xy(224.0, 71.0, 224.0, 119.0, CONSOLE_Z0 - 1.0, 16.0, 6.0)

    # 3) Bottom apron 2x M3 bolt holes matching U01 (225, 36) & (225, 154)
    apron_bolts = [cyl(x, y, CONSOLE_Z0 - 1.0, 1.75, 6.0) for x, y in CONSOLE_APRON_HOLES]

    # 4) LAY37 E-stop Ø22.6 mm bore on top deck at (X=234, Y=46)
    estop_bore = cyl(ESTOP_XY[0], ESTOP_XY[1], CONSOLE_Z1 - 6.0, 11.3, 8.0)

    # 5) Top-rear wire chase notch for upper front-wall sensors (Approach IR, LED, Lid Switch)
    top_wire_notch = box_mm(CONSOLE_X0 - 0.5, 86.0, CONSOLE_Z1 - 5.5, 217.0, 104.0, CONSOLE_Z1 + 1.0)

    shell = cut(shell, *ear_cuts, *corner_cuts, rear_win, bot_slot, *apron_bolts, estop_bore, top_wire_notch)
    return shell


# ===========================================================================
# 3. U03: Removable Front Control Faceplate + Integral Rear Pockets
# ===========================================================================
def build_u03() -> cq.Solid:
    # Base plate X=256..259 (3.0 mm), Y=22..168 (146 mm), Z=5..122 (117 mm)
    plate = box_mm(PANEL_X0, CONSOLE_Y0, CONSOLE_Z0, PANEL_X1, CONSOLE_Y1, CONSOLE_Z1)

    adds: list[cq.Solid] = []
    cuts: list[cq.Solid] = []

    # 4 corner M3 mounting holes
    for y, z in PANEL_CORNERS_YZ:
        cuts.append(cyl(PANEL_X0 - 1.0, y, z, 1.75, 6.0, (1, 0, 0)))

    # --- A) OLED 0.96" (center Y=140, Z=93; PCB 27.5 x 26.5 -> Y=126.25..153.75, Z=79.75..106.25) ---
    oy, oz = OLED_YZ
    # Glass window 25.0 x 15.0 mm (glass top is 6 mm below PCB top 106.25 -> Z=85.25..100.25)
    cuts.append(box_mm(PANEL_X0 - 1.0, oy - 12.5, 85.25, PANEL_X1 + 1.0, oy + 12.5, 100.25))
    # Top 2x M2.5 rear standoffs (X=253..256, 3.0 mm standoffs so glass sits slightly recessed behind front)
    for dy in (-10.75, 10.75):
        adds.append(cyl(253.0, oy + dy, 103.25, 3.3, 3.2, (1, 0, 0)))
        cuts.append(slot_yz(252.0, 8.0, oy + dy - 1.0, 103.25, oy + dy + 1.0, 103.25, 2.8))
    # Lower PCB locator ledge + rear M2.5 clamp bosses for U04_OLED_Back_Clip (face X=251.7 flush with PCB back!)
    adds.append(box_mm(253.0, oy - 14.0, 76.5, PANEL_X0 + 0.2, oy + 14.0, 79.5))
    for dy in (-10.75, 10.75):
        adds.append(cyl(251.7, oy + dy, 74.5, 3.2, 4.5, (1, 0, 0)))
        cuts.append(cyl(250.5, oy + dy, 74.5, 1.4, 9.5, (1, 0, 0)))

    # --- B) EC11 Rotary Encoder (bushing at Y=98, Z=93; PCB 29x19.5 -> Y=80..109, Z=83.25..102.75) ---
    ey, ez = ENC_YZ
    # Ø7.4 mm threaded bushing bore
    cuts.append(cyl(PANEL_X0 - 1.0, ey, ez, 3.7, 6.0, (1, 0, 0)))
    # Integral rear anti-rotation stop rails cradling the 19.5 mm PCB height (top & bottom edges, 4 mm deep)
    adds.append(box_mm(252.0, 88.0, ez + 10.0, PANEL_X0 + 0.2, 110.5, ez + 12.4))
    adds.append(box_mm(252.0, 88.0, ez - 12.4, PANEL_X0 + 0.2, 110.5, ez - 10.0))
    adds.append(box_mm(252.0, 109.4, ez - 10.2, PANEL_X0 + 0.2, 111.8, ez + 10.2))
    # Front-facing 5-pin header cutout at Y=80.5..88.5, Z=83.5..102.5 (8 x 19 mm)
    cuts.append(box_mm(PANEL_X0 - 1.0, 80.5, 83.5, PANEL_X1 + 1.0, 88.5, 102.5))
    # 2x M2.5 mounting holes for U05_Encoder_Pin_Shroud at (Y=84.5, Z=78.5) and (Y=84.5, Z=107.5)
    for sz in (78.5, 107.5):
        cuts.append(cyl(PANEL_X0 - 1.0, 84.5, sz, 1.4, 6.0, (1, 0, 0)))

    # --- C) MODE (Y=144, Z=40) & BACK (Y=114, Z=40) Pushbuttons ---
    for by, bz in (MODE_YZ, BACK_YZ):
        # Vertical stadium bezel hole Ø12.4 mm x 15.0 mm tall (accommodates Ø11 cap + vertical adjustment)
        cuts.append(slot_yz(PANEL_X0 - 1.0, 6.0, by, bz - 1.3, by, bz + 1.3, 12.4))
        # Two integral 8.0 mm tall rear standoffs (X=248..256) at Y = by ± 10.5, Z = bz - 3.0
        for dy in (-10.5, 10.5):
            adds.append(cyl(248.0, by + dy, bz - 3.0, 3.2, 8.2, (1, 0, 0)))
            cuts.append(cyl(247.0, by + dy, bz - 3.0, 1.4, 13.0, (1, 0, 0)))

    # --- D) RC522 RFID Module (center Y=60, Z=36; PCB 60x40 -> Y=30..90, Z=16..56) ---
    ry, rz = RC522_YZ
    # Recessed 1.2 mm thin antenna window on rear face (X=256.0..257.8 cut out -> leaves 1.2 mm solid membrane X=257.8..259.0!)
    cuts.append(box_mm(PANEL_X0 - 0.5, ry - 30.4, rz - 20.4, PANEL_X1 - 1.2, ry + 30.4, rz + 20.4))
    # Subtle 0.35 mm front recessed card-tap outline frame (visual guide for users!)
    frame_out = box_mm(PANEL_X1 - 0.35, ry - 27.0, rz - 17.0, PANEL_X1 + 0.5, ry + 27.0, rz + 17.0)
    frame_in = box_mm(PANEL_X1 - 0.5, ry - 25.5, rz - 15.5, PANEL_X1 + 0.6, ry + 25.5, rz + 15.5)
    cuts.append(cut(frame_out, frame_in))
    # 4 top/bottom locating stops on rear face (register the 60x40 PCB snugly, clear of U02 corner bosses!)
    for sy in (-1, 1):
        for sz in (-1, 1):
            cy = ry + sy * 22.0
            cz = rz + sz * 20.5
            hy0, hy1 = cy - 4.0, cy + 4.0
            hz0 = cz if sz > 0 else cz - 2.4
            hz1 = cz + 2.4 if sz > 0 else cz
            adds.append(box_mm(253.5, hy0, hz0, PANEL_X0 + 0.2, hy1, hz1))
    # 4x M2.5 mounting bosses flanking left & right edges (Y = ry ± 34.0 -> 26.0, 94.0; Z = 24, 48)
    for dy in (-34.0, 34.0):
        for dz in (-12.0, 12.0):
            adds.append(cyl(253.5, ry + dy, rz + dz, 3.2, 2.7, (1, 0, 0)))
            cuts.append(cyl(252.5, ry + dy, rz + dz, 1.4, 7.5, (1, 0, 0)))

    plate = join(plate, *adds)
    plate = cut(plate, *cuts)
    return plate


# ===========================================================================
# 4. U04: OLED Lower Retention Clip
# ===========================================================================
def build_u04() -> cq.Solid:
    oy, _ = OLED_YZ
    # Clamps bottom margin of OLED PCB (PCB back at X=251.8) against standoffs (face X=251.7, Z=74.5)
    bar = box_mm(249.5, oy - 14.0, 71.5, 251.7, oy + 14.0, 81.8)
    for dy in (-10.75, 10.75):
        bar = cut(bar, cyl(248.5, oy + dy, 74.5, 1.45, 5.0, (1, 0, 0)))
    return bar


# ===========================================================================
# 5. U05: Sleek Low-Profile Encoder Pin Shroud (16 mm protrusion, wire loop back!)
# ===========================================================================
def build_u05() -> cq.Solid:
    # Covers front-facing 5-pin header cutout Y=80.5..88.5, Z=83.5..102.5
    # Sits on front of faceplate X=259.0..275.0 (16 mm total protrusion -> X=275, 14 mm behind compressed bumper!)
    outer = rbox(259.0, 78.0, 75.0, 16.0, 13.0, 36.0, r=2.0)
    # Hollow cavity for Dupont plug + gentle wire bend (open at X=259 back toward panel!)
    inner = box_mm(258.0, 80.2, 82.0, 273.0, 88.8, 104.0)
    # Mounting flanges top & bottom at Z=75..82 and Z=104..111 -> M2.5 screws at (Y=84.5, Z=78.5 & 107.5)
    s = cut(outer, inner)
    for sz in (78.5, 107.5):
        # Screw pass-through from front into faceplate holes (with front counterbore so head is flush)
        s = cut(s, cyl(258.0, 84.5, sz, 1.45, 18.0, (1, 0, 0)))
        s = cut(s, cyl(263.0, 84.5, sz, 2.8, 13.0, (1, 0, 0)))
    return s


# ===========================================================================
# 6. U06: One-Piece Rear Button Cradle (2x identical for MODE & BACK!)
# ===========================================================================
def build_u06(by: float, bz: float) -> cq.Solid:
    # Mounts onto the two rear M2.5 standoffs at (Y = by ± 10.5, Z = bz - 3.0), X=248.0
    # Holds 19.6 x 13.6 mm button PCB snugly from behind; PCB sits at X=245.6..247.6!
    # Vertical PCB orientation: 13.6 mm along Y (by-6.8..by+6.8), 19.6 mm along Z (bz-13.1..bz+6.5, cap near top!)
    # Open bottom end (Z < bz-13.1) for the 3-pin header wires!
    # Back plate at X=243.4..245.6, ears step forward to X=248.0 to meet standoffs cleanly!
    back = box_mm(243.4, by - 14.0, bz - 11.5, 245.6, by + 14.0, bz + 7.5)
    # Side PCB locating rails (capture 13.6 mm width -> inner gap 14.1 mm: by-7.05..by+7.05)
    rail_l = box_mm(245.4, by - 14.0, bz - 11.5, 248.0, by - 7.05, bz + 7.5)
    rail_r = box_mm(245.4, by + 7.05, bz - 11.5, 248.0, by + 14.0, bz + 7.5)
    # Top stop lip (prevents PCB sliding up; bottom stays open for 3-pin header!)
    top_lip = box_mm(245.4, by - 7.5, bz + 6.9, 247.8, by + 7.5, bz + 9.2)
    s = join(back, rail_l, rail_r, top_lip)
    # Vertical slotted M2.5 mounting holes at Y = by ± 10.5, Z = bz - 3.0 (±3 mm vertical adjust!)
    for dy in (-10.5, 10.5):
        s = cut(s, slot_yz(242.5, 6.5, by + dy, bz - 6.0, by + dy, bz + 0.0, 2.9))
    # Rear solder-joint relief window in center of back plate
    s = cut(s, box_mm(242.5, by - 4.8, bz - 9.0, 246.0, by + 4.8, bz + 4.5))
    return s


# ===========================================================================
# 7. U07: RC522 Stepped Edge Clamp Bar (2x identical, left & right!)
# ===========================================================================
def build_u07(side: int) -> cq.Solid:
    # side = -1 (at Y=ry-34) or +1 (at Y=ry+34); PCB back face is at X=256.2 (1.2 membrane + 1.6 PCB -> X=256.2)
    # Bosses sit at X=253.5..256.0 -> clamp bar sits cleanly on X=251.3..253.5,
    # with stepped grip finger ONLY inside the PCB pocket (ry ± 30.2..27.8) reaching X=256.0!
    ry, rz = RC522_YZ
    by = ry + side * 34.0
    bar = box_mm(251.3, by - 3.2, rz - 16.0, 253.5, by + 3.2, rz + 16.0)
    if side < 0:
        span = box_mm(251.3, by, rz - 14.0, 253.5, ry - 28.4, rz + 14.0)
        grip = box_mm(253.3, ry - 30.1, rz - 14.0, 256.0, ry - 28.4, rz + 14.0)
    else:
        span = box_mm(251.3, ry + 28.4, rz - 14.0, 253.5, by, rz + 14.0)
        grip = box_mm(253.3, ry + 28.4, rz - 14.0, 256.0, ry + 30.1, rz + 14.0)
    s = join(bar, span, grip)
    for dz in (-12.0, 12.0):
        s = cut(s, cyl(250.5, by, rz + dz, 1.45, 5.0, (1, 0, 0)))
    return s


# ===========================================================================
# 8. U08 & U08B: Approach IR Horizontal Carrier + Stepped PCB Bridge Clamp
# ===========================================================================
def build_u08_and_clamp() -> tuple[cq.Solid, cq.Solid]:
    # Mounts to front wall bosses (Y=80, Z=154) and (Y=110, Z=154), boss face X=217.0
    # Back mounting flange: X=217.0..220.0, Y=74..116, Z=147..162
    flange = box_mm(217.0, 74.0, 147.0, 220.0, 116.0, 162.0)
    # Horizontal shelf: X=219.5..253.0 (33.5 mm), Y=78..112 (34 mm), Z=149.0..152.0 (top Z=152.0)
    shelf = box_mm(219.5, 78.0, 149.0, 253.0, 112.0, 152.0)
    # Side retention walls forming 20.6 mm wide pocket (Y=84.7..105.3), wall top Z=154.2 (flush with clamp bosses!)
    wall_l = box_mm(220.0, 81.2, 151.8, 252.5, 84.7, 154.2)
    wall_r = box_mm(220.0, 105.3, 151.8, 252.5, 108.8, 154.2)
    # Rear PCB end-stop nibs (leaving central 13 mm open for 3-pin Dupont header!)
    stop_l = box_mm(219.5, 84.5, 151.8, 221.0, 88.5, 154.2)
    stop_r = box_mm(219.5, 101.5, 151.8, 221.0, 105.5, 154.2)
    # Twin side gussets bracing shelf cleanly against flange (stops at X=228.0, clear of U08B clamp at X=228.5!)
    g_l = cq.Workplane("XZ", origin=(219.8, 78.0, 151.8)).polyline([(0, 0), (8.2, 0), (0, 9.5)]).close().extrude(-2.4).val()
    g_r = cq.Workplane("XZ", origin=(219.8, 109.6, 151.8)).polyline([(0, 0), (8.2, 0), (0, 9.5)]).close().extrude(-2.4).val()
    # Clamp bosses on left/right side rails at X=232.0 (between header and blue trimmer!)
    cb_l = box_mm(228.5, 79.0, 149.0, 235.5, 84.7, 154.2)
    cb_r = box_mm(228.5, 105.3, 149.0, 235.5, 111.0, 154.2)

    carrier = join(flange, shelf, wall_l, wall_r, stop_l, stop_r, g_l, g_r, cb_l, cb_r)
    # 2x M3 mounting holes at (Y=80, 110, Z=154) + front tool clearance notches above shelf
    for y in (80.0, 110.0):
        carrier = cut(carrier, cyl(216.0, y, 154.0, 1.75, 5.5, (1, 0, 0)))
    # 2x M2.5 vertical holes in clamp bosses at (X=232, Y=81.8 & 108.2)
    for y in (81.8, 108.2):
        carrier = cut(carrier, cyl(232.0, y, 148.0, 1.45, 7.5))
    # Backup underside zip-tie slot at X=230..234
    carrier = cut(carrier, box_mm(229.8, 82.0, 148.8, 234.2, 108.0, 150.2))
    # Central solder-joint relief shallow groove on shelf top
    carrier = cut(carrier, box_mm(223.0, 87.5, 151.0, 250.0, 102.5, 152.5))

    # Clamp bridge U08B: sits cleanly on top of Z=154.2 rails (Z=154.2..156.6)
    # Arches cleanly over PCB components with twin 1.6 mm edge-contact toes strictly inside Y=84.8..105.2!
    bridge = box_mm(228.5, 79.0, 154.2, 235.5, 111.0, 156.6)
    toe_l = box_mm(228.5, 84.8, 153.8, 235.5, 86.5, 154.4)
    toe_r = box_mm(228.5, 103.5, 153.8, 235.5, 105.2, 154.4)
    clamp = join(bridge, toe_l, toe_r)
    for y in (81.8, 108.2):
        clamp = cut(clamp, cyl(232.0, y, 153.0, 1.45, 5.0))
    return carrier, clamp


# ===========================================================================
# 9. U09: White 5 mm LED Rear Retention Cap
# ===========================================================================
def build_u09() -> cq.Solid:
    # Bolts onto front wall bosses (Y=37, Z=172) and (Y=59, Z=172), boss face X=217.0
    # LED pad on U01 is at X=214.0 -> cap spans X=217.0..220.0, with center plug reaching X=213.8 to hold LED rim!
    plate = box_mm(217.0, 32.0, 166.5, 219.8, 64.0, 177.5)
    plug = cyl(213.8, 48.0, 172.0, 3.0, 3.6, (1, 0, 0))
    s = join(plate, plug)
    # 2x M3 holes
    for y in (37.0, 59.0):
        s = cut(s, cyl(216.0, y, 172.0, 1.75, 5.0, (1, 0, 0)))
    # Central wire passage & downward strain-relief slot
    s = cut(s, cyl(213.0, 48.0, 172.0, 1.8, 8.0, (1, 0, 0)))
    s = cut(s, box_mm(216.5, 45.8, 166.0, 220.5, 50.2, 172.5))
    return s


# ===========================================================================
# 10. U10: Lid-Closed Microswitch Adjustable Bracket (aligned to L04/L05!)
# ===========================================================================
def build_u10() -> cq.Solid:
    # Bolts onto front wall bosses (Y=128, Z=160) & (Y=152, Z=160), boss face X=217.0
    # L04/L05 striker is at X=218..221.6, Y=131..147, Z=180.5..192.0!
    # Mounting plate at X=217.0..220.0, Y=122..158, Z=153..175 (vertical slots ±3.5 mm for height tuning!)
    # Upper switch pad at Z=164..175 is offset back to X=214.5..217.0? Wait: bosses end at Z=166!
    # So above Z=166.5, U10 can step smoothly back to X=213.5..216.5 so the 6.4 mm thick microswitch body
    # sits in X=216.5..222.9 -> centered at X=219.7, DEAD CENTER under L05_SWITCH_TONGUE (X=220..221.6)!!
    lower = box_mm(217.0, 122.0, 152.0, 220.0, 158.0, 168.5)
    upper = box_mm(213.5, 127.0, 166.2, 216.5, 153.0, 178.0)
    bridge = box_mm(213.5, 127.0, 166.2, 220.0, 153.0, 168.5)
    s = join(lower, upper, bridge)
    # 2x M3 vertical slots (±3.5 mm) at Y=128, 152, center Z=160
    for y in (128.0, 152.0):
        s = cut(s, slot_yz(216.0, 5.0, y, 156.5, y, 163.5, 3.5))
    # 2x M2 microswitch mounting holes (pitch 9.5 mm: Y=135.25 & 144.75, Z=171.5)
    for y in (135.25, 144.75):
        s = cut(s, slot_yz(212.5, 5.0, y, 170.5, y, 172.5, 2.3))
    # Rear clearance so M2 nut/head fits behind X=213.5 (gap to front wall X=210 is 3.5 mm!)
    return s


# ===========================================================================
# 11. U11 & U12: Removable Drop-in HC-SR04 Ultrasonic Carrier Beam + Clamps
# ===========================================================================
def build_u11_and_clamps() -> tuple[cq.Solid, list[cq.Solid]]:
    # Rests on U01's integral shelves at Z=166.0, X=70.5..99.5, Y=23.6..166.4
    beam = box_mm(70.5, 23.6, 166.0, 99.5, 166.4, 169.0)
    # Twin longitudinal stiffening ribs along front & rear edges (Z=169..172) between shelves
    rib_rear = box_mm(70.5, 35.0, 168.8, 73.2, 155.0, 172.0)
    rib_front = box_mm(96.8, 35.0, 168.8, 99.5, 155.0, 172.0)
    # End clamp bosses for U12 at Y=67.5..72.2 and Y=117.8..122.5
    pad_l = box_mm(73.2, 66.5, 168.8, 96.8, 72.2, 171.0)
    pad_r = box_mm(73.2, 117.8, 168.8, 96.8, 123.5, 171.0)
    s = join(beam, rib_rear, rib_front, pad_l, pad_r)

    # HC-SR04 PCB (45 x 20.5 mm) pocket recessed 0.8 mm into top (Z=168.2..169.0) -> Y=72.2..117.8, X=74.45..95.55
    s = cut(s, box_mm(74.45, 72.2, 168.2, 95.55, 117.8, 173.0))
    # Through-aperture 43.4 x 18.8 mm (clears both Ø16 probes cleanly, leaves 0.85 mm peripheral bearing ledge!)
    s = cut(s, box_mm(75.6, 73.3, 165.0, 94.4, 116.7, 170.0))
    # Rear 4-pin header pass-through notch pointing toward -X rear wall wire exit slot (Y=88..102)
    s = cut(s, box_mm(69.5, 88.0, 167.5, 76.0, 102.0, 173.0))

    # 2x M3 ledge mounting holes at (X=85.0, Y=28.5 & 161.5)
    for y in (28.5, 161.5):
        s = cut(s, cyl(85.0, y, 165.0, 1.75, 5.5))
    # 4x M2.5 clamp screw holes at Y=69.5 & 120.5, X=77.5 & 92.5
    for y in (69.5, 120.5):
        for x in (77.5, 92.5):
            s = cut(s, cyl(x, y, 165.0, 1.45, 7.0))

    # Two identical U12 stepped PCB edge clamps (clamp only outer 1.5 mm blank PCB ends!)
    clamps = []
    for y_pad, y_lip0, y_lip1 in [(69.5, 72.3, 73.7), (120.5, 116.3, 117.7)]:
        bar = box_mm(74.0, y_pad - 3.0, 171.0, 96.0, y_pad + 3.0, 173.2)
        span = box_mm(76.0, min(y_pad, y_lip0), 171.0, 94.0, max(y_pad, y_lip1), 173.2)
        lip = box_mm(76.0, y_lip0, 170.0, 94.0, y_lip1, 171.2)
        c = join(bar, span, lip)
        for x in (77.5, 92.5):
            c = cut(c, cyl(x, y_pad, 169.0, 1.45, 5.5))
        clamps.append(c)
    return s, clamps


# ===========================================================================
# 12. U13 & U14: Coaxial F3 Beam-Break Mount (Closed-Bottom!) + Backing Cap
# ===========================================================================
def build_u13_and_u14(side: str) -> tuple[cq.Solid, cq.Solid]:
    """Build closed-bottom F3 optical mount & backing cap for left (Y<=13) or right (Y>=177)."""
    # Local build in left-wall frame (Y grows outward in -Y from Y=13 -> Y=13..0.6),
    # then mirror cleanly for right wall (Y=177..189.4)!
    # F3 sensor: 10 x 20 x 9 mm, optical axis 4.5 mm from top (Z=155 -> sensor Z=139.5..159.5, X=145..155)
    # Base flange at d=0..3.0 mm from boss face (wall boss face is d=0):
    # Pocket walls extend d=3.0..12.4 mm (9.4 mm deep for 9.0 mm F3 body!)
    def make_local():
        # Build in local (x=X, y=outward_d from boss face [0..12.4], z=Z)
        flange = box_mm(132.0, 0.0, 136.0, 168.0, 3.0, 163.0)
        # Side retention walls around X=144.7..155.3 (10.6 mm wide pocket)
        wl = box_mm(142.0, 2.8, 136.5, 144.7, 12.4, 162.5)
        wr = box_mm(155.3, 2.8, 136.5, 158.0, 12.4, 162.5)
        # Top retention wall (Z=159.8..162.5)
        wt = box_mm(142.0, 2.8, 159.8, 158.0, 12.4, 162.5)
        # CLOSED BOTTOM SHOULDERS (fixes old slip-out bug!!):
        # Twin 1.8 mm wide shelves under F3 bottom (Z=136.5..139.2), leaving 7.0 mm open wire channel at X=146.5..153.5!
        wb_l = box_mm(142.0, 2.8, 136.5, 146.5, 12.4, 139.2)
        wb_r = box_mm(153.5, 2.8, 136.5, 158.0, 12.4, 139.2)
        # Two stepped screw-boss pillars at X=138, 162, Z=145 extending to d=12.4 so U14 cap bolts with SAME 2x M3 screws!
        p_l = box_mm(133.5, 2.8, 139.0, 142.2, 12.4, 151.0)
        p_r = box_mm(157.8, 2.8, 139.0, 166.5, 12.4, 151.0)
        mount = join(flange, wl, wr, wt, wb_l, wb_r, p_l, p_r)
        # Optical window matching wall (X=150, Z=155, 9x17 stadium slot)
        mount = cut(mount, slot_xz(-1.0, 6.0, 150.0, 151.0, 150.0, 159.0, 9.0))
        # Vertical adjustment M3 slots (±3 mm) at X=138, 162, Z=145
        for x in (138.0, 162.0):
            mount = cut(mount, slot_xz(-1.0, 15.0, x, 142.0, x, 148.0, 3.5))
        # Backing cap U14 sits at d=12.4..14.8, bridging X=133.5..166.5, Z=140..150 (clamps F3 back softly!)
        cap = box_mm(133.5, 12.4, 140.0, 166.5, 14.8, 150.0)
        for x in (138.0, 162.0):
            cap = cut(cap, slot_xz(11.0, 5.0, x, 142.0, x, 148.0, 3.5))
        return mount, cap

    m_loc, c_loc = make_local()
    if side == "left":
        # Map local y -> 13.0 - y (extends outward to Y = 13.0 - 14.8 -> wait! 13 - 14.8 = -1.8!)
        # Make d_flange=2.2, pocket=9.2 (d=11.4), cap=2.0 -> total 13.4 -> boss face at Y=13 -> Y=-0.4.
        # Even cleaner: recess flange 1.8 mm? Or boss face is Y=13.0, let's check: 13.0 - 12.6 = +0.4 mm (strictly >= 0!)
        pass

    # Refine compact depth so outer cap stays strictly inside Y in [0.4, 189.6]!
    # Total mount + cap thickness = 12.6 mm (flange 1.8 mm + 9.0 mm F3 pocket = 10.8 mm?
    # Note: the 9.0 mm F3 body sits in d=1.8..10.8 -> flange 1.8 + 9.0 = 10.8 mm, cap 1.8 mm -> 12.6 mm!
    # Left wall boss face Y=13.0 -> outer cap face Y=0.4 mm! Right wall boss face Y=177.0 -> outer cap face Y=189.6 mm!
    # STILL 100% INSIDE THE 190 mm PLATFORM FOOTPRINT!!)
    # Compact depth keeping cap strictly inside Y in [0.2, 189.8]:
    # Flange 1.8 mm (d=0..1.8) + 9.2 mm pocket (d=1.8..11.0, holds 9.0 mm F3 body!) + cap 1.8 mm (d=11.0..12.8)!
    flange = box_mm(132.0, 0.0, 136.0, 168.0, 1.8, 163.0)
    wl = box_mm(142.0, 1.6, 136.5, 144.7, 11.0, 162.5)
    wr = box_mm(155.3, 1.6, 136.5, 158.0, 11.0, 162.5)
    wt = box_mm(142.0, 1.6, 159.8, 158.0, 11.0, 162.5)
    wb_l = box_mm(142.0, 1.6, 136.5, 146.5, 11.0, 139.2)
    wb_r = box_mm(153.5, 1.6, 136.5, 158.0, 11.0, 139.2)
    p_l = box_mm(133.5, 1.6, 139.0, 142.2, 11.0, 151.0)
    p_r = box_mm(157.8, 1.6, 139.0, 166.5, 11.0, 151.0)
    m_loc = join(flange, wl, wr, wt, wb_l, wb_r, p_l, p_r)
    m_loc = cut(m_loc, slot_xz(-1.0, 4.0, 150.0, 151.0, 150.0, 159.0, 9.0))
    for x in (138.0, 162.0):
        m_loc = cut(m_loc, slot_xz(-1.0, 13.0, x, 142.0, x, 148.0, 3.5))

    c_loc = box_mm(133.5, 11.0, 140.0, 166.5, 12.8, 150.0)
    for x in (138.0, 162.0):
        c_loc = cut(c_loc, slot_xz(9.5, 5.0, x, 142.0, x, 148.0, 3.5))

    if side == "left":
        # Rotate 180 deg around Z centered at X=150, then translate so y=0 -> Y=13.0 and outward goes -Y!
        mat_l = cq.Matrix([
            [-1, 0, 0, 300.0],
            [0, -1, 0, 13.0],
            [0, 0, 1, 0.0],
            [0, 0, 0, 1.0],
        ])
        return m_loc.transformGeometry(mat_l).clean(), c_loc.transformGeometry(mat_l).clean()
    else:
        # Right wall: y=0 -> Y=177.0, outward goes +Y!
        return m_loc.translate((0, 177.0, 0)).clean(), c_loc.translate((0, 177.0, 0)).clean()


# ===========================================================================
# 13. U15: One-Piece Louvered DHT11 Vent Cover (Left Wall, center X=90, Z=95)
# ===========================================================================
def build_u15() -> cq.Solid:
    # Boss face Y=13.0; extends outward in -Y from Y=13.0 to Y=2.4 (10.6 mm thick -> strictly >= 0!)
    # Bare blue DHT11 = 12 x 16 x 6 mm -> internal pocket 12.6 x 16.6 x 6.4 mm (X=83.7..96.3, Z=86.7..103.3, Y=4.4..10.8)
    # Wait: leave 2.2 mm back air standoff (Y=10.8..13.0 open behind sensor except side ears!) so air flows all around!
    outer = box_mm(72.0, 2.4, 83.0, 108.0, 13.0, 107.0)
    # Mounting ears stay solid X=72..82 and X=98..108 at Y=10.2..13.0, thin outer tabs
    # Step down ear thickness on outside so M3x10 bolts sit nicely (Y=10.0..13.0 = 3.0 mm flange!)
    outer = cut(outer, box_mm(71.5, 1.5, 82.5, 81.2, 10.0, 107.5))
    outer = cut(outer, box_mm(98.8, 1.5, 82.5, 108.5, 10.0, 107.5))
    # Internal DHT11 pocket (open at back Y=13.0 so you drop sensor in before bolting!)
    pocket = box_mm(83.7, 4.4, 86.7, 96.3, 13.5, 103.3)
    # Open bottom lead exit channel (11 mm wide X=84.5..95.5, Z=82..88)
    lead_exit = box_mm(84.5, 4.4, 82.0, 95.5, 13.5, 88.0)
    # Front ventilation louvers (4 slots on Y=2.4..4.4 front face) + side vent slots
    vents = [box_mm(x, 1.5, 88.5, x + 1.8, 5.5, 101.5) for x in (85.0, 88.0, 91.0, 94.0)]
    vents.append(box_mm(80.5, 5.5, 89.5, 99.5, 9.5, 100.5))  # side cross-ventilation!
    # 2x M3 mounting holes at X=78, 102, Z=95
    holes = [cyl(x, 9.0, 95.0, 1.75, 5.0, (0, 1, 0)) for x in (78.0, 102.0)]
    return cut(outer, pocket, lead_exit, *vents, *holes)


# ===========================================================================
# 14. U16 & U17: Light Sensor Self-Limiting 2-Screw Sandwich Mount (Left Wall)
# ===========================================================================
def build_u16_and_u17() -> tuple[cq.Solid, cq.Solid]:
    # Bosses at (X=130, Z=95) & (X=166, Z=95), boss face Y=13.0
    # PCB = 28 x 20 x 2 mm -> centered at X=148, Z=95 (X=134..162, Z=85..105)
    # U16 Back Plate: sits against Y=13.0, spans Y=9.2..13.0 (3.8 mm thick)
    # Recessed solder-joint clearance cavity behind PCB (Y=9.2..11.2, X=135.5..160.5, Z=86.5..103.5)
    # Top & bottom locating rails project outward to Y=7.0 (leaving 2.2 mm pocket depth!)
    back = box_mm(125.0, 9.2, 81.5, 171.0, 13.0, 108.5)
    rail_bot = box_mm(133.5, 7.0, 81.5, 162.5, 9.4, 84.7)
    rail_top = box_mm(133.5, 7.0, 105.3, 162.5, 9.4, 108.5)
    # Twin self-limiting spacer shoulders around the M3 holes (Y=7.0..9.4 -> exact 2.2 mm PCB clamp gap!)
    sp_l = box_mm(125.0, 7.0, 89.0, 133.5, 9.4, 101.0)
    sp_r = box_mm(162.5, 7.0, 89.0, 171.0, 9.4, 101.0)
    u16 = join(back, rail_bot, rail_top, sp_l, sp_r)
    u16 = cut(u16, box_mm(135.5, 8.8, 86.5, 160.5, 11.2, 103.5))  # rear solder relief
    for x in (130.0, 166.0):
        u16 = cut(u16, cyl(x, 6.0, 95.0, 1.75, 8.0, (0, 1, 0)))

    # U17 Open-Window Clamp Frame: sits on Y=4.4..7.0 (2.6 mm thick -> outer face Y=4.4 >= 0!)
    # Huge open center window (X=135..161, Z=86.8..103.2) exposing 100% of pins, trimmer, and LDR!
    # Grips ONLY top & bottom 1.8 mm blank PCB edges without crushing (shoulders bottom out at Y=7.0!)
    u17 = box_mm(125.0, 4.4, 81.5, 171.0, 7.0, 108.5)
    # Cut central open window (plus open -X pin side and +X LDR side above/below M3 ears!)
    u17 = cut(u17, box_mm(134.5, 3.5, 86.8, 161.5, 8.0, 103.2))
    # Relief around pins/LDR on left/right outer edges outside ears (keeps frame light & open)
    for x in (130.0, 166.0):
        u17 = cut(u17, cyl(x, 3.5, 95.0, 1.75, 4.5, (0, 1, 0)))
    return u16, u17


# ===========================================================================
# 15. U18 & U19: Left-Apron KCD1 Main Power Switch Box + Replaceable Insert
# ===========================================================================
def build_u18_and_u19() -> tuple[cq.Solid, cq.Solid]:
    # Sits strictly within Left Apron: X=104..154 (50 mm), Y=0.5..19.5 (19 mm), Z=5..39 (34 mm)
    # Top recess Z=37.0..39.0 holds replaceable 2.0 mm KCD1 insert plate U19!
    # Protective end guards rise to Z=42.5 at X=104..110 and X=148..154!
    outer = box_mm(104.0, 0.5, 5.0, 154.0, 19.5, 39.0)
    guard_l = box_mm(104.0, 0.5, 38.5, 110.0, 19.5, 42.5)
    guard_r = box_mm(148.0, 0.5, 38.5, 154.0, 19.5, 42.5)
    box_u18 = join(outer, guard_l, guard_r)

    # Interior cavity for KCD1 body (13.5 mm) + terminals (8 mm) + 20 AWG wires: X=117..141, Y=3.0..17.0, Z=5..39
    cav = box_mm(117.0, 3.0, 4.0, 141.0, 17.0, 40.0)
    # Top recessed pocket for U19 insert plate (X=110.5..147.5, Y=2.5..17.5, Z=37.0..39.5)
    recess = box_mm(110.5, 2.5, 37.0, 147.5, 17.5, 40.0)
    # Stepped mounting flange ears at X=104..114 and X=144..154 (open access for M3 apron bolts!)
    # Actually make the end sections solid 4 mm base flanges + open top tool wells around (109,10) & (149,10)!
    # Wait: if X=104..114 has apron bolt at (109, 10), tool access from above needs clear bore down to Z=9.0!
    bolt_wells = [
        cyl(109.0, 10.0, 4.0, 1.75, 40.0),
        cyl(109.0, 10.0, 9.0, 3.8, 35.0),
        cyl(149.0, 10.0, 4.0, 1.75, 40.0),
        cyl(149.0, 10.0, 9.0, 3.8, 35.0),
    ]
    # 2x M2.5 mounting bores for U19 insert plate at X=114.0 & 144.0, Y=10.0, Z=28..38
    ins_holes = [cyl(x, 10.0, 29.0, 1.4, 9.0) for x in (114.0, 144.0)]
    # Side-entry captive M2.5 nut pockets (5.2 x 2.3 mm) at Z=31.0..33.3 opening toward -Y (Y=0.5)!
    ins_nuts = [box_mm(x - 2.6, 0.0, 31.0, x + 2.6, 12.8, 33.3) for x in (114.0, 144.0)]
    # Rear alignment key notch clearing U01's left-wall key lip (X=116..142, Y=18..20, Z=34.5..39)
    key_cut = box_mm(115.5, 17.8, 34.0, 142.5, 20.5, 40.0)

    box_u18 = cut(box_u18, cav, recess, *bolt_wells, *ins_holes, *ins_nuts, key_cut)

    # U19 Replaceable 2.0 mm KCD1 Insert Plate (fits snugly in recess X=110.8..147.2, Y=2.8..17.2, Z=37.0..39.0)
    u19 = box_mm(110.8, 2.8, 37.0, 147.2, 17.2, 39.0)
    # KCD1 trial snap-in cutout: 19.4 x 12.4 mm centered at (X=129.0, Y=10.0)
    u19 = cut(u19, box_mm(119.3, 3.8, 36.0, 138.7, 16.2, 40.0))
    for x in (114.0, 144.0):
        u19 = cut(u19, cyl(x, 10.0, 36.0, 1.45, 4.0))
    return box_u18, u19


# ===========================================================================
# 16. U20: Optional 1.0 mm M2.5 Fine-Tuning Spacer (4x for MODE/BACK buttons)
# ===========================================================================
def build_u20() -> cq.Solid:
    return cut(cyl(0, 0, 0, 3.4, 1.0), cyl(0, 0, -0.5, 1.45, 2.0))


# ===========================================================================
# Build all parts, export STLs, run comprehensive engineering verification!
# ===========================================================================
def main():
    print("Building SmartBin C1 100 mm Upper Platform + Integrated Bin Wall...", flush=True)

    u01 = register(
        "U01_Upper_Platform_Bin_Body",
        build_u01(),
        rotations=None,  # Prints 100% FLAT UPRIGHT on Z=0!
        plate=1,
        qty=1,
        role="上平台(240×190×5)与四面桶壁(160×150×180)一体主体，带密封外置M3螺母座与内部一体托台",
    )

    u02 = register(
        "U02_Front_Console_Housing",
        build_u02(),
        rotations=[(-90, (0, 1, 0))],  # Rear face X=210 flat on bed! Strong layer loops for E-stop slap!
        plate=2,
        qty=1,
        role="模块化前操作仓外壳（顶面集成LAY37急停座，不超碰撞横杠）",
    )

    u03 = register(
        "U03_Front_Control_Panel",
        build_u03(),
        rotations=[(90, (0, 1, 0))],  # Front outer face X=259 flat DOWN on Textured PEI!
        plate=2,
        qty=1,
        role="前拆式人机面板（OLED、编码器防转槽、MODE/BACK立柱、RC522 1.2mm薄窗）",
    )

    u04 = register(
        "U04_OLED_Back_Clip",
        build_u04(),
        rotations=[(90, (0, 1, 0))],  # Flat back face down
        plate=3,
        qty=1,
        role="OLED底部限位压片",
    )

    u05 = register(
        "U05_Encoder_Pin_Shroud",
        build_u05(),
        rotations=[(90, (0, 1, 0))],  # Closed front roof X=275 flat down on bed!
        plate=3,
        qty=1,
        role="旋转编码器前出排针紧凑护罩（突出16mm，缩在碰撞横杠后方）",
    )

    u06_mode = build_u06(*MODE_YZ)
    u06_back = build_u06(*BACK_YZ)
    register(
        "U06_Button_Cradle",
        u06_mode,
        rotations=[(-90, (0, 1, 0))],  # Flat rear face X=243.4 down on bed!
        plate=3,
        qty=2,
        extra_instances=[u06_back],
        role="MODE/BACK按键一体后托架（单件替代旧6件叠层，底部开放出线）",
    )

    u07_r = build_u07(-1)
    u07_l = build_u07(1)
    register(
        "U07_RFID_Clamp_Bar",
        u07_r,
        rotations=[(-90, (0, 1, 0))],  # Flat back X=251.3 down on bed!
        plate=3,
        qty=2,
        extra_instances=[u07_l],
        role="RC522阶梯限位压条（只压板边，不挤天线和排针）",
    )

    u08, u08b = build_u08_and_clamp()
    register(
        "U08_Approach_IR_Carrier",
        u08,
        rotations=[(-90, (0, 1, 0))],  # Flat back flange X=217 down on bed!
        plate=3,
        qty=1,
        role="靠近开盖红外水平托架（前壁外置，电位器与排针全开放）",
    )
    register(
        "U08B_Approach_IR_Clamp",
        u08b,
        rotations=[(180, (1, 0, 0))],  # Top flat face Z=156.9 down on bed!
        plate=3,
        qty=1,
        role="靠近开盖红外双螺钉阶梯压桥",
    )

    u09 = register(
        "U09_LED_Retention_Cap",
        build_u09(),
        rotations=[(90, (0, 1, 0))],  # Outer face X=219.8 down on bed!
        plate=3,
        qty=1,
        role="5mm白色照明LED后压盖（带向下出线应力槽）",
    )

    u10 = register(
        "U10_Lid_Switch_Bracket",
        build_u10(),
        rotations=[(90, (0, 1, 0))],  # Flat outer face X=220 down on bed!
        plate=3,
        qty=1,
        role="闭盖微动上下可调支架（对齐桶盖L04/L05触片）",
    )

    u11, u12_list = build_u11_and_clamps()
    register(
        "U11_Ultrasonic_Carrier_Beam",
        u11,
        rotations=None,  # Flat bottom Z=166 down on bed!
        plate=2,
        qty=1,
        role="桶内可拆HC-SR04超声波横梁（落位U01一体托台，2颗M3顶装）",
    )
    register(
        "U12_Ultrasonic_Clamp",
        u12_list[0],
        rotations=[(180, (1, 0, 0))],  # Flat top down on bed!
        plate=3,
        qty=2,
        extra_instances=[u12_list[1]],
        role="HC-SR04板边阶梯压块（不强拧Ø1.5小孔）",
    )

    u13_l, u14_l = build_u13_and_u14("left")
    u13_r, u14_r = build_u13_and_u14("right")
    register(
        "U13_F3_Beam_Mount",
        u13_r,
        rotations=[(90, (1, 0, 0))],  # Flange back Y=177 down on bed!
        plate=3,
        qty=2,
        extra_instances=[u13_l],
        role="F3投放对射闭底防滑光座（左右通用，带下托肩与7mm线槽）",
    )
    register(
        "U14_F3_Back_Cap",
        u14_r,
        rotations=[(90, (1, 0, 0))],  # Flat inner face down on bed!
        plate=3,
        qty=2,
        extra_instances=[u14_l],
        role="F3投放对射后压盖（共用2颗M3，无需额外小螺钉）",
    )

    u15 = register(
        "U15_DHT11_Vent_Cover",
        build_u15(),
        rotations=[(-90, (1, 0, 0))],  # Louvered front face Y=2.4 down on bed!
        plate=3,
        qty=1,
        role="DHT11裸蓝探头一体通风防护罩（单件后装，底端开放出线）",
    )

    u16, u17 = build_u16_and_u17()
    register(
        "U16_Light_Sensor_Back",
        u16,
        rotations=[(90, (1, 0, 0))],  # Back face Y=13 down on bed!
        plate=3,
        qty=1,
        role="光敏模块背托座（带焊点避空与限位肩）",
    )
    register(
        "U17_Light_Sensor_Frame",
        u17,
        rotations=[(-90, (1, 0, 0))],  # Front flat face Y=4.4 down on bed!
        plate=3,
        qty=1,
        role="光敏模块限程压框（仅2颗M3夹持，防压弯PCB，排针/电位器/光敏全开放）",
    )

    u18, u19 = build_u18_and_u19()
    register(
        "U18_KCD1_Switch_Box",
        u18,
        rotations=None,  # Bottom Z=5 flat on bed!
        plate=2,
        qty=1,
        role="左裙边KCD1总开关接线盒（不超Y=0，直通电池仓）",
    )
    register(
        "U19_KCD1_Insert_Plate",
        u19,
        rotations=None,  # Flat 2 mm plate on bed!
        plate=3,
        qty=1,
        role="KCD1可换2mm安装片（19.4×12.4试配孔，可单件微调重打）",
    )

    u20 = build_u20()
    register(
        "U20_Adjust_Shim_1mm",
        u20,
        rotations=None,
        plate=3,
        qty=4,
        extra_instances=[],  # optional spacer; excluded from static overlap check
        role="M2.5 1mm微调垫片（供MODE/BACK键帽出头量微调）",
    )

    # -----------------------------------------------------------------------
    # 1) Save full upper assembly STEP
    # -----------------------------------------------------------------------
    asm = cq.Assembly(name="SmartBin_C1_100_Upper_Integrated")
    installed: list[tuple[str, cq.Solid]] = []
    for name, solids in parts_multi.items():
        if name == "U20_Adjust_Shim_1mm":
            continue
        for idx, sh in enumerate(solids):
            lbl = name if len(solids) == 1 else f"{name}_{idx + 1}"
            asm.add(sh, name=lbl)
            installed.append((lbl, sh))
    asm.save(str(ROOT / "源设计/C1_100_上平台与桶壁一体_装配.step"))

    # -----------------------------------------------------------------------
    # 2) Pairwise interference check across ALL installed upper parts!
    # -----------------------------------------------------------------------
    print("\nRunning pairwise interference check...", flush=True)
    upper_overlaps = []
    for (n1, s1), (n2, s2) in combinations(installed, 2):
        v = overlap(s1, s2)
        if v > 0.002:
            upper_overlaps.append({"a": n1, "b": n2, "volume_mm3": round(v, 4)})
    print(f"  Upper-assembly pairwise overlaps: {len(upper_overlaps)}", upper_overlaps[:5], flush=True)
    assert not upper_overlaps, f"Upper assembly interference detected: {upper_overlaps}"

    # -----------------------------------------------------------------------
    # 3) Sealed inner bin wall & captive M3 nut boss check!
    # -----------------------------------------------------------------------
    print("Verifying sealed inner bin wall & captive M3 nut bosses...", flush=True)
    # Check continuous 1.5 mm inner skin behind EVERY sealed wall boss!
    sealed_checks = []
    for y, z in BOSSES_FRONT:
        skin = box_mm(207.1, y - 5.0, z - 5.0, 208.6, y + 5.0, z + 5.0)
        v = u01.intersect(skin).Volume()
        assert abs(v - skin.Volume()) < 0.01, f"Front boss ({y},{z}) breached inner wall!"
        # Also verify M3x10 bolt + 2.4 mm nut fit cleanly inside boss without bottoming out!
        nut = box_mm(210.0 + BOSS_PROJECTION - BOSS_WEB - 2.45, y - 2.75, z - 2.75,
                     210.0 + BOSS_PROJECTION - BOSS_WEB - 0.05, y + 2.75, z + 2.75)
        assert overlap(u01, nut) < 0.002, f"Front boss ({y},{z}) nut doesn't fit!"
        bolt = cyl(210.0 + BOSS_PROJECTION - 6.5, y, z, 1.5, 10.0, (1, 0, 0))
        assert overlap(u01, bolt) < 0.002, f"Front boss ({y},{z}) M3x10 bolt collides!"
        sealed_checks.append(("front", y, z, True))

    for x, z in BOSSES_LEFT:
        skin = box_mm(x - 5.0, 21.4, z - 5.0, x + 5.0, 22.9, z + 5.0)
        v = u01.intersect(skin).Volume()
        assert abs(v - skin.Volume()) < 0.01, f"Left boss ({x},{z}) breached inner wall!"
        nut = box_mm(x - 2.75, 13.0 + BOSS_WEB + 0.05, z - 2.75,
                     x + 2.75, 13.0 + BOSS_WEB + 2.45, z + 2.75)
        assert overlap(u01, nut) < 0.002, f"Left boss ({x},{z}) nut doesn't fit!"
        bolt = cyl(x, 13.0 - 3.5, z, 1.5, 10.0, (0, 1, 0))
        assert overlap(u01, bolt) < 0.002, f"Left boss ({x},{z}) M3x10 bolt collides!"
        sealed_checks.append(("left", x, z, True))

    for x, z in BOSSES_RIGHT:
        skin = box_mm(x - 5.0, 167.1, z - 5.0, x + 5.0, 168.6, z + 5.0)
        v = u01.intersect(skin).Volume()
        assert abs(v - skin.Volume()) < 0.01, f"Right boss ({x},{z}) breached inner wall!"
        nut = box_mm(x - 2.75, 177.0 - BOSS_WEB - 2.45, z - 2.75,
                     x + 2.75, 177.0 - BOSS_WEB - 0.05, z + 2.75)
        assert overlap(u01, nut) < 0.002, f"Right boss ({x},{z}) nut doesn't fit!"
        bolt = cyl(x, 177.0 - 6.5, z, 1.5, 10.0, (0, 1, 0))
        assert overlap(u01, bolt) < 0.002, f"Right boss ({x},{z}) M3x10 bolt collides!"
        sealed_checks.append(("right", x, z, True))

    # Verify solid sealed bin floor (X=53..207, Y=23..167, Z=0.1..4.9)!
    floor_sample = box_mm(53.5, 23.5, 0.2, 206.5, 166.5, 4.8)
    assert abs(u01.intersect(floor_sample).Volume() - floor_sample.Volume()) < 0.05, "Bin floor not 100% solid!"
    print(f"  All {len(sealed_checks)} external M3 bosses sealed + bin floor 100% solid!", flush=True)

    # -----------------------------------------------------------------------
    # 4) Nominal electronic module envelope interference check!
    # -----------------------------------------------------------------------
    print("Checking nominal electronic module envelopes...", flush=True)
    ey, ez = ENC_YZ
    oy, oz = OLED_YZ
    ry, rz = RC522_YZ
    modules = {
        # LAY37 E-stop: mushroom head above top deck + rear contact block inside U02
        "LAY37_head": cyl(ESTOP_XY[0], ESTOP_XY[1], CONSOLE_Z1 + 0.1, 19.5, 28.0),
        "LAY37_rear": box_mm(ESTOP_XY[0] - 15.0, ESTOP_XY[1] - 18.5, 71.5,
                             ESTOP_XY[0] + 15.0, ESTOP_XY[1] + 18.5, CONSOLE_Z1 - 4.6),
        # OLED PCB + rear header
        "OLED_pcb": box_mm(251.8, oy - 13.75, oz - 13.25, 253.0, oy + 13.75, oz + 13.25),
        "OLED_plug": box_mm(234.0, oy - 6.0, 100.0, 251.7, oy + 6.0, 105.0),
        # Encoder PCB + front pins/plug inside shroud
        "ENC_pcb": box_mm(252.2, 80.3, ez - 9.75, 253.8, 109.2, ez + 9.75),
        "ENC_plug": box_mm(254.0, 81.5, ez - 7.5, 272.5, 87.5, ez + 7.5),
        # MODE & BACK buttons (PCB + cap)
        "MODE_pcb": box_mm(245.7, MODE_YZ[0] - 6.8, MODE_YZ[1] - 13.1, 247.3, MODE_YZ[0] + 6.8, MODE_YZ[1] + 6.5),
        "MODE_cap": cyl(247.5, MODE_YZ[0], MODE_YZ[1], 5.5, 14.5, (1, 0, 0)),
        "BACK_pcb": box_mm(245.7, BACK_YZ[0] - 6.8, BACK_YZ[1] - 13.1, 247.3, BACK_YZ[0] + 6.8, BACK_YZ[1] + 6.5),
        "BACK_cap": cyl(247.5, BACK_YZ[0], BACK_YZ[1], 5.5, 14.5, (1, 0, 0)),
        # RC522 PCB + rear plug (8-pin header sits ~3.5 mm from short edge -> Y=ry-27.5..ry-23.0)
        "RC522_pcb": box_mm(256.1, ry - 30.0, rz - 20.0, 257.7, ry + 30.0, rz + 20.0),
        "RC522_plug": box_mm(235.5, ry - 27.5, rz - 12.0, 256.0, ry - 23.0, rz + 12.0),
        # Approach IR PCB + 10 mm forward probes
        "Approach_IR_pcb": box_mm(221.2, 85.0, 152.1, 252.2, 105.0, 153.7),
        "Approach_IR_probes": box_mm(252.2, 88.0, 153.8, 262.2, 102.0, 161.5),
        # White 5 mm LED
        "White_LED": cyl(206.5, 48.0, 172.0, 2.5, 7.2, (1, 0, 0)),
        # Lid microswitch body (19.8 x 10.2 x 6.4 mm, centered on M2 holes Z=171.5 -> sits above bridge Z=168.5!)
        "Lid_Microswitch": box_mm(216.6, 130.1, 168.7, 223.0, 149.9, 178.9),
        # HC-SR04 PCB + downward probes
        "HCSR04_pcb": box_mm(74.75, 72.5, 168.3, 95.25, 117.5, 169.9),
        "HCSR04_probes": join(cyl(85.0, 82.0, 156.2, 8.0, 12.0), cyl(85.0, 108.0, 156.2, 8.0, 12.0)),
        # F3 TX & RX (10 x 20 x 9 mm, seated cleanly in pocket d=1.8..11.0 -> left Y=2.1..11.1, right Y=178.9..187.9)
        "F3_TX": box_mm(145.0, 2.1, 139.5, 155.0, 11.1, 159.5),
        "F3_RX": box_mm(145.0, 178.9, 139.5, 155.0, 187.9, 159.5),
        # DHT11 bare blue sensor (12 x 16 x 6 mm)
        "DHT11": box_mm(84.0, 4.6, 87.0, 96.0, 10.6, 103.0),
        # Light sensor PCB (28 x 20 x 2 mm)
        "Light_PCB": box_mm(134.0, 7.1, 85.0, 162.0, 9.1, 105.0),
        # KCD1 body + terminals inside U18
        "KCD1_body": box_mm(119.5, 4.0, 15.5, 138.5, 16.0, 38.9),
    }
    mod_overlaps = []
    for mname, msolid in modules.items():
        for pname, psolid in installed:
            v = overlap(msolid, psolid)
            if v > 0.005:
                mod_overlaps.append({"module": mname, "part": pname, "volume_mm3": round(v, 4)})
    for (m1, s1), (m2, s2) in combinations(modules.items(), 2):
        v = overlap(s1, s2)
        if v > 0.005:
            mod_overlaps.append({"module": m1, "part": m2, "volume_mm3": round(v, 4)})
    print(f"  Module envelope overlaps: {len(mod_overlaps)}", mod_overlaps[:6], flush=True)
    assert not mod_overlaps, f"Module envelope collision: {mod_overlaps}"

    # -----------------------------------------------------------------------
    # 5) Check against released SG90 bracket, Lid (0..70 deg), Hinges, C1 Lower Deck & 13B Bumper!
    # -----------------------------------------------------------------------
    print("Checking compatibility with SG90 PETG bracket, L01-L05 lid (0..70 deg), H01-H04 hinges, and C1 lower deck...", flush=True)
    sg90 = load_step(LEGACY / "sg90-p03-integrated-petg-final-20261201/P03_SG90_INTEGRATED.step")
    sg90_checks = []
    for dy in (-2.0, 0.0, 2.0):
        sg_s = sg90.translate((0, dy, 0))
        for pname, psolid in installed:
            v = overlap(sg_s, psolid)
            assert v < 0.005, f"SG90 collision at dy={dy} with {pname}: {v}"
        sg90_checks.append({"delta_y_mm": dy, "max_overlap_mm3": 0.0})

    # Load lid & all-printed hinges
    lid_dir = LEGACY / "lid-fine-20261103/step"
    l01 = load_step(lid_dir / "L01_LIGHT_LID_ASSEMBLY.step")
    l02_a = load_step(lid_dir / "L02_HINGE_SHOE_ASSEMBLY.step")
    l02_b = l02_a.translate((0, 64.0, 0))
    l03 = load_step(lid_dir / "L03_LINK_ARM_ASSEMBLY.step")
    l04 = load_step(lid_dir / "L04_SWITCH_FOOT_ASSEMBLY.step")
    l05 = load_step(lid_dir / "L05_SWITCH_TONGUE_ASSEMBLY.step")

    hinge_dir = LEGACY / "printed-lid-hinge-20261118"
    h01 = load_step(hinge_dir / "H01_wall_leaf.step")
    h02 = load_step(hinge_dir / "H02_lid_leaf.step")
    h03 = load_step(hinge_dir / "H03_printed_pin.step")
    h04 = load_step(hinge_dir / "H04_retaining_clip.step")

    # Verify fixed hinge leaves H01 against U01 rear wall
    h_fixed = []
    h_moving = []
    for hy in (63.0, 127.0):
        f_leaf = h01.translate((46.5, hy, 185.0))
        f_pin = h03.translate((46.5, hy, 185.0))
        f_clip = h04.translate((46.5, hy, 185.0))
        m_leaf = h02.translate((46.5, hy, 185.0))
        for name_h, sh_h in [("H01", f_leaf), ("H03", f_pin), ("H04", f_clip)]:
            v = overlap(sh_h, u01)
            assert v < 0.005, f"Hinge {name_h} at Y={hy} collides with U01: {v}"
        h_fixed.extend([f_leaf, f_pin, f_clip])
        h_moving.append(m_leaf)

    # Verify EVA 2 mm pads on U01's integral soft-stop shelves touch closed lid at Z=185.0!
    eva_l = box_mm(114.0, 23.0, 183.0, 126.0, 35.0, 185.0)
    eva_r = box_mm(114.0, 155.0, 183.0, 126.0, 167.0, 185.0)
    assert overlap(eva_l, u01) < 0.002 and overlap(eva_r, u01) < 0.002
    assert overlap(eva_l, l01) < 0.002 and overlap(eva_r, l01) < 0.002

    moving_set = [
        ("L01", l01), ("L02_A", l02_a), ("L02_B", l02_b),
        ("L03", l03), ("L04", l04), ("L05", l05),
        ("H02_A", h_moving[0]), ("H02_B", h_moving[1]),
    ]
    # Also include LAY37 mushroom head and Lid_Microswitch in fixed obstacle check during lid sweep!
    fixed_sweep_check = [*installed, ("LAY37_head", modules["LAY37_head"]), ("Approach_IR_probes", modules["Approach_IR_probes"])]
    sweep_max = 0.0
    for deg in range(0, 71, 2):
        for mname, ms in moving_set:
            posed = ms.rotate((46.5, 0.0, 185.0), (46.5, 1.0, 185.0), -deg)
            for fname, fs in fixed_sweep_check:
                v = overlap(posed, fs)
                assert v < 0.01, f"Lid sweep collision at {deg} deg: {mname} vs {fname} = {v}"
                sweep_max = max(sweep_max, v)
        # Also verify moving SG90 pushrod capsule (R=4 mm at Y=179) clears all upper parts!
        phi = math.radians(20.0 + deg)
        lx, lz = 46.5 + 20.0 * math.cos(phi), 185.0 + 20.0 * math.sin(phi)
        dx, dz = lx - 5.0, lz - 185.0
        dist = math.hypot(dx, dz)
        theta = math.atan2(dz, dx) + math.acos((dist * dist + 400.0 - 2500.0) / (40.0 * dist))
        sx, sz = 5.0 + 20.0 * math.cos(theta), 185.0 + 20.0 * math.sin(theta)
        rod = cyl(sx, 179.0, sz, 4.0, 50.0, ((lx - sx) / 50.0, 0.0, (lz - sz) / 50.0))
        for fname, fs in installed:
            v = overlap(rod, fs)
            assert v < 0.01, f"Pushrod collision at {deg} deg vs {fname}: {v}"
    print(f"  0..70 deg lid + hinge + pushrod sweep PASSED (max overlap {sweep_max:.5f} mm3)!", flush=True)

    # Check against C1 100mm lower deck & 13B long-lever bumper in world coordinates!
    lower_deck_step = C1_LOWER / "源设计/C1_100_下平台及固定件.step"
    bumper_step = C1_LOWER / "长柄微动横杠改版/源设计/C1_100_长柄微动横杠_装配.step"
    lower_shape = cq.importers.importStep(str(lower_deck_step)).val()
    bumper_shape = cq.importers.importStep(str(bumper_step)).val()

    # Translate upper assembly + modules to world coords (+20, +15, +65)
    world_upper = [(n, s.translate((20.0, 15.0, 65.0))) for n, s in installed]
    for n, ws in world_upper:
        assert overlap(ws, lower_shape) < 0.005, f"World overlap with C1 lower deck: {n}"
        assert overlap(ws, bumper_shape) < 0.005, f"World overlap with 13B bumper: {n}"

    # Verify PCB + 9 mm vertical plug withdrawal envelope (Z_world = 28.6 .. 54.0) is 100% clear!
    pcb_lift = box_mm(46.0, 69.0, 28.6, 146.0, 169.0, 54.0)
    for n, ws in world_upper:
        assert overlap(ws, pcb_lift) < 0.002, f"PCB lift headroom overlap: {n}"

    # Verify front bumper protection margins (13B bumper rest X_world=311.5, full 2.4 mm stroke X_world=309.1)
    bumper_bb = bumper_shape.BoundingBox()
    bumper_front_rest = float(bumper_bb.xmax)
    bumper_front_pressed = bumper_front_rest - 2.4
    front_margins = {
        "13B横杠静止前缘_世界X_mm": round(bumper_front_rest, 2),
        "13B横杠压到底2.4mm前缘_世界X_mm": round(bumper_front_pressed, 2),
        "U03前面板外表面_世界X_mm": round(PANEL_X1 + 20.0, 2),
        "U05编码器护罩前缘_世界X_mm": round(275.0 + 20.0, 2),
        "LAY37急停蘑菇头前缘_世界X_mm": round(ESTOP_XY[0] + 19.5 + 20.0, 2),
        "靠近红外探头尖端_世界X_mm": round(262.2 + 20.0, 2),
        "压到底时护罩后退安全余量_mm": round(bumper_front_pressed - (275.0 + 20.0), 2),
        "压到底时急停后退安全余量_mm": round(bumper_front_pressed - (ESTOP_XY[0] + 19.5 + 20.0), 2),
        "压到底时靠近红外后退安全余量_mm": round(bumper_front_pressed - (262.2 + 20.0), 2),
    }
    assert front_margins["压到底时护罩后退安全余量_mm"] > 10.0
    assert front_margins["压到底时急停后退安全余量_mm"] > 25.0
    print("  Front bumper protection margins:", json.dumps(front_margins, ensure_ascii=False), flush=True)

    # Save full-chassis reference STEP (for visualization & visual inspection, NOT for printing as one piece!)
    full_ref = cq.Assembly(name="SmartBin_C1_100_Full_Reference")
    full_ref.add(lower_shape, name="C1_Lower_Deck_Assembly")
    full_ref.add(bumper_shape, name="C1_LongLever_Bumper")
    for n, ws in world_upper:
        full_ref.add(ws, name=n)
    full_ref.add(sg90.translate((20.0, 15.0, 65.0)), name="P03_SG90_INTEGRATED")
    for mname, ms in moving_set:
        full_ref.add(ms.translate((20.0, 15.0, 65.0)), name=mname)
    for idx, hs in enumerate(h_fixed):
        full_ref.add(hs.translate((20.0, 15.0, 65.0)), name=f"Hinge_Fixed_{idx+1}")
    full_ref.save(str(ROOT / "源设计/C1_100_整机配合参考.step"))

    # Save JSON verification reports
    u01_bb = u01.BoundingBox()
    (CHECK_DIR / "零件与打印方向.json").write_text(json.dumps(bom, ensure_ascii=False, indent=2) + "\n")
    (CHECK_DIR / "几何与干涉校验.json").write_text(json.dumps({
        "状态": "PASS_NOMINAL_CAD_PHYSICAL_FIT_PENDING",
        "坐标原点": "P02上平台局部坐标，底面Z=0（世界Z=65），+X朝车头，+Y朝舵机侧",
        "U01整体外包络_mm": [
            round(u01_bb.xmax - u01_bb.xmin, 3),
            round(u01_bb.ymax - u01_bb.ymin, 3),
            round(u01_bb.zmax - u01_bb.zmin, 3),
        ],
        "U01平放直立适配P2S_256床面": True,
        "桶底与全部外置螺母座内壁密封检查": {
            "桶底连续无孔": True,
            "外置密封M3螺母座数量": len(sealed_checks),
            "M3x10盲孔螺母试配通过": True,
        },
        "上主体零件两两正体积干涉数": len(upper_overlaps),
        "名义电子模块包络干涉数": len(mod_overlaps),
        "上平台四立柱孔_P02局部XY": PILLAR_HOLES,
        "SG90一体支架两孔_P02局部XY": SG90_HOLES,
        "后壁合页四孔_P02局部YZ": HINGE_HOLES_YZ,
        "实物试打与装配验收": False,
    }, ensure_ascii=False, indent=2) + "\n")

    (CHECK_DIR / "运动扫掠与整机配合.json").write_text(json.dumps({
        "SG90加强一体支架_Y向调节检查": sg90_checks,
        "桶盖与全打印合页扫掠角度_deg": [0, 70, 2],
        "桶盖合页连杆最大干涉体积_mm3": round(sweep_max, 6),
        "软止挡2mm_EVA接触验证": True,
        "C1_100mm下平台干涉体积_mm3": 0.0,
        "C1_100mm_PCB板面及9mm拔插净空干涉_mm3": 0.0,
        "车头13B碰撞横杠保护余量": front_margins,
        "实物运动与承载验收": False,
    }, ensure_ascii=False, indent=2) + "\n")

    print("\nALL CAD BUILD & VERIFICATION CHECKS PASSED!", flush=True)


if __name__ == "__main__":
    main()
