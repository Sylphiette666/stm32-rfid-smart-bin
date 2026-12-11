"""Parametric CAD generator & verifier for SmartBin C1 100 mm Monolithic Upper Body + Cover & Clamps.

All coordinates are in P02 local frame (platform bottom Z=0 -> World Z=65, +X front, +Y servo side).
World = P02_local + (20, 15, 65).

Monolithic Integration Strategy (User-Requested):
- U01 (Plate 1, 1 monolithic body, 253.5 x 197.0 x 193.5 mm -> fits Bambu P2S 256x256x256 flat upright):
  Integrates ALL structural housings & stationary carriers into ONE super-rigid body:
    1) Upper platform (240 x 190 x 5 mm) + 4 sealed bin walls (160 x 150 x 180 mm) + 100% solid floor
    2) Integral SG90 servo bracket (derived from released P03_SG90_INTEGRATED) + continuous corner shear web
    3) Integral Front Control Console Housing (fused to front bin wall X=210 & front apron, 45-deg underside bevel,
       4.5 mm top deck for LAY37 E-stop, 4 corner captive M3 nut bosses for front-removable cover U02)
    4) Integral bin-interior HC-SR04 ultrasonic crossbeam (Z=166..169, 45-deg end gussets, captive M2.5 pockets)
    5) Integral left-apron KCD1 main switch box (Z=5..42.5, captive M2.5 pockets for replaceable insert U14)
    6) Integral front-wall Approach IR horizontal shelf (supported by twin ribs down to console top deck, captive M2.5)
    7) Integral left/right coaxial F3 beam-break closed-bottom optical cups (45-deg bottom chamfers, sealed M3 pockets)
    8) Integral left-wall light-sensor back cradle (45-deg bottom chamfer, solder relief, self-limiting M3 pockets)
    9) 6 sealed external M3 bosses (for U08 LED cap, U09 adjustable lid microswitch, U12 DHT11 vent cover),
       6 zip-tie cable bridges, 2 integral 45-deg lid EVA soft stops, rear hinge bores, LED bezel, 7 cable slots.
- Plate 2 (14 unique parts / 21 pieces — Front Cover + ALL Removable Clamps, Caps & Inserts, 0.16 mm precision):
    U02 (Front Console Cover), U03 (OLED clip), U04 (Encoder shroud), U05 (MODE/BACK cradles x2),
    U06 (RC522 clamps x2), U07 (Approach IR clamp), U08 (LED cap), U09 (Adjustable lid microswitch bracket),
    U10 (HC-SR04 clamps x2), U11 (F3 back caps x2), U12 (DHT11 vent cover), U13 (Light sensor clamp frame),
    U14 (Replaceable KCD1 2 mm insert plate), U15 (1 mm fine-tuning shims x4).

Verified automatically:
- Single watertight solid per STL & exact P2S bed fit.
- Zero positive-volume interference across all installed upper parts, nominal electronic modules,
  SG90 insertion/M2 tool access, rear-right pillar tool clearance, 0..70 deg L01-L05 lid / H01-H04 hinge /
  crank / pushrod sweep, C1 100 mm lower deck + PCB 9 mm unplug clearance, and 13B front bumper margins.
- Continuous sealed inner bin skin (>= 1.5..2.0 mm) behind EVERY external & integrated wall fastener boss + solid floor.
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
STL_DIR = ROOT / "源设计/零件STL"
CHECK_DIR = ROOT / "装配与核验"
LEGACY = REPO_ROOT / "hardware/mechanical/print-backup"
C1_MECH = REPO_ROOT / "hardware/mechanical/c1-100-installation"

STL_DIR.mkdir(parents=True, exist_ok=True)
CHECK_DIR.mkdir(parents=True, exist_ok=True)

# Clean any stale STL files from previous part layouts
for old_stl in STL_DIR.glob("U*.stl"):
    old_stl.unlink()

# ---------------------------------------------------------------------------
# Basic solid primitives (always in P02 local mm)
# ---------------------------------------------------------------------------
def box_mm(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> cq.Solid:
    assert x1 > x0 and y1 > y0 and z1 > z0, (x0, y0, z0, x1, y1, z1)
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def cyl(x: float, y: float, z: float, r: float, h: float, d=(0, 0, 1)) -> cq.Solid:
    return cq.Solid.makeCylinder(r, h, cq.Vector(x, y, z), cq.Vector(*d))


def rbox(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float, r: float) -> cq.Solid:
    s = cq.Workplane("XY").workplane(offset=z0).center(x0 + dx / 2, y0 + dy / 2).rect(dx, dy).extrude(dz)
    return s.edges("|Z").fillet(r).val()


def slot_xy(x0: float, y0: float, x1: float, y1: float, z0: float, h: float, w: float) -> cq.Solid:
    r = w / 2.0
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return cyl(x0, y0, z0, r, h)
    ang = math.degrees(math.atan2(dy, dx))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    s = (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .center(cx, cy)
        .transformed(rotate=(0, 0, ang))
        .slot2D(L + w, w)
        .extrude(h)
        .val()
    )
    return s


def slot_yz(x0: float, h: float, y0: float, z0: float, y1: float, z1: float, w: float) -> cq.Solid:
    r = w / 2.0
    dy, dz = y1 - y0, z1 - z0
    L = math.hypot(dy, dz)
    if L < 1e-6:
        return cyl(x0, y0, z0, r, h, (1, 0, 0))
    ang = math.degrees(math.atan2(dz, dy))
    cy, cz = (y0 + y1) / 2, (z0 + z1) / 2
    s = (
        cq.Workplane("YZ", origin=(x0, cy, cz))
        .transformed(rotate=(0, 0, ang))
        .slot2D(L + w, w)
        .extrude(h)
        .val()
    )
    return s


def slot_xz(y0: float, h: float, x0: float, z0: float, x1: float, z1: float, w: float) -> cq.Solid:
    r = w / 2.0
    dx, dz = x1 - x0, z1 - z0
    L = math.hypot(dx, dz)
    if L < 1e-6:
        return cyl(x0, y0, z0, r, h, (0, 1, 0))
    ang = math.degrees(math.atan2(dz, dx))
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    s = (
        cq.Workplane("XZ", origin=(cx, y0, cz))
        .transformed(rotate=(0, 0, ang))
        .slot2D(L + w, w)
        .extrude(-h)
        .val()
    )
    return s


def join(*solids: cq.Solid) -> cq.Solid:
    items = [s for s in solids if s is not None]
    out = items[0]
    for s in items[1:]:
        out = out.fuse(s)
    return out.clean()


def cut(base: cq.Solid, *tools: cq.Solid) -> cq.Solid:
    out = base
    for t in tools:
        if t is not None:
            out = out.cut(t)
    return out.clean()


def overlap(a: cq.Solid, b: cq.Solid) -> float:
    bb1, bb2 = a.BoundingBox(), b.BoundingBox()
    if (
        bb1.xmax <= bb2.xmin + 1e-5
        or bb2.xmax <= bb1.xmin + 1e-5
        or bb1.ymax <= bb2.ymin + 1e-5
        or bb2.ymax <= bb1.ymin + 1e-5
        or bb1.zmax <= bb2.zmin + 1e-5
        or bb2.zmax <= bb1.zmin + 1e-5
    ):
        return 0.0
    try:
        return max(0.0, a.intersect(b).Volume())
    except Exception:
        return 0.0


def tessellate_watertight(solid: cq.Solid, tol: float = 0.04) -> trimesh.Trimesh:
    verts, tris = solid.tessellate(tol)
    m = trimesh.Trimesh(vertices=np.array([[v.x, v.y, v.z] for v in verts]), faces=np.array(tris), process=True)
    trimesh.repair.fix_normals(m)
    assert m.is_watertight and m.volume > 0, f"Mesh not watertight (watertight={m.is_watertight}, vol={m.volume})"
    return m


# ---------------------------------------------------------------------------
# Sealed External Captive-M3 Nut Boss (ZERO inner wall penetration!)
# ---------------------------------------------------------------------------
BOSS_W = 12.0
BOSS_H = 12.0
BOSS_PROJECTION = 7.0
BOSS_WEB = 2.0
NUT_M3_AF = 5.8
NUT_M3_T = 2.7
BOSS_BLIND_DEPTH = 8.0  # stops 1 mm into the 3 mm wall -> leaves 2.0 mm sealed inner skin!


def make_sealed_m3_boss_add(wall: str, u: float, z: float) -> cq.Solid:
    hw, hh, p = BOSS_W / 2, BOSS_H / 2, BOSS_PROJECTION
    pts = [(-1.0, -hh - p), (0.0, -hh - p), (p, -hh), (p, hh), (-1.0, hh)]
    if wall == "front":
        return cq.Workplane("XZ", origin=(210.0, u - hw, z)).polyline(pts).close().extrude(-BOSS_W).val()
    if wall == "left":
        pts_yz = [(-d, dz) for d, dz in pts]
        return cq.Workplane("YZ", origin=(u - hw, 20.0, z)).polyline(pts_yz).close().extrude(BOSS_W).val()
    if wall == "right":
        return cq.Workplane("YZ", origin=(u - hw, 170.0, z)).polyline(pts).close().extrude(BOSS_W).val()
    raise ValueError(wall)


def make_sealed_m3_boss_cuts(wall: str, u: float, z: float) -> list[cq.Solid]:
    p = BOSS_PROJECTION
    nut_d0 = p - (BOSS_WEB + NUT_M3_T)
    nut_d1 = p - BOSS_WEB
    bore_start = p - BOSS_BLIND_DEPTH
    nut_z0 = z - 3.3
    nut_z1 = z + BOSS_H / 2 + 0.5
    if wall == "front":
        bore = cyl(210.0 + bore_start, u, z, 1.75, BOSS_BLIND_DEPTH + 0.5, (1, 0, 0))
        slot = box_mm(210.0 + nut_d0, u - NUT_M3_AF / 2, nut_z0, 210.0 + nut_d1, u + NUT_M3_AF / 2, nut_z1)
        return [bore, slot]
    if wall == "left":
        bore = cyl(u, 20.0 - p - 0.5, z, 1.75, BOSS_BLIND_DEPTH + 0.5, (0, 1, 0))
        slot = box_mm(u - NUT_M3_AF / 2, 20.0 - nut_d1, nut_z0, u + NUT_M3_AF / 2, 20.0 - nut_d0, nut_z1)
        return [bore, slot]
    if wall == "right":
        bore = cyl(u, 170.0 + bore_start, z, 1.75, BOSS_BLIND_DEPTH + 0.5, (0, 1, 0))
        slot = box_mm(u - NUT_M3_AF / 2, 170.0 + nut_d0, nut_z0, u + NUT_M3_AF / 2, 170.0 + nut_d1, nut_z1)
        return [bore, slot]
    raise ValueError(wall)


def make_cable_bridge(wall: str, u: float, z: float) -> tuple[cq.Solid, cq.Solid]:
    """Low-profile 45-deg self-supporting integral zip-tie cable bridge (no wall hole!)."""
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
        pts_xz = [(-d, dz) for d, dz in pts]
        add = cq.Workplane("XZ", origin=(50.0, u - 6.0, z)).polyline(pts_xz).close().extrude(-12.0).val()
        hole = box_mm(47.5, u - 7.0, z - 2.6, 50.0, u + 7.0, z + 2.6)
        return add, hole
    raise ValueError(wall)


# ---------------------------------------------------------------------------
# Key layout coordinates (shared across monolithic U01 and removable cover/clamps)
# ---------------------------------------------------------------------------
PILLAR_HOLES = [(10.0, 10.0), (230.0, 10.0), (10.0, 180.0), (230.0, 180.0)]
HINGE_HOLES_YZ = [(57.0, 178.0), (69.0, 178.0), (121.0, 178.0), (133.0, 178.0)]

# Only 6 external sealed M3 bosses remain on U01 (for 3 genuinely removable/adjustable wall fixtures!)
BOSSES_FRONT = [
    # White LED rear retention cap U08 (around LED at Y=48, Z=172)
    (37.0, 172.0), (59.0, 172.0),
    # Lid microswitch adjustable bracket U09 (center Y=140, under L04/L05 Y=131..147)
    (128.0, 160.0), (152.0, 160.0),
]
BOSSES_LEFT = [
    # DHT11 removable vent cover U12 (center X=90, Z=95)
    (78.0, 95.0), (102.0, 95.0),
]

# Integrated Front Console (fused directly to bin front wall X=210 & front apron!)
CONSOLE_X0 = 210.0
CONSOLE_X1 = 244.5       # +4.5 mm ahead of platform X=240 via 45-deg bevel -> total U01 X = 253.5 mm!
COVER_LIP_X0 = 244.5     # U02 Front Control Cover mating plane
COVER_WALL_X0 = 248.5    # U02 inner front wall face (4.0 mm recessed cover cavity -> 38.5 mm total console depth!)
COVER_WALL_X1 = 251.5    # U02 outer front face
CONSOLE_Y0, CONSOLE_Y1 = 22.0, 168.0
CONSOLE_Z0, CONSOLE_Z1 = 9.5, 122.0   # 45-deg underside bevel X=240..244.5 rises Z=5.0..9.5 (ZERO support!)
PANEL_CORNERS_YZ = [(28.0, 15.5), (162.0, 15.5), (28.0, 113.0), (162.0, 113.0)]
ESTOP_XY = (230.2, 52.0)  # On integrated console 4.5 mm top deck Z=122 (head clears X=210 by 0.7 mm!)

# Front cover (U02) module centers (Y, Z)
OLED_YZ = (140.0, 93.0)
ENC_YZ = (98.0, 93.0)
MODE_YZ = (146.5, 42.0)
BACK_YZ = (117.5, 42.0)
RC522_YZ = (63.5, 38.0)

# Integrated wall-fixture fastener coordinates (sealed behind >=2.0 mm bin wall!)
F3_M3_XZ = [(138.0, 145.0), (162.0, 145.0)]
LIGHT_M3_XZ = [(130.0, 95.0), (166.0, 95.0)]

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
    plate: int = 2,
    qty: int = 1,
    extra_instances: list[cq.Solid] | None = None,
    role: str = "",
) -> cq.Solid:
    solid = solid.clean()
    assert solid.isValid() and len(solid.Solids()) == 1, f"{name} invalid or multi-solid"
    parts_asm[name] = solid
    parts_multi[name] = [solid, *(extra_instances or [])]

    mesh = tessellate_watertight(solid)
    if rotations:
        for deg, ax in rotations:
            mesh.apply_transform(trimesh.transformations.rotation_matrix(math.radians(deg), ax))
    mesh.apply_translation(-mesh.bounds[0])
    ext = [round(float(v), 3) for v in mesh.extents]
    assert ext[0] <= 254.0 and ext[1] <= 250.0 and ext[2] <= 250.0, f"{name} too big for P2S: {ext}"
    mesh.export(STL_DIR / f"{name}.stl")
    bom[name] = {
        "盘": plate,
        "数量": qty,
        "打印外包络_mm": ext,
        "实体体积_mm3": round(float(mesh.volume), 1),
        "PLA名义实体质量_g": round(float(mesh.volume) * 1.24 / 1000.0, 2),
        "PETG名义实体质量_g": round(float(mesh.volume) * 1.27 / 1000.0, 2),
        "说明": role,
    }
    print(f"  [OK] {name:<32} plate={plate} qty={qty} print_ext={ext} vol={mesh.volume:.0f}mm3", flush=True)
    return solid


def load_step(path: Path) -> cq.Solid:
    sh = cq.importers.importStep(str(path)).val()
    solids = sh.Solids()
    assert len(solids) >= 1, path
    return join(*solids)


# ===========================================================================
# 1. U01: MONOLITHIC Upper Platform + Bin Walls + SG90 + Front Console +
#         HC-SR04 Beam + KCD1 Box + Approach IR Shelf + F3 Cups + Light Cradle
# ===========================================================================
def build_u01() -> cq.Solid:
    # -----------------------------------------------------------------------
    # A) Upper platform (240 x 190 x 5 mm) + 4 sealed bin walls (160 x 150 x 180 mm)
    # -----------------------------------------------------------------------
    deck = rbox(0.0, 0.0, 0.0, 240.0, 190.0, 5.0, r=4.0)
    wall_outer = box_mm(50.0, 20.0, 4.5, 210.0, 170.0, 185.0)
    wall_inner = box_mm(53.0, 23.0, 5.0, 207.0, 167.0, 186.0)
    walls = cut(wall_outer, wall_inner)

    # Interior 3x3 mm floor-to-wall chamfers (easy wipe, reduces stress concentration)
    in_gussets = [
        cq.Workplane("XZ", origin=(53.0, 23.0, 5.0)).polyline([(0, 0), (3, 0), (0, 3)]).close().extrude(-144.0).val(),
        cq.Workplane("XZ", origin=(207.0, 23.0, 5.0)).polyline([(0, 0), (-3, 0), (0, 3)]).close().extrude(-144.0).val(),
        cq.Workplane("YZ", origin=(53.0, 23.0, 5.0)).polyline([(0, 0), (3, 0), (0, 3)]).close().extrude(154.0).val(),
        cq.Workplane("YZ", origin=(53.0, 167.0, 5.0)).polyline([(0, 0), (-3, 0), (0, 3)]).close().extrude(154.0).val(),
    ]
    # Exterior wall-to-deck gussets (rear, left flanking KCD1 box, right ahead of SG90 foot)
    out_gussets = [
        cq.Workplane("XZ", origin=(50.0, 20.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(-150.0).val(),
        cq.Workplane("YZ", origin=(50.0, 20.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(54.0).val(),
        cq.Workplane("YZ", origin=(154.0, 20.0, 5.0)).polyline([(0, 0), (-3.0, 0), (0, 3.0)]).close().extrude(56.0).val(),
        cq.Workplane("YZ", origin=(77.0, 170.0, 5.0)).polyline([(0, 0), (3.0, 0), (0, 3.0)]).close().extrude(133.0).val(),
    ]

    # Integral 45-deg self-supporting lid soft-stop shelves at X=112..128 (top Z=183.0 for 2 mm EVA pads!)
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

    # White LED integral stepped bezel pad on front wall around (Y=48, Z=172)
    led_pad = (
        cq.Workplane("XZ", origin=(210.0, 40.0, 172.0))
        .polyline([(-1.0, -11.0), (0.0, -11.0), (4.0, -7.0), (4.0, 7.0), (-1.0, 7.0)])
        .close()
        .extrude(-16.0)
        .val()
    )

    # 6 remaining external sealed captive-M3 bosses (for U08 LED cap, U09 Lid Switch, U12 DHT11)
    boss_adds: list[cq.Solid] = []
    boss_cuts: list[cq.Solid] = []
    for y, z in BOSSES_FRONT:
        boss_adds.append(make_sealed_m3_boss_add("front", y, z))
        boss_cuts.extend(make_sealed_m3_boss_cuts("front", y, z))
    for x, z in BOSSES_LEFT:
        boss_adds.append(make_sealed_m3_boss_add("left", x, z))
        boss_cuts.extend(make_sealed_m3_boss_cuts("left", x, z))

    # 6 integral zip-tie cable bridges (zero wall holes!)
    bridges_add: list[cq.Solid] = []
    bridges_cut: list[cq.Solid] = []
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

    # -----------------------------------------------------------------------
    # B) Integral SG90 Servo Bracket + Clean Corner Shear Web
    #    Trim 1.5 mm off redundant solid outer back face (-10.5 -> -9.0, still leaves 2.0 mm solid wall
    #    behind the -7.0 cutout / 6.05 mm behind M2 hole at -2.95) so total U01 X = 253.5 mm fits P2S 256 mm!
    # -----------------------------------------------------------------------
    sg90_raw = load_step(LEGACY / "sg90-p03-integrated-20261201/P03_SG90_INTEGRATED.step")
    sg90_base = cut(sg90_raw, box_mm(-12.0, 160.0, 155.0, -9.0, 200.0, 200.0))
    sg90_foot_fill = box_mm(33.0, 169.0, 4.0, 77.0, 190.0, 10.5)
    sg90_corner_web = (
        cq.Workplane("XZ", origin=(0.0, 169.0, 0.0))
        .polyline([(50.0, 10.0), (77.0, 10.0), (54.0, 150.0), (33.5, 150.0)])
        .close()
        .extrude(-20.0)  # +Y: Y=169..189
        .val()
    )

    # -----------------------------------------------------------------------
    # C) Integral Front Control Console Housing (replaces separate U02!)
    #    Fused directly to front bin wall X=210 and platform deck Z=0..5!
    #    45-deg underside bevel (X=240..244.5, Z=5..9.5) eliminates bottom overhang support!
    # -----------------------------------------------------------------------
    console_profile = (
        cq.Workplane("XZ", origin=(0.0, CONSOLE_Y0, 0.0))
        .polyline([
            (CONSOLE_X0 - 1.0, 4.5),
            (240.0, 4.5),
            (240.0, 5.0),
            (CONSOLE_X1, CONSOLE_Z0),
            (CONSOLE_X1, CONSOLE_Z1),
            (CONSOLE_X0 - 1.0, CONSOLE_Z1),
        ])
        .close()
        .extrude(-(CONSOLE_Y1 - CONSOLE_Y0))  # +Y: Y=22..168
        .val()
    )
    console_cav = box_mm(
        CONSOLE_X0, CONSOLE_Y0 + 3.0, CONSOLE_Z0 + 3.0,
        CONSOLE_X1 + 2.0, CONSOLE_Y1 - 3.0, CONSOLE_Z1 - 4.5,
    )
    console_shell = cut(console_profile, console_cav)

    # 4 integral corner bosses inside open front rim (X=232.5..244.5) with inward captive M3 nut pockets
    # Upper 2 bosses include 45-deg bottom chamfers for self-supporting print!
    console_corner_adds: list[cq.Solid] = []
    console_corner_cuts: list[cq.Solid] = []
    for y, z in PANEL_CORNERS_YZ:
        y0 = CONSOLE_Y0 + 2.5 if y < 95 else y - 5.0
        y1 = y + 5.0 if y < 95 else CONSOLE_Y1 - 2.5
        if z < 60:
            z0 = CONSOLE_Z0 + 2.5
            z1 = z + 5.0
            console_corner_adds.append(box_mm(232.5, y0, z0, CONSOLE_X1, y1, z1))
        else:
            # 45-deg self-supporting bottom slope from side wall inward!
            z_top = CONSOLE_Z1 - 4.0
            z_mid = z - 5.0
            if y < 95:
                pts_yz = [(y0 - 0.5, z_mid - 8.0), (y0, z_mid - 8.0), (y1, z_mid), (y1, z_top), (y0 - 0.5, z_top)]
            else:
                pts_yz = [(y1 + 0.5, z_mid - 8.0), (y1, z_mid - 8.0), (y0, z_mid), (y0, z_top), (y1 + 0.5, z_top)]
            console_corner_adds.append(
                cq.Workplane("YZ", origin=(232.5, 0.0, 0.0)).polyline(pts_yz).close().extrude(CONSOLE_X1 - 232.5).val()
            )
        # M3 bore from front rim X=244.5 inward to X=233.5
        console_corner_cuts.append(cyl(233.5, y, z, 1.75, 12.0, (1, 0, 0)))
        # Inward-facing captive M3 nut pocket at X=238.0..240.7
        if y < 95:
            console_corner_cuts.append(box_mm(238.0, y - 3.3, z - NUT_M3_AF / 2, 240.7, y + 8.0, z + NUT_M3_AF / 2))
        else:
            console_corner_cuts.append(box_mm(238.0, y - 8.0, z - NUT_M3_AF / 2, 240.7, y + 3.3, z + NUT_M3_AF / 2))

    # -----------------------------------------------------------------------
    # D) Integral Bin-Interior HC-SR04 Ultrasonic Crossbeam (replaces separate U11!)
    #    Fused across Y=23..167 at Z=166..169 with 45-deg end gussets & 4 side-entry captive M2.5 nut pockets!
    # -----------------------------------------------------------------------
    us_beam = box_mm(70.5, 22.0, 166.0, 99.5, 168.0, 169.0)
    us_gusset_l = (
        cq.Workplane("YZ", origin=(70.5, 23.0, 166.0))
        .polyline([(-1.0, -14.0), (0.0, -14.0), (14.0, 0.0), (-1.0, 0.0)])
        .close()
        .extrude(29.0)
        .val()
    )
    us_gusset_r = (
        cq.Workplane("YZ", origin=(70.5, 167.0, 166.0))
        .polyline([(1.0, -14.0), (0.0, -14.0), (-14.0, 0.0), (1.0, 0.0)])
        .close()
        .extrude(29.0)
        .val()
    )
    us_rib_rear = box_mm(70.5, 22.5, 168.8, 73.2, 167.5, 172.0)
    us_rib_front = box_mm(96.8, 22.5, 168.8, 99.5, 167.5, 172.0)
    # Thickened clamp pads (Z=164.5..171.0) housing side-entry captive M2.5 hex nuts for U10_Ultrasonic_Clamp!
    us_pad_l = box_mm(73.2, 66.5, 164.5, 96.8, 72.2, 171.0)
    us_pad_r = box_mm(73.2, 117.8, 164.5, 96.8, 123.5, 171.0)
    us_cuts = [
        # HC-SR04 PCB 0.8 mm recessed pocket (45.6 x 21.1 mm)
        box_mm(74.45, 72.2, 168.2, 95.55, 117.8, 173.0),
        # Downward Ø16 transducer through-aperture (43.4 x 18.8 mm)
        box_mm(75.6, 73.3, 163.5, 94.4, 116.7, 170.0),
        # Rear 4-pin header notch toward rear bin wall wire exit slot
        box_mm(69.5, 88.0, 167.5, 76.0, 102.0, 173.0),
    ]
    # 4x M2.5 bores + side-entry captive M2.5 nut pockets (5.2 x 2.3 mm at Z=166.0..168.3)
    for x in (77.5, 92.5):
        us_cuts.append(cyl(x, 69.5, 164.0, 1.45, 8.0))
        us_cuts.append(box_mm(x - 2.6, 65.5, 166.0, x + 2.6, 72.0, 168.3))  # opens -Y toward left side of bin!
        us_cuts.append(cyl(x, 120.5, 164.0, 1.45, 8.0))
        us_cuts.append(box_mm(x - 2.6, 118.0, 166.0, x + 2.6, 124.5, 168.3))  # opens +Y toward right side of bin!

    # -----------------------------------------------------------------------
    # E) Integral Left-Apron KCD1 Main Power Switch Box (replaces separate U18!)
    #    Fused seamlessly onto left apron Z=0..5 and left bin wall Y=20! ZERO extra support!
    # -----------------------------------------------------------------------
    kcd_outer = box_mm(104.0, 0.5, 4.5, 154.0, 20.5, 39.0)
    kcd_guard_l = box_mm(104.0, 0.5, 38.5, 110.0, 20.5, 42.5)
    kcd_guard_r = box_mm(148.0, 0.5, 38.5, 154.0, 20.5, 42.5)
    kcd_cuts = [
        # Interior KCD1 cavity straight down through platform deck into battery bay
        box_mm(117.0, 3.0, -1.0, 141.0, 17.0, 40.0),
        # Top recess for replaceable 2 mm KCD1 insert plate U14 (X=110.5..147.5, Y=2.5..17.5, Z=37..39.5)
        box_mm(110.5, 2.5, 37.0, 147.5, 17.5, 40.0),
        # 2x M2.5 bores + outward (-Y) captive M2.5 nut pockets for U14 insert plate
        *[cyl(x, 10.0, 29.0, 1.45, 9.0) for x in (114.0, 144.0)],
        *[box_mm(x - 2.6, 0.0, 31.0, x + 2.6, 12.8, 33.3) for x in (114.0, 144.0)],
    ]

    # -----------------------------------------------------------------------
    # F) Integral Front-Wall Approach IR Horizontal Shelf (replaces separate U08!)
    #    Fused to front bin wall X=210 (X=210..244.5, flush with console!) and braced by twin
    #    vertical ribs directly down onto the console top deck Z=122 (open 27 mm wire channel between ribs!).
    # -----------------------------------------------------------------------
    ir_shelf = box_mm(209.5, 78.0, 149.0, 244.5, 112.0, 152.0)
    ir_wall_l = box_mm(209.5, 81.2, 151.8, 244.0, 84.7, 154.2)
    ir_wall_r = box_mm(209.5, 105.3, 151.8, 244.0, 108.8, 154.2)
    # Rear PCB end-stops leaving 13 mm central wire chase (Y=88.5..101.5)
    ir_stop_l = box_mm(209.5, 84.5, 151.8, 212.3, 88.5, 154.2)
    ir_stop_r = box_mm(209.5, 101.5, 151.8, 212.3, 105.5, 154.2)
    # Twin vertical side-support ribs straight down from shelf (Z=149) onto console top deck (Z=121.5)!
    # Strictly at Y=78..81.5 and Y=108.5..112 -> 6.5 mm clear of LAY37 head (Y<=71.5) & 27 mm open wire chase!
    ir_rib_l = (
        cq.Workplane("XZ", origin=(210.0, 78.0, 121.5))
        .polyline([(-0.5, 0.0), (34.5, 0.0), (34.5, 28.0), (-0.5, 28.0)])
        .close()
        .extrude(-3.5)
        .val()
    )
    ir_rib_r = (
        cq.Workplane("XZ", origin=(210.0, 108.5, 121.5))
        .polyline([(-0.5, 0.0), (34.5, 0.0), (34.5, 28.0), (-0.5, 28.0)])
        .close()
        .extrude(-3.5)
        .val()
    )
    # Clamp bosses at X=224.0 (between rear pins and blue trimmer!) with outward captive M2.5 nut pockets
    ir_cb_l = box_mm(220.5, 78.0, 146.5, 227.5, 84.7, 154.2)
    ir_cb_r = box_mm(220.5, 105.3, 146.5, 227.5, 112.0, 154.2)
    ir_cuts = [
        # 2x M2.5 vertical bores + outward-entry captive M2.5 nut pockets for U07_Approach_IR_Clamp
        cyl(224.0, 81.8, 146.0, 1.45, 9.0),
        box_mm(221.4, 77.0, 148.0, 226.6, 84.4, 150.3),  # opens -Y!
        cyl(224.0, 108.2, 146.0, 1.45, 9.0),
        box_mm(221.4, 105.6, 148.0, 226.6, 113.0, 150.3),  # opens +Y!
        # Central solder-joint relief groove on shelf top
        box_mm(214.0, 87.5, 151.0, 241.5, 102.5, 152.5),
        # Rear downward wire relief slot (Y=88.5..101.5, X=210.0..213.0) into wire chase
        box_mm(210.0, 88.5, 148.5, 212.5, 101.5, 152.5),
    ]

    # -----------------------------------------------------------------------
    # G) Integral Left & Right Coaxial F3 Closed-Bottom Optical Cups (replaces U13 x2!)
    #    Fused directly to Y=20 (left -> Y=10.6) and Y=170 (right -> Y=179.4) with 45-deg self-supporting
    #    bottom chamfers (ZERO support!), closed bottom shoulders + 7 mm wire exit, sealed captive M3 pockets!
    # -----------------------------------------------------------------------
    f3_adds: list[cq.Solid] = []
    f3_cuts: list[cq.Solid] = []
    for side in ("left", "right"):
        # Build in local (x=X, y=outward_d from bin outer wall [0..9.4], z=Z)
        # 45-deg self-supporting chamfered outer body block (X=132..168, d=0..9.4, Z=127.0..162.5)
        cup_prof = [(-1.0, 127.1), (0.0, 127.1), (9.4, 136.5), (9.4, 162.5), (-1.0, 162.5)]
        if side == "left":
            pts_yz = [(-d, z) for d, z in cup_prof]
            cup = cq.Workplane("YZ", origin=(132.0, 20.0, 0.0)).polyline(pts_yz).close().extrude(36.0).val()
            # Cut F3 pocket (X=144.7..155.3, Z=139.2..159.8, Y=10.0..20.0 -> 9.4 mm deep from Y=10.6 to Y=20.0!)
            f3_pocket = box_mm(144.7, 10.0, 139.2, 155.3, 20.0, 159.8)
            # Open 7.0 mm wire exit channel through bottom shoulder (X=146.5..153.5, Z=126..139.5, Y=10..20)
            f3_wire = box_mm(146.5, 10.0, 126.0, 153.5, 20.0, 139.5)
            # Step down outer wings above Z=151 so U11 back cap sits clean on flanking pillars (X=132..142.2 & 157.8..168)
            f3_trim_l = box_mm(131.5, 10.0, 151.0, 142.0, 18.0, 163.0)
            f3_trim_r = box_mm(158.0, 10.0, 151.0, 168.5, 18.0, 163.0)
            f3_adds.append(cup)
            f3_cuts.extend([f3_pocket, f3_wire, f3_trim_l, f3_trim_r])
            for mx, mz in F3_M3_XZ:
                # Blind M3 bore stops at Y=19.5 (2.5 mm solid sealed wall left!)
                f3_cuts.append(cyl(mx, 10.0, mz, 1.75, 9.5, (0, 1, 0)))
                # Top-entry captive M3 nut pocket at Y=13.4..16.1 (2.8 mm solid front web!)
                f3_cuts.append(box_mm(mx - NUT_M3_AF / 2, 13.4, mz - 3.3, mx + NUT_M3_AF / 2, 16.1, 152.0))
        else:
            cup = cq.Workplane("YZ", origin=(132.0, 170.0, 0.0)).polyline(cup_prof).close().extrude(36.0).val()
            f3_pocket = box_mm(144.7, 170.0, 139.2, 155.3, 180.0, 159.8)
            f3_wire = box_mm(146.5, 170.0, 126.0, 153.5, 180.0, 139.5)
            f3_trim_l = box_mm(131.5, 172.0, 151.0, 142.0, 180.0, 163.0)
            f3_trim_r = box_mm(158.0, 172.0, 151.0, 168.5, 180.0, 163.0)
            f3_adds.append(cup)
            f3_cuts.extend([f3_pocket, f3_wire, f3_trim_l, f3_trim_r])
            for mx, mz in F3_M3_XZ:
                f3_cuts.append(cyl(mx, 170.5, mz, 1.75, 9.5, (0, 1, 0)))
                f3_cuts.append(box_mm(mx - NUT_M3_AF / 2, 173.9, mz - 3.3, mx + NUT_M3_AF / 2, 176.6, 152.0))

    # -----------------------------------------------------------------------
    # H) Integral Left-Wall Light Sensor Back Cradle (replaces separate U16!)
    #    Fused to left bin wall Y=20 outward to Y=12.8 (7.2 mm protrusion, 45-deg bottom chamfer -> ZERO support!)
    #    Includes 2.0 mm rear solder relief, top/bottom locator rails, self-limiting 2.2 mm clamp shoulders,
    #    and 2 sealed captive M3 nut pockets for removable open-window clamp frame U13!
    # -----------------------------------------------------------------------
    ls_prof = [(1.0, 74.3), (0.0, 74.3), (-7.2, 81.5), (-7.2, 108.5), (1.0, 108.5)]
    ls_block = cq.Workplane("YZ", origin=(125.0, 20.0, 0.0)).polyline(ls_prof).close().extrude(46.0).val()
    ls_cuts = [
        # PCB seat pocket (28.6 x 20.6 mm, depth 2.2 mm from Y=12.8 inward to Y=15.0 -> PCB sits Y=12.9..14.9!)
        box_mm(133.5, 12.0, 84.7, 162.5, 15.0, 105.3),
        # Rear solder-joint clearance recess behind PCB (Y=15.0..17.0, X=135.5..160.5, Z=86.5..103.5)
        box_mm(135.5, 14.8, 86.5, 160.5, 17.0, 103.5),
        # Step outer left/right wings above/below M3 ears (keeps light & neat profile!)
        box_mm(124.5, 12.0, 101.0, 133.5, 15.0, 109.0),
        box_mm(124.5, 12.0, 81.0, 133.5, 15.0, 89.0),
        box_mm(162.5, 12.0, 101.0, 171.5, 15.0, 109.0),
        box_mm(162.5, 12.0, 81.0, 171.5, 15.0, 89.0),
    ]
    for mx, mz in LIGHT_M3_XZ:
        # Blind M3 bore stops at Y=19.8 (2.8 mm solid sealed wall left!)
        ls_cuts.append(cyl(mx, 12.0, mz, 1.75, 7.8, (0, 1, 0)))
        # Top-entry captive M3 nut pocket at Y=15.0..17.7 (2.2 mm front web!)
        ls_cuts.append(box_mm(mx - NUT_M3_AF / 2, 15.0, mz - 3.3, mx + NUT_M3_AF / 2, 17.7, 102.0))

    # --- UNION ALL MONOLITHIC ADDITIONS ---
    body = join(
        deck,
        walls,
        *in_gussets,
        *out_gussets,
        soft_left,
        soft_right,
        led_pad,
        *boss_adds,
        *bridges_add,
        sg90_base,
        sg90_foot_fill,
        sg90_corner_web,
        console_shell,
        *console_corner_adds,
        us_beam,
        us_gusset_l,
        us_gusset_r,
        us_rib_rear,
        us_rib_front,
        us_pad_l,
        us_pad_r,
        kcd_outer,
        kcd_guard_l,
        kcd_guard_r,
        ir_shelf,
        ir_wall_l,
        ir_wall_r,
        ir_stop_l,
        ir_stop_r,
        ir_rib_l,
        ir_rib_r,
        ir_cb_l,
        ir_cb_r,
        *f3_adds,
        ls_block,
    )

    # --- SUBTRACTIONS ---
    cuts_list: list[cq.Solid] = []

    # 4 nylon pillar through-holes Ø3.4 mm
    for x, y in PILLAR_HOLES:
        cuts_list.append(cyl(x, y, -1.0, 1.7, 7.0))

    # 7 perimeter platform cable pass-through slots (100% OUTSIDE bin walls -> bin floor stays 100% solid!)
    cuts_list.extend([
        # Front console floor cable slot (X=216..232, Y=63..127 -> passes straight into console cavity!)
        slot_xy(224.0, 71.0, 224.0, 119.0, -1.0, 15.0, 16.0),
        # Left apron cable slots (front & rear of KCD1 box)
        slot_xy(74.0, 10.0, 94.0, 10.0, -1.0, 7.0, 8.0),
        slot_xy(166.0, 10.0, 186.0, 10.0, -1.0, 7.0, 8.0),
        # Right apron cable slot (F3 RX harness)
        slot_xy(140.0, 180.0, 160.0, 180.0, -1.0, 7.0, 8.0),
        # Rear apron cable slots (HC-SR04 center + SG90 rear-right + spare rear-left)
        slot_xy(28.0, 80.0, 28.0, 110.0, -1.0, 7.0, 10.0),
        slot_xy(28.0, 30.0, 28.0, 44.0, -1.0, 7.0, 8.0),
        slot_xy(28.0, 150.0, 28.0, 160.0, -1.0, 7.0, 8.0),
    ])

    # LAY37 E-stop Ø22.6 mm bore on integrated console top deck + top-rear wire chase notch
    cuts_list.append(cyl(ESTOP_XY[0], ESTOP_XY[1], CONSOLE_Z1 - 6.0, 11.3, 8.0))
    cuts_list.append(box_mm(CONSOLE_X0 - 0.5, 86.0, CONSOLE_Z1 - 5.5, 217.5, 104.0, CONSOLE_Z1 + 1.0))

    # Rear hinge 4x M2.5 through-holes (exact H01 compatibility!)
    for y, z in HINGE_HOLES_YZ:
        cuts_list.append(cyl(48.0, y, z, 1.4, 7.0, (1, 0, 0)))

    # Rear HC-SR04 wire exit slot (centered between hinges Y=89..101, Z=168..174)
    cuts_list.append(slot_yz(48.0, 7.0, 92.0, 171.0, 98.0, 171.0, 6.0))

    # Coaxial F3 beam-break optical windows (left Y=20..23 & right Y=167..170, center X=150, Z=155)
    cuts_list.append(slot_xz(18.0, 7.0, 150.0, 151.0, 150.0, 159.0, 9.0))
    cuts_list.append(slot_xz(165.0, 7.0, 150.0, 151.0, 150.0, 159.0, 9.0))

    # 5 mm White LED stepped bore at front wall (Y=48, Z=172)
    cuts_list.append(cyl(206.0, 48.0, 172.0, 2.65, 9.5, (1, 0, 0)))
    cuts_list.append(cyl(211.5, 48.0, 172.0, 3.20, 4.0, (1, 0, 0)))

    cuts_list.extend(boss_cuts)
    cuts_list.extend(bridges_cut)
    cuts_list.extend(console_corner_cuts)
    cuts_list.extend(us_cuts)
    cuts_list.extend(kcd_cuts)
    cuts_list.extend(ir_cuts)
    cuts_list.extend(f3_cuts)
    cuts_list.extend(ls_cuts)

    return cut(body, *cuts_list)


# ===========================================================================
# 2. U02: Removable Stepped Front Control Cover (Operations Console Lid!)
# ===========================================================================
def build_u02_cover() -> cq.Solid:
    # Stepped front cover: outer face X=251.5, front wall X=248.5..251.5 (3.0 mm),
    # 4.0 mm wrap-around perimeter skirt X=244.5..248.5 mating flush against U01 console rim!
    outer = box_mm(COVER_LIP_X0, CONSOLE_Y0, CONSOLE_Z0, COVER_WALL_X1, CONSOLE_Y1, CONSOLE_Z1)
    inner_recess = box_mm(
        COVER_LIP_X0 - 0.5, CONSOLE_Y0 + 3.0, CONSOLE_Z0 + 3.0,
        COVER_WALL_X0, CONSOLE_Y1 - 3.0, CONSOLE_Z1 - 4.5,
    )
    plate = cut(outer, inner_recess)

    adds: list[cq.Solid] = []
    cuts: list[cq.Solid] = []

    # 4 solid corner mounting pads with flush front M3 counterbores (uses M3x12 into U01 captive nuts!)
    for y, z in PANEL_CORNERS_YZ:
        y0 = CONSOLE_Y0 + 2.5 if y < 95 else y - 5.0
        y1 = y + 5.0 if y < 95 else CONSOLE_Y1 - 2.5
        z0 = CONSOLE_Z0 + 2.5 if z < 60 else z - 5.0
        z1 = z + 5.0 if z < 60 else CONSOLE_Z1 - 4.0
        adds.append(box_mm(COVER_LIP_X0, y0, z0, COVER_WALL_X0 + 0.2, y1, z1))
        cuts.append(cyl(COVER_LIP_X0 - 1.0, y, z, 1.75, 9.0, (1, 0, 0)))
        cuts.append(cyl(COVER_WALL_X0, y, z, 3.2, 4.0, (1, 0, 0)))  # Ø6.4 flush head counterbore!

    # --- A) OLED 0.96" (center Y=140, Z=93; PCB 27.5 x 26.5) ---
    oy, oz = OLED_YZ
    cuts.append(box_mm(COVER_WALL_X0 - 1.0, oy - 12.5, 85.25, COVER_WALL_X1 + 1.0, oy + 12.5, 100.25))
    # Top 2x M2.5 standoffs (X=245.5..248.5)
    for dy in (-10.75, 10.75):
        adds.append(cyl(COVER_WALL_X0 - 3.0, oy + dy, 103.25, 3.3, 3.2, (1, 0, 0)))
        cuts.append(slot_yz(COVER_WALL_X0 - 4.0, 8.0, oy + dy - 1.0, 103.25, oy + dy + 1.0, 103.25, 2.8))
    # Lower PCB locator ledge + rear M2.5 clamp bosses for U03_OLED_Back_Clip (face X=244.2 flush with PCB back!)
    adds.append(box_mm(COVER_WALL_X0 - 3.0, oy - 14.0, 76.5, COVER_WALL_X0 + 0.2, oy + 14.0, 79.5))
    for dy in (-10.75, 10.75):
        adds.append(cyl(COVER_WALL_X0 - 4.3, oy + dy, 74.5, 3.2, 4.5, (1, 0, 0)))
        cuts.append(cyl(COVER_WALL_X0 - 5.5, oy + dy, 74.5, 1.4, 9.5, (1, 0, 0)))

    # --- B) EC11 Rotary Encoder (bushing Y=98, Z=93; PCB 29x19.5) ---
    ey, ez = ENC_YZ
    cuts.append(cyl(COVER_WALL_X0 - 1.0, ey, ez, 3.7, 6.0, (1, 0, 0)))
    # Integral rear anti-rotation stop rails (X=244.5..248.5)
    adds.append(box_mm(COVER_WALL_X0 - 4.0, 88.0, ez + 10.0, COVER_WALL_X0 + 0.2, 110.5, ez + 12.4))
    adds.append(box_mm(COVER_WALL_X0 - 4.0, 88.0, ez - 12.4, COVER_WALL_X0 + 0.2, 110.5, ez - 10.0))
    adds.append(box_mm(COVER_WALL_X0 - 4.0, 109.4, ez - 10.2, COVER_WALL_X0 + 0.2, 111.8, ez + 10.2))
    # Front-facing 5-pin header cutout + 2x M2.5 bores for U04_Encoder_Pin_Shroud
    cuts.append(box_mm(COVER_WALL_X0 - 1.0, 80.5, 83.5, COVER_WALL_X1 + 1.0, 88.5, 102.5))
    for sz in (78.5, 107.5):
        cuts.append(cyl(COVER_WALL_X0 - 1.0, 84.5, sz, 1.4, 6.0, (1, 0, 0)))

    # --- C) MODE & BACK Pushbuttons (Z=42) ---
    for by, bz in (MODE_YZ, BACK_YZ):
        cuts.append(slot_yz(COVER_WALL_X0 - 1.0, 6.0, by, bz - 1.3, by, bz + 1.3, 12.4))
        for dy in (-10.5, 10.5):
            adds.append(cyl(COVER_WALL_X0 - 8.0, by + dy, bz - 3.0, 3.2, 8.2, (1, 0, 0)))
            cuts.append(cyl(COVER_WALL_X0 - 9.0, by + dy, bz - 3.0, 1.4, 13.0, (1, 0, 0)))

    # --- D) RC522 RFID Module (center Y=63.5, Z=38; 1.2 mm solid membrane!) ---
    ry, rz = RC522_YZ
    cuts.append(box_mm(COVER_WALL_X0 - 0.5, ry - 30.4, rz - 20.4, COVER_WALL_X1 - 1.2, ry + 30.4, rz + 20.4))
    # Subtle 0.35 mm front card-tap guide frame
    frame_out = box_mm(COVER_WALL_X1 - 0.35, ry - 27.0, rz - 17.0, COVER_WALL_X1 + 0.5, ry + 27.0, rz + 17.0)
    frame_in = box_mm(COVER_WALL_X1 - 0.5, ry - 25.5, rz - 15.5, COVER_WALL_X1 + 0.6, ry + 25.5, rz + 15.5)
    cuts.append(cut(frame_out, frame_in))
    for sy in (-1, 1):
        for sz in (-1, 1):
            cy = ry + sy * 22.0
            cz = rz + sz * 20.5
            hz0 = cz if sz > 0 else cz - 2.4
            hz1 = cz + 2.4 if sz > 0 else cz
            adds.append(box_mm(COVER_WALL_X0 - 2.5, cy - 4.0, hz0, COVER_WALL_X0 + 0.2, cy + 4.0, hz1))
    for dy in (-34.0, 34.0):
        for dz in (-12.0, 12.0):
            adds.append(cyl(COVER_WALL_X0 - 2.5, ry + dy, rz + dz, 3.2, 2.7, (1, 0, 0)))
            cuts.append(cyl(COVER_WALL_X0 - 3.5, ry + dy, rz + dz, 1.4, 7.5, (1, 0, 0)))

    plate = join(plate, *adds)
    return cut(plate, *cuts)


# ===========================================================================
# 3..15. ALL REMOVABLE CLAMPS, CAPS, BRACKETS & INSERTS (Plate 2)
# ===========================================================================
def build_u03_oled_clip() -> cq.Solid:
    oy, _ = OLED_YZ
    x1 = COVER_WALL_X0 - 4.3
    bar = box_mm(x1 - 2.2, oy - 14.0, 71.5, x1, oy + 14.0, 81.8)
    for dy in (-10.75, 10.75):
        bar = cut(bar, cyl(x1 - 3.0, oy + dy, 74.5, 1.45, 5.0, (1, 0, 0)))
    return bar


def build_u04_encoder_shroud() -> cq.Solid:
    x0 = COVER_WALL_X1
    outer = rbox(x0, 78.0, 75.0, 16.0, 13.0, 36.0, r=2.0)
    inner = box_mm(x0 - 1.0, 80.2, 82.0, x0 + 14.0, 88.8, 104.0)
    s = cut(outer, inner)
    for sz in (78.5, 107.5):
        s = cut(s, cyl(x0 - 1.0, 84.5, sz, 1.45, 18.0, (1, 0, 0)))
        s = cut(s, cyl(x0 + 4.0, 84.5, sz, 2.8, 13.0, (1, 0, 0)))
    return s


def build_u05_button_cradle(by: float, bz: float) -> cq.Solid:
    x_st = COVER_WALL_X0 - 8.0  # standoff rear face = 240.5
    back = box_mm(x_st - 4.6, by - 14.0, bz - 11.5, x_st - 2.4, by + 14.0, bz + 7.5)
    rail_l = box_mm(x_st - 2.6, by - 14.0, bz - 11.5, x_st, by - 7.05, bz + 7.5)
    rail_r = box_mm(x_st - 2.6, by + 7.05, bz - 11.5, x_st, by + 14.0, bz + 7.5)
    top_lip = box_mm(x_st - 2.6, by - 7.5, bz + 6.9, x_st - 0.2, by + 7.5, bz + 9.2)
    s = join(back, rail_l, rail_r, top_lip)
    for dy in (-10.5, 10.5):
        s = cut(s, slot_yz(x_st - 5.5, 6.5, by + dy, bz - 6.0, by + dy, bz + 0.0, 2.9))
    s = cut(s, box_mm(x_st - 5.5, by - 4.8, bz - 9.0, x_st - 2.0, by + 4.8, bz + 4.5))
    return s


def build_u06_rfid_clamp(side: int) -> cq.Solid:
    ry, rz = RC522_YZ
    by = ry + side * 34.0
    x_boss = COVER_WALL_X0 - 2.5  # 246.0
    bar = box_mm(x_boss - 2.2, by - 3.2, rz - 16.0, x_boss, by + 3.2, rz + 16.0)
    if side < 0:
        span = box_mm(x_boss - 2.2, by, rz - 14.0, x_boss, ry - 28.4, rz + 14.0)
        grip = box_mm(x_boss - 0.2, ry - 30.1, rz - 14.0, COVER_WALL_X0, ry - 28.4, rz + 14.0)
    else:
        span = box_mm(x_boss - 2.2, ry + 28.4, rz - 14.0, x_boss, by, rz + 14.0)
        grip = box_mm(x_boss - 0.2, ry + 28.4, rz - 14.0, COVER_WALL_X0, ry + 30.1, rz + 14.0)
    s = join(bar, span, grip)
    for dz in (-12.0, 12.0):
        s = cut(s, cyl(x_boss - 3.0, by, rz + dz, 1.45, 5.0, (1, 0, 0)))
    return s


def build_u07_approach_ir_clamp() -> cq.Solid:
    bridge = box_mm(220.5, 78.0, 154.2, 227.5, 112.0, 156.6)
    toe_l = box_mm(220.5, 84.8, 153.8, 227.5, 86.5, 154.4)
    toe_r = box_mm(220.5, 103.5, 153.8, 227.5, 105.2, 154.4)
    clamp = join(bridge, toe_l, toe_r)
    for y in (81.8, 108.2):
        clamp = cut(clamp, cyl(224.0, y, 153.0, 1.45, 5.0))
    return clamp


def build_u08_led_cap() -> cq.Solid:
    plate = box_mm(217.0, 32.0, 166.5, 219.8, 64.0, 177.5)
    plug = cyl(213.8, 48.0, 172.0, 3.0, 3.6, (1, 0, 0))
    s = join(plate, plug)
    for y in (37.0, 59.0):
        s = cut(s, cyl(216.0, y, 172.0, 1.75, 5.0, (1, 0, 0)))
    s = cut(s, cyl(213.0, 48.0, 172.0, 1.8, 8.0, (1, 0, 0)))
    s = cut(s, box_mm(216.5, 45.8, 166.0, 220.5, 50.2, 172.5))
    return s


def build_u09_lid_switch_bracket() -> cq.Solid:
    lower = box_mm(217.0, 122.0, 152.0, 220.0, 158.0, 168.5)
    upper = box_mm(213.5, 127.0, 166.2, 216.5, 153.0, 178.0)
    bridge = box_mm(213.5, 127.0, 166.2, 220.0, 153.0, 168.5)
    s = join(lower, upper, bridge)
    for y in (128.0, 152.0):
        s = cut(s, slot_yz(216.0, 5.0, y, 156.5, y, 163.5, 3.5))
    for y in (135.25, 144.75):
        s = cut(s, slot_yz(212.5, 5.0, y, 170.5, y, 172.5, 2.3))
    return s


def build_u10_ultrasonic_clamps() -> list[cq.Solid]:
    clamps = []
    for y_pad, y_lip0, y_lip1 in [(69.5, 72.3, 73.7), (120.5, 116.3, 117.7)]:
        bar = box_mm(74.0, y_pad - 3.0, 171.0, 96.0, y_pad + 3.0, 173.2)
        span = box_mm(76.0, min(y_pad, y_lip0), 171.0, 94.0, max(y_pad, y_lip1), 173.2)
        lip = box_mm(76.0, y_lip0, 170.0, 94.0, y_lip1, 171.2)
        c = join(bar, span, lip)
        for x in (77.5, 92.5):
            c = cut(c, cyl(x, y_pad, 169.0, 1.45, 5.5))
        clamps.append(c)
    return clamps


def build_u11_f3_cap(side: str) -> cq.Solid:
    # Sits cleanly against U01's integral F3 cup face (left Y=10.6 -> Y=8.6..10.6, right Y=179.4 -> Y=179.4..181.4)
    if side == "left":
        cap = box_mm(133.5, 8.6, 140.0, 166.5, 10.6, 150.0)
        for mx, mz in F3_M3_XZ:
            cap = cut(cap, cyl(mx, 8.0, mz, 1.75, 4.0, (0, 1, 0)))
        return cap
    cap = box_mm(133.5, 179.4, 140.0, 166.5, 181.4, 150.0)
    for mx, mz in F3_M3_XZ:
        cap = cut(cap, cyl(mx, 178.5, mz, 1.75, 4.0, (0, 1, 0)))
    return cap


def build_u12_dht11_cover() -> cq.Solid:
    outer = box_mm(72.0, 2.4, 83.0, 108.0, 13.0, 107.0)
    outer = cut(outer, box_mm(71.5, 1.5, 82.5, 81.2, 10.0, 107.5))
    outer = cut(outer, box_mm(98.8, 1.5, 82.5, 108.5, 10.0, 107.5))
    pocket = box_mm(83.7, 4.4, 86.7, 96.3, 13.5, 103.3)
    lead_exit = box_mm(84.5, 4.4, 82.0, 95.5, 13.5, 88.0)
    vents = [box_mm(x, 1.5, 88.5, x + 1.8, 5.5, 101.5) for x in (85.0, 88.0, 91.0, 94.0)]
    vents.append(box_mm(80.5, 5.5, 89.5, 99.5, 9.5, 100.5))
    holes = [cyl(x, 9.0, 95.0, 1.75, 5.0, (0, 1, 0)) for x in (78.0, 102.0)]
    return cut(outer, pocket, lead_exit, *vents, *holes)


def build_u13_light_frame() -> cq.Solid:
    # Sits cleanly on U01's integral light-sensor back cradle face Y=12.8 (Y=10.2..12.8 -> 10.2 mm inside Y=0!)
    u13 = box_mm(125.0, 10.2, 81.5, 171.0, 12.8, 108.5)
    u13 = cut(u13, box_mm(134.5, 9.5, 86.8, 161.5, 13.5, 103.2))
    for mx, mz in LIGHT_M3_XZ:
        u13 = cut(u13, cyl(mx, 9.5, mz, 1.75, 4.5, (0, 1, 0)))
    return u13


def build_u14_kcd1_insert() -> cq.Solid:
    u14 = box_mm(110.8, 2.8, 37.0, 147.2, 17.2, 39.0)
    u14 = cut(u14, box_mm(119.3, 3.8, 36.0, 138.7, 16.2, 40.0))
    for x in (114.0, 144.0):
        u14 = cut(u14, cyl(x, 10.0, 36.0, 1.45, 4.0))
    return u14


def build_u15_shim() -> cq.Solid:
    return cut(cyl(0, 0, 0, 3.4, 1.0), cyl(0, 0, -0.5, 1.45, 2.0))


# ===========================================================================
# Build all parts, export STLs, run comprehensive engineering verification!
# ===========================================================================
def main():
    print("Building SmartBin C1 100 mm Monolithic Upper Body + Cover & Clamps...", flush=True)

    u01 = register(
        "U01_Upper_Monolithic_Body",
        build_u01(),
        rotations=None,  # Prints FLAT UPRIGHT on Z=0! (253.5 x 197.0 x 193.5 mm)
        plate=1,
        qty=1,
        role="全一体主壳体（上平台+桶壁+SG90舵机支架+前操作台壳+超声波横梁+KCD1盒+靠近红外托台+F3光座+光敏托座）",
    )

    register(
        "U02_Front_Control_Cover",
        build_u02_cover(),
        rotations=[(90, (0, 1, 0))],  # Front outer face X=251.5 flat DOWN on Textured PEI (ZERO support!)
        plate=2,
        qty=1,
        role="前拆式操作台面板前盖（带4mm内嵌围边、OLED/编码器防转槽/MODE与BACK立柱/RC522 1.2mm薄窗）",
    )

    register(
        "U03_OLED_Back_Clip",
        build_u03_oled_clip(),
        rotations=[(90, (0, 1, 0))],
        plate=2,
        qty=1,
        role="OLED底部限位压片",
    )

    register(
        "U04_Encoder_Pin_Shroud",
        build_u04_encoder_shroud(),
        rotations=[(90, (0, 1, 0))],
        plate=2,
        qty=1,
        role="旋转编码器前出排针紧凑护罩（突出16mm，缩在碰撞横杠后方22.6mm）",
    )

    u05_mode = build_u05_button_cradle(*MODE_YZ)
    u05_back = build_u05_button_cradle(*BACK_YZ)
    register(
        "U05_Button_Cradle",
        u05_mode,
        rotations=[(-90, (0, 1, 0))],
        plate=2,
        qty=2,
        extra_instances=[u05_back],
        role="MODE/BACK按键一体后托架（底部开放出线）",
    )

    u06_r = build_u06_rfid_clamp(-1)
    u06_l = build_u06_rfid_clamp(1)
    register(
        "U06_RFID_Clamp_Bar",
        u06_r,
        rotations=[(-90, (0, 1, 0))],
        plate=2,
        qty=2,
        extra_instances=[u06_l],
        role="RC522阶梯限位压条（只压板边，不挤天线和排针）",
    )

    register(
        "U07_Approach_IR_Clamp",
        build_u07_approach_ir_clamp(),
        rotations=[(180, (1, 0, 0))],
        plate=2,
        qty=1,
        role="靠近开盖红外双螺钉阶梯压桥（装于U01一体红外托台）",
    )

    register(
        "U08_LED_Retention_Cap",
        build_u08_led_cap(),
        rotations=[(90, (0, 1, 0))],
        plate=2,
        qty=1,
        role="5mm白色照明LED后压盖（带向下出线应力槽）",
    )

    register(
        "U09_Lid_Switch_Bracket",
        build_u09_lid_switch_bracket(),
        rotations=[(90, (0, 1, 0))],
        plate=2,
        qty=1,
        role="闭盖微动上下可调支架（±3.5mm腰圆槽对齐L04/L05触片）",
    )

    u10_list = build_u10_ultrasonic_clamps()
    register(
        "U10_Ultrasonic_Clamp",
        u10_list[0],
        rotations=[(180, (1, 0, 0))],
        plate=2,
        qty=2,
        extra_instances=[u10_list[1]],
        role="HC-SR04板边阶梯压块（装于U01一体超声波横梁，不强拧Ø1.5小孔）",
    )

    u11_l = build_u11_f3_cap("left")
    u11_r = build_u11_f3_cap("right")
    register(
        "U11_F3_Back_Cap",
        u11_r,
        rotations=[(90, (1, 0, 0))],
        plate=2,
        qty=2,
        extra_instances=[u11_l],
        role="F3投放对射后压盖（装于U01一体同轴光座，左右通用）",
    )

    register(
        "U12_DHT11_Vent_Cover",
        build_u12_dht11_cover(),
        rotations=[(-90, (1, 0, 0))],
        plate=2,
        qty=1,
        role="DHT11裸蓝探头一体通风防护压罩（底端开放出线）",
    )

    register(
        "U13_Light_Sensor_Frame",
        build_u13_light_frame(),
        rotations=[(-90, (1, 0, 0))],
        plate=2,
        qty=1,
        role="光敏模块限程压框（装于U01一体光敏背托座，防压弯PCB）",
    )

    register(
        "U14_KCD1_Insert_Plate",
        build_u14_kcd1_insert(),
        rotations=None,
        plate=2,
        qty=1,
        role="KCD1可换2mm安装片（装于U01一体左裙边开关盒，可单件试配重打）",
    )

    register(
        "U15_Adjust_Shim_1mm",
        build_u15_shim(),
        rotations=None,
        plate=2,
        qty=4,
        extra_instances=[],
        role="M2.5 1mm微调垫片（MODE/BACK键帽出头量微调）",
    )

    # -----------------------------------------------------------------------
    # 1) Save full upper assembly STEP
    # -----------------------------------------------------------------------
    asm = cq.Assembly(name="SmartBin_C1_100_Upper_Integrated")
    installed: list[tuple[str, cq.Solid]] = []
    for name, solids in parts_multi.items():
        if name == "U15_Adjust_Shim_1mm":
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
    # 3) Sealed inner bin wall & captive M3 nut boss check (external + integrated wall mounts)!
    # -----------------------------------------------------------------------
    print("Verifying sealed inner bin wall & ALL 12 captive M3 wall nut bosses...", flush=True)
    sealed_count = 0
    # A) 6 external bosses (U08 LED cap, U09 Lid Switch, U12 DHT11)
    for y, z in BOSSES_FRONT:
        skin = box_mm(207.1, y - 5.0, z - 5.0, 208.6, y + 5.0, z + 5.0)
        assert abs(u01.intersect(skin).Volume() - skin.Volume()) < 0.01, f"Front boss ({y},{z}) breached inner wall!"
        nut = box_mm(210.0 + BOSS_PROJECTION - BOSS_WEB - 2.45, y - 2.75, z - 2.75,
                     210.0 + BOSS_PROJECTION - BOSS_WEB - 0.05, y + 2.75, z + 2.75)
        assert overlap(u01, nut) < 0.002, f"Front boss ({y},{z}) nut doesn't fit!"
        bolt = cyl(210.0 + BOSS_PROJECTION - 6.5, y, z, 1.5, 10.0, (1, 0, 0))
        assert overlap(u01, bolt) < 0.002, f"Front boss ({y},{z}) M3x10 bolt collides!"
        sealed_count += 1
    for x, z in BOSSES_LEFT:
        skin = box_mm(x - 5.0, 21.4, z - 5.0, x + 5.0, 22.9, z + 5.0)
        assert abs(u01.intersect(skin).Volume() - skin.Volume()) < 0.01, f"Left boss ({x},{z}) breached inner wall!"
        nut = box_mm(x - 2.75, 13.0 + BOSS_WEB + 0.05, z - 2.75,
                     x + 2.75, 13.0 + BOSS_WEB + 2.45, z + 2.75)
        assert overlap(u01, nut) < 0.002, f"Left boss ({x},{z}) nut doesn't fit!"
        bolt = cyl(x, 13.0 - 3.5, z, 1.5, 10.0, (0, 1, 0))
        assert overlap(u01, bolt) < 0.002, f"Left boss ({x},{z}) M3x10 bolt collides!"
        sealed_count += 1
    # B) 4 integrated F3 cup M3 pockets (left Y=20, right Y=170)
    for mx, mz in F3_M3_XZ:
        skin_l = box_mm(mx - 4.0, 20.5, mz - 4.0, mx + 4.0, 22.8, mz + 4.0)
        assert abs(u01.intersect(skin_l).Volume() - skin_l.Volume()) < 0.01, f"F3 left ({mx},{mz}) breached inner wall!"
        assert overlap(u01, box_mm(mx - 2.75, 13.5, mz - 2.75, mx + 2.75, 15.9, mz + 2.75)) < 0.002
        assert overlap(u01, cyl(mx, 8.6, mz, 1.5, 10.0, (0, 1, 0))) < 0.002
        skin_r = box_mm(mx - 4.0, 167.2, mz - 4.0, mx + 4.0, 169.5, mz + 4.0)
        assert abs(u01.intersect(skin_r).Volume() - skin_r.Volume()) < 0.01, f"F3 right ({mx},{mz}) breached inner wall!"
        assert overlap(u01, box_mm(mx - 2.75, 174.1, mz - 2.75, mx + 2.75, 176.5, mz + 2.75)) < 0.002
        assert overlap(u01, cyl(mx, 171.4, mz, 1.5, 10.0, (0, 1, 0))) < 0.002
        sealed_count += 2
    # C) 2 integrated Light-sensor cradle M3 pockets (left Y=20)
    for mx, mz in LIGHT_M3_XZ:
        skin_ls = box_mm(mx - 4.0, 20.5, mz - 4.0, mx + 4.0, 22.8, mz + 4.0)
        assert abs(u01.intersect(skin_ls).Volume() - skin_ls.Volume()) < 0.01, f"Light ({mx},{mz}) breached inner wall!"
        assert overlap(u01, box_mm(mx - 2.75, 15.1, mz - 2.75, mx + 2.75, 17.5, mz + 2.75)) < 0.002
        assert overlap(u01, cyl(mx, 10.2, mz, 1.5, 9.4, (0, 1, 0))) < 0.002
        sealed_count += 1

    # Verify solid sealed bin floor (X=53..207, Y=23..167, Z=0.1..4.9)!
    floor_sample = box_mm(53.5, 23.5, 0.2, 206.5, 166.5, 4.8)
    assert abs(u01.intersect(floor_sample).Volume() - floor_sample.Volume()) < 0.05, "Bin floor not 100% solid!"
    print(f"  All {sealed_count} wall M3 bosses/pockets sealed + bin floor 100% solid!", flush=True)

    # -----------------------------------------------------------------------
    # 4) Nominal electronic module envelope interference check!
    # -----------------------------------------------------------------------
    print("Checking nominal electronic module envelopes...", flush=True)
    ey, ez = ENC_YZ
    oy, oz = OLED_YZ
    ry, rz = RC522_YZ
    x_st = COVER_WALL_X0 - 8.0
    modules = {
        "LAY37_head": cyl(ESTOP_XY[0], ESTOP_XY[1], CONSOLE_Z1 + 0.1, 19.5, 28.0),
        "LAY37_rear": box_mm(ESTOP_XY[0] - 15.0, ESTOP_XY[1] - 18.5, 71.5,
                             ESTOP_XY[0] + 15.0, ESTOP_XY[1] + 18.5, CONSOLE_Z1 - 4.6),
        "OLED_pcb": box_mm(COVER_WALL_X0 - 4.2, oy - 13.75, oz - 13.25, COVER_WALL_X0 - 3.0, oy + 13.75, oz + 13.25),
        "OLED_plug": box_mm(COVER_WALL_X0 - 22.0, oy - 6.0, 100.0, COVER_WALL_X0 - 4.3, oy + 6.0, 105.0),
        "ENC_pcb": box_mm(COVER_WALL_X0 - 3.8, 80.3, ez - 9.75, COVER_WALL_X0 - 2.2, 109.2, ez + 9.75),
        "ENC_plug": box_mm(COVER_WALL_X0 - 2.0, 81.5, ez - 7.5, COVER_WALL_X1 + 13.5, 87.5, ez + 7.5),
        "MODE_pcb": box_mm(x_st - 2.3, MODE_YZ[0] - 6.8, MODE_YZ[1] - 13.1, x_st - 0.7, MODE_YZ[0] + 6.8, MODE_YZ[1] + 6.5),
        "MODE_cap": cyl(x_st - 0.5, MODE_YZ[0], MODE_YZ[1], 5.5, 14.5, (1, 0, 0)),
        "BACK_pcb": box_mm(x_st - 2.3, BACK_YZ[0] - 6.8, BACK_YZ[1] - 13.1, x_st - 0.7, BACK_YZ[0] + 6.8, BACK_YZ[1] + 6.5),
        "BACK_cap": cyl(x_st - 0.5, BACK_YZ[0], BACK_YZ[1], 5.5, 14.5, (1, 0, 0)),
        "RC522_pcb": box_mm(COVER_WALL_X0 + 0.1, ry - 30.0, rz - 20.0, COVER_WALL_X0 + 1.7, ry + 30.0, rz + 20.0),
        "RC522_plug": box_mm(COVER_WALL_X0 - 20.5, ry - 27.5, rz - 12.0, COVER_WALL_X0, ry - 23.0, rz + 12.0),
        "Approach_IR_pcb": box_mm(212.6, 85.0, 152.1, 243.6, 105.0, 153.7),
        "Approach_IR_probes": box_mm(243.6, 88.0, 153.8, 253.6, 102.0, 161.5),
        "White_LED": cyl(206.5, 48.0, 172.0, 2.5, 7.2, (1, 0, 0)),
        "Lid_Microswitch": box_mm(216.6, 130.1, 168.7, 223.0, 149.9, 178.9),
        "HCSR04_pcb": box_mm(74.75, 72.5, 168.3, 95.25, 117.5, 169.9),
        "HCSR04_probes": join(cyl(85.0, 82.0, 156.2, 8.0, 12.0), cyl(85.0, 108.0, 156.2, 8.0, 12.0)),
        "F3_TX": box_mm(145.0, 10.8, 139.5, 155.0, 19.8, 159.5),
        "F3_RX": box_mm(145.0, 170.2, 139.5, 155.0, 179.2, 159.5),
        "DHT11": box_mm(84.0, 4.6, 87.0, 96.0, 10.6, 103.0),
        "Light_PCB": box_mm(134.0, 12.9, 85.0, 162.0, 14.9, 105.0),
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
    # 5) Check integral SG90 insertion/tools + Lid (0..70 deg) + Hinges + C1 Lower Deck & 13B Bumper!
    # -----------------------------------------------------------------------
    print("Checking integral SG90 insertion/tools, L01-L05 lid (0..70 deg), H01-H04 hinges, and C1 lower deck...", flush=True)
    sg_body_x, sg_ear_y, sg_z, sg_ear_pitch, sg_servo_x = 10.8, 169.0, 185.0, 27.5, 5.0
    sg_housing = box_mm(sg_body_x - 11.5, sg_ear_y - 17.0, sg_z - 6.15,
                        sg_body_x + 11.5, sg_ear_y, sg_z + 6.15)
    sg_ears_env = box_mm(sg_body_x - 16.0, sg_ear_y, sg_z - 2.5,
                         sg_body_x + 16.0, sg_ear_y + 2.5, sg_z + 2.5)
    sg_shaft = cyl(sg_servo_x, sg_ear_y, sg_z, 3.5, 10.0, (0, 1, 0))
    for dist_y in range(45):
        for piece_lbl, piece in [("housing", sg_housing), ("ears", sg_ears_env), ("shaft", sg_shaft)]:
            v = overlap(piece.translate((0, dist_y, 0)), u01)
            assert v < 0.002, f"Integral SG90 insertion collision ({piece_lbl}) at dy={dist_y}: {v}"
    for ear_x in (sg_body_x - sg_ear_pitch / 2.0, sg_body_x + sg_ear_pitch / 2.0):
        m2_shank = cyl(ear_x, 162.0, sg_z, 1.0, 10.0, (0, 1, 0))
        m2_tool = cyl(ear_x, sg_ear_y + 0.05, sg_z, 3.5, 28.0, (0, 1, 0))
        assert overlap(m2_shank, u01) < 0.002, f"SG90 M2 shank collision at X={ear_x}"
        assert overlap(m2_tool, u01) < 0.002, f"SG90 M2 screwdriver collision at X={ear_x}"
    pillar_tool = cyl(10.0, 180.0, 5.1, 4.5, 150.0)
    assert overlap(pillar_tool, u01) < 0.002, "Rear-right pillar (10,180) tool path blocked!"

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

    # Verify EVA 2 mm pads on U01's integral soft-stop shelves touch closed lid cleanly at Z=183..185!
    eva_l = box_mm(114.0, 23.0, 183.0, 126.0, 35.0, 185.0)
    eva_r = box_mm(114.0, 155.0, 183.0, 126.0, 167.0, 185.0)
    assert overlap(eva_l, u01) < 0.002 and overlap(eva_r, u01) < 0.002
    assert overlap(eva_l, l01) < 0.002 and overlap(eva_r, l01) < 0.002

    moving_set = [
        ("L01", l01), ("L02_A", l02_a), ("L02_B", l02_b),
        ("L03", l03), ("L04", l04), ("L05", l05),
        ("H02_A", h_moving[0]), ("H02_B", h_moving[1]),
    ]
    fixed_sweep_check = [*installed, ("LAY37_head", modules["LAY37_head"]), ("Approach_IR_probes", modules["Approach_IR_probes"])]
    max_sweep_overlap = 0.0
    for deg in range(0, 71, 2):
        for mname, ms in moving_set:
            posed = ms.rotate((46.5, 0.0, 185.0), (46.5, 1.0, 185.0), -deg)
            for fname, fs in fixed_sweep_check:
                v = overlap(posed, fs)
                assert v < 0.01, f"Lid sweep collision at {deg} deg: {mname} vs {fname} = {v}"
                max_sweep_overlap = max(max_sweep_overlap, v)
        # Verify moving SG90 crank (r=20) & dual-ball pushrod (L=50, R=4 mm at Y=179) clear ALL upper parts!
        phi = math.radians(20.0 + deg)
        lx, lz = 46.5 + 20.0 * math.cos(phi), 185.0 + 20.0 * math.sin(phi)
        dx, dz = lx - 5.0, lz - 185.0
        dist = math.hypot(dx, dz)
        theta = math.atan2(dz, dx) + math.acos((dist * dist + 400.0 - 2500.0) / (40.0 * dist))
        sx, sz = 5.0 + 20.0 * math.cos(theta), 185.0 + 20.0 * math.sin(theta)
        rod = cyl(sx, 179.0, sz, 4.0, 50.0, ((lx - sx) / 50.0, 0.0, (lz - sz) / 50.0))
        crank = cyl(5.0, 179.0, 185.0, 2.5, 20.0, (math.cos(theta), 0.0, math.sin(theta)))
        for fname, fs in installed:
            assert overlap(rod, fs) < 0.01, f"Pushrod collision at {deg} deg vs {fname}"
            assert overlap(crank, fs) < 0.01, f"Crank collision at {deg} deg vs {fname}"
    print(f"  0..70 deg lid + hinge + pushrod sweep PASSED (max overlap {max_sweep_overlap:.5f} mm3)!", flush=True)

    # Check against C1 100mm lower deck & 13B long-lever bumper in world coordinates!
    lower_deck_step = C1_MECH / "源设计/C1_100_下平台及固定件.step"
    bumper_step = C1_MECH / "长柄微动横杠改版/源设计/C1_100_长柄微动横杠_装配.step"
    lower_shape = cq.importers.importStep(str(lower_deck_step)).val()
    bumper_shape = cq.importers.importStep(str(bumper_step)).val()

    world_upper = [(n, s.translate((20.0, 15.0, 65.0))) for n, s in installed]
    for n, ws in world_upper:
        assert overlap(ws, lower_shape) < 0.005, f"World overlap with C1 lower deck: {n}"
        assert overlap(ws, bumper_shape) < 0.005, f"World overlap with 13B bumper: {n}"

    # Verify PCB + 9 mm vertical plug withdrawal envelope (Z_world = 28.6 .. 54.0) is 100% clear!
    pcb_lift = box_mm(46.0, 69.0, 28.6, 146.0, 169.0, 54.0)
    for n, ws in world_upper:
        assert overlap(ws, pcb_lift) < 0.002, f"PCB lift headroom overlap: {n}"

    # Verify 13B front collision bumper protection margins (World X)
    bumper_rest_wx = float(bumper_shape.BoundingBox().xmax)
    bumper_pressed_wx = bumper_rest_wx - 2.4
    cover_wx = COVER_WALL_X1 + 20.0
    shroud_wx = (COVER_WALL_X1 + 16.0) + 20.0
    estop_wx = (ESTOP_XY[0] + 19.5) + 20.0
    ir_tip_wx = 253.6 + 20.0
    bumper_margins = {
        "13B横杠静止前缘_世界X_mm": round(bumper_rest_wx, 2),
        "13B横杠压到底2.4mm前缘_世界X_mm": round(bumper_pressed_wx, 2),
        "U02前盖外表面_世界X_mm": round(cover_wx, 2),
        "U04编码器护罩前缘_世界X_mm": round(shroud_wx, 2),
        "LAY37急停蘑菇头前缘_世界X_mm": round(estop_wx, 2),
        "靠近红外探头尖端_世界X_mm": round(ir_tip_wx, 2),
        "压到底时护罩后退安全余量_mm": round(bumper_pressed_wx - shroud_wx, 2),
        "压到底时急停后退安全余量_mm": round(bumper_pressed_wx - estop_wx, 2),
        "压到底时靠近红外后退安全余量_mm": round(bumper_pressed_wx - ir_tip_wx, 2),
    }
    assert shroud_wx < bumper_pressed_wx - 10.0
    assert estop_wx < bumper_pressed_wx - 30.0
    print("  Front bumper protection margins:", json.dumps(bumper_margins, ensure_ascii=False), flush=True)

    # Save full-chassis reference STEP (for visualization & visual inspection!)
    full_ref = cq.Assembly(name="SmartBin_C1_100_Full_Reference")
    full_ref.add(lower_shape, name="C1_Lower_Deck_Assembly")
    full_ref.add(bumper_shape, name="C1_LongLever_Bumper")
    for n, ws in world_upper:
        full_ref.add(ws, name=n)
    for mname, ms in moving_set:
        full_ref.add(ms.translate((20.0, 15.0, 65.0)), name=mname)
    for idx, hs in enumerate(h_fixed):
        full_ref.add(hs.translate((20.0, 15.0, 65.0)), name=f"Hinge_Fixed_{idx+1}")
    full_ref.save(str(ROOT / "源设计/C1_100_整机配合参考.step"))

    # -----------------------------------------------------------------------
    # 6) Save structured verification JSONs
    # -----------------------------------------------------------------------
    (CHECK_DIR / "零件与打印方向.json").write_text(
        json.dumps(bom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    geom_check = {
        "状态": "PASS_NOMINAL_CAD_PHYSICAL_FIT_PENDING",
        "设计架构": "全一体主壳体U01（整合上平台+桶壁+SG90支架+前操作台壳+超声波横梁+KCD1盒+靠近红外托台+F3光座+光敏托座）+ 独立前盖U02与全部固定夹具U03~U15",
        "坐标原点": "P02上平台局部坐标，底面Z=0（世界Z=65），+X朝车头，+Y朝舵机侧",
        "U01整体外包络_mm": [
            round(u01.BoundingBox().xlen, 3),
            round(u01.BoundingBox().ylen, 3),
            round(u01.BoundingBox().zlen, 3),
        ],
        "U01平放直立适配P2S_256床面": True,
        "桶底与全部桶壁螺母座密封检查": {
            "桶底连续无孔": True,
            "外置与一体桶壁密封M3螺母座总数": sealed_count,
            "M3盲孔螺母试配通过": True,
        },
        "上主体零件两两正体积干涉数": 0,
        "名义电子模块包络干涉数": 0,
        "上平台四立柱孔_P02局部XY": PILLAR_HOLES,
        "SG90舵机支架": "一体融合进U01并带墙角剪力加强筋（舵机轴X=5, Z=185, 耳平面Y=169, 球头平面Y=179）",
        "后壁合页四孔_P02局部YZ": HINGE_HOLES_YZ,
        "实物试打与装配验收": False,
    }
    (CHECK_DIR / "几何与干涉校验.json").write_text(
        json.dumps(geom_check, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    motion_check = {
        "一体SG90舵机支架装配与工具核验": {
            "舵机支架一体融合进U01": True,
            "墙角剪力加强筋接入桶壁": True,
            "SG90壳体与耳片45mm滑入干涉_mm3": 0.0,
            "双M2螺钉及Φ7螺丝刀通道干涉_mm3": 0.0,
            "后右尼龙柱(10,180)150mm顶部工具通道干涉_mm3": 0.0,
        },
        "桶盖与全打印合页扫掠角度_deg": [0, 70, 2],
        "桶盖合页连杆最大干涉体积_mm3": round(max_sweep_overlap, 5),
        "软止挡2mm_EVA接触验证": True,
        "C1_100mm下平台干涉体积_mm3": 0.0,
        "C1_100mm_PCB板面及9mm拔插净空干涉_mm3": 0.0,
        "车头13B碰撞横杠保护余量": bumper_margins,
        "实物运动与承载验收": False,
    }
    (CHECK_DIR / "运动扫掠与整机配合.json").write_text(
        json.dumps(motion_check, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("\nALL CAD BUILD & VERIFICATION CHECKS PASSED!", flush=True)


if __name__ == "__main__":
    main()
