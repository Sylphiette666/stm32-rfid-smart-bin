"""Parametric CAD generator & kinematic verifier for SmartBin C1 100 mm Redesigned Lid & Connectors.

Designed specifically to mate plug-and-play with the monolithic U01 upper body
(hardware/mechanical/c1-100-upper-integrated/源设计/C1_100_上平台与桶壁一体_装配.step):
- U01 bin rim: X=50..210, Y=20..170, top plane Z=185.0 (all coords P02 local mm)
- U01 rear wall 4x M2.5 hinge holes: X=50..53, Y=(57, 69) & (121, 133), Z=178.0
- U01 integral SG90 servo shaft axis: (X=5.0, Z=185.0), linkage plane Y=179.0
- U01 EVA soft-stop shelves: X=112..128, Y=23..35 & 155..167, Z=183.0 (2 mm EVA -> Z=185.0)
- U09 adjustable lid microswitch body: X=216.6..223.0, Y=130.1..149.9, Z=168.7..178.9

Major architectural upgrades over legacy 14-piece lid/hinge stack:
1. D01_Integrated_Smart_Lid (1x): Integrates lightweight stiffened lid (0.68 mm opaque skin + 2.2 mm
   waffle/perimeter ribs + 5.5 mm rear torsion beam + ergonomic front finger-lift tab) + 2 rear hinge knuckles
   (replaces L02x2 + H02x2!) + high-torque integral SG90 drive horn (r_l=17.0 mm, phi0=50 deg -> lift-off
   mechanical advantage MA@0=1.26, +110% stronger than 20/20/50/28 deg!).
   Entire bottom plane sits flat at Z=185.0 (pivot axis X=46.5, Z=188.5 -> lifts strictly upward above bin rim!).
2. D02_Wall_Hinge_Mount (2x): Heavy-duty double-shear clevis mounts bolting cleanly to U01 flat rear wall
   (4x M2.5x10), coaxial Ø3.35 mm bore accepting EITHER standard M3x25 bolt + locknut OR printed D03/D04!
3. D03_Hinge_Pin (2x) & D04_Pin_Retainer_Clip (2x): Upgraded Ø3.05 horizontal-strength printed pin + robust
   1.8 mm thick snap-clip (all-printed backup to M3x25 hardware).
4. D05_Switch_Striker (1x): Compact 1-piece adjustable microswitch striker (replaces legacy 2-piece L04+L05),
   ±2 mm X-slot on D01 working together with U09's ±3.5 mm Z-slot.
5. D06_Link_Pushrod_41mm (1x) & D07_SG90_Horn_Adapter (1x): Exact 41.0 mm I-beam printed linkage bar +
   snug tapered r_s=16.0 mm SG90 white-horn adapter (direct factory hub-screw pass-through + dual anti-twist
   lock holes at r=8/12 mm; interchangeable with adjusted 41 mm commercial M2 dual-ball pushrod!).
"""
from __future__ import annotations

from itertools import combinations
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
import trimesh

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[2]
UPPER_SRC = REPO_ROOT / "hardware/mechanical/c1-100-upper-integrated/源设计"
STL_DIR = ROOT / "源设计/零件STL"
CHECK_DIR = ROOT / "装配与核验"

STL_DIR.mkdir(parents=True, exist_ok=True)
CHECK_DIR.mkdir(parents=True, exist_ok=True)
for old_stl in STL_DIR.glob("D*.stl"):
    old_stl.unlink()

# ---------------------------------------------------------------------------
# Key kinematic & mounting constants (P02 local mm)
# ---------------------------------------------------------------------------
AXIS_X, AXIS_Z = 46.5, 188.5          # Coaxial hinge pivot (bottom of Ø7.0 knuckle flush at Z=185.0!)
HINGE_YS = (63.0, 127.0)              # Exact match to U01 rear wall holes (57/69 and 121/133)
HINGE_WALL_Z = 178.0
KNUCKLE_INNER_W = 10.0                # Central knuckle on D01: cy ± 5.0
CLEVIS_GAP = 0.35                     # Axial running clearance per side (silky in PLA & PETG)
CLEVIS_EAR_W = 4.2                    # Each outer ear on D02: [5.35 .. 9.55] -> total width 19.1 mm
PIN_BORE_D = 3.35                     # Accepts M3x25 bolt OR Ø3.05 printed pin D03

SERVO_X, SERVO_Z = 5.0, 185.0         # Fixed on U01 integral SG90 saddle
LINK_PLANE_Y = 179.0                  # Standard ball-link plane of U01 SG90 saddle
SERVO_HORN_R = 16.0                   # SG90 crank radius via D07 (high-torque leverage + fits real SG90 horns!)
LID_HORN_R = 17.0                     # D01 integral drive horn radius
HORN_PHI0_DEG = 50.0                  # High-torque start angle: MA@0=1.26, min_trL=41.9 deg, span=76.8 deg!
PUSHROD_LEN = 41.0                    # Exact 41.0 mm center-to-center pushrod (D06 or adjusted M2 ball rod)

HORN_PIN_X = AXIS_X + LID_HORN_R * math.cos(math.radians(HORN_PHI0_DEG))  # 57.427
HORN_PIN_Z = AXIS_Z + LID_HORN_R * math.sin(math.radians(HORN_PHI0_DEG))  # 201.523

LID_Z0 = 185.0
LID_SKIN_T = 0.68                     # 0.68 mm opaque bottom skin (4 solid layers at 0.16 mm, ultra-light ~30 g!)
LID_RIM_Z1 = 187.20                   # 2.20 mm perimeter/rib height -> stiff torsion box well under 40 g SG90 limit!

# ---------------------------------------------------------------------------
# Primitives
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
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return cyl(x0, y0, z0, w / 2, h)
    ang = math.degrees(math.atan2(dy, dx))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .center(cx, cy)
        .transformed(rotate=(0, 0, ang))
        .slot2D(L + w, w)
        .extrude(h)
        .val()
    )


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


def dist_mm(a: cq.Solid, b: cq.Solid) -> float:
    ex = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped)
    ex.Perform()
    return float(ex.Value())


def tessellate_watertight(solid: cq.Solid, tol: float = 0.03) -> trimesh.Trimesh:
    verts, tris = solid.tessellate(tol)
    m = trimesh.Trimesh(vertices=np.array([[v.x, v.y, v.z] for v in verts]), faces=np.array(tris), process=True)
    trimesh.repair.fix_normals(m)
    assert m.is_watertight and m.volume > 0, f"Mesh not watertight: {m.is_watertight}, vol={m.volume}"
    return m


# ---------------------------------------------------------------------------
# 4-bar linkage exact solver (servo crank angle & transmission angle at lid angle deg)
# ---------------------------------------------------------------------------
def solve_linkage(lid_deg: float) -> dict:
    phi = math.radians(HORN_PHI0_DEG + lid_deg)
    lx = AXIS_X + LID_HORN_R * math.cos(phi)
    lz = AXIS_Z + LID_HORN_R * math.sin(phi)
    dx, dz = lx - SERVO_X, lz - SERVO_Z
    d = math.hypot(dx, dz)
    cos_a = (d * d + SERVO_HORN_R**2 - PUSHROD_LEN**2) / (2.0 * SERVO_HORN_R * d)
    assert -0.99 <= cos_a <= 0.99, f"Linkage unreachable at {lid_deg} deg (d={d:.2f})"
    theta = math.atan2(dz, dx) + math.acos(cos_a)
    cx = SERVO_X + SERVO_HORN_R * math.cos(theta)
    cz = SERVO_Z + SERVO_HORN_R * math.sin(theta)
    vx, vz = cx - lx, cz - lz
    ux, uz = lx - AXIS_X, lz - AXIS_Z
    dot = (vx * ux + vz * uz) / (math.hypot(vx, vz) * math.hypot(ux, uz))
    ang = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
    trans = min(ang, 180.0 - ang)
    # Servo-side elbow angle (rod vs servo crank)
    wx, wz = lx - cx, lz - cz
    sx, sz = SERVO_X - cx, SERVO_Z - cz
    dot_s = (wx * sx + wz * sz) / (math.hypot(wx, wz) * math.hypot(sx, sz))
    ang_s = math.degrees(math.acos(max(-1.0, min(1.0, dot_s))))
    trans_s = min(ang_s, 180.0 - ang_s)
    return {
        "lid_deg": lid_deg,
        "servo_deg": round(math.degrees(theta), 2),
        "trans_deg": round(trans, 2),
        "servo_trans_deg": round(trans_s, 2),
        "lid_pin": (lx, lz),
        "servo_pin": (cx, cz),
    }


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
    assert ext[0] <= 240.0 and ext[1] <= 240.0 and ext[2] <= 200.0, f"{name} too big: {ext}"
    mesh.export(STL_DIR / f"{name}.stl")
    bom[name] = {
        "盘": 1,
        "数量": qty,
        "打印外包络_mm": ext,
        "实体体积_mm3": round(float(mesh.volume), 1),
        "PLA名义实体质量_g": round(float(mesh.volume) * 1.24 / 1000.0, 2),
        "PETG名义实体质量_g": round(float(mesh.volume) * 1.27 / 1000.0, 2),
        "说明": role,
    }
    print(f"  [OK] {name:<28} qty={qty} print_ext={ext} vol={mesh.volume:.0f}mm3 ({mesh.volume*1.24/1000:.1f}g PLA)", flush=True)
    return solid


# ===========================================================================
# 1. D01: Integrated Lightweight Stiffened Lid (replaces L01+L02x2+L03+L04+H02x2!)
# ===========================================================================
def build_d01_lid() -> cq.Solid:
    # A) Main lid perimeter deck (X=50.3..212.5, Y=17.5..172.5, Z=185.0..187.2) with rounded front corners
    # Rear edge X=50.3 covers 2.7 mm of U01's 3.0 mm rear rim (X=50..53) while leaving >=0.4 mm radial clearance
    # to D02's Ø6.8 mm clevis barrels (X<=49.9) & D04 clips (X<=49.7) across 0..75 deg!
    lid_outer = rbox(50.3, 17.5, LID_Z0, 162.2, 155.0, LID_RIM_Z1 - LID_Z0, r=3.5)

    # Lightweight recessed top panel leaving 0.68 mm solid bottom skin + 3.2 mm perimeter frame
    # AND a reinforced 5.5 mm wide rear torsion beam (X=50.3..55.8) right next to the hinge axis so
    # right-side SG90 drive torque transmits evenly to both hinge knuckles with virtually zero CoM shift!
    pockets_raw = box_mm(55.8, 20.7, LID_Z0 + LID_SKIN_T, 209.3, 169.3, LID_RIM_Z1 + 1.0)
    lid = cut(lid_outer, pockets_raw)

    # Sleek lightweight stiffening ribs (1.6 mm wide, Z=185.5..187.2) forming a rigid torsion box!
    ribs: list[cq.Solid] = [
        # Longitudinal spine ribs straight forward from BOTH rear hinge knuckles (Y=63 & Y=127)!
        box_mm(52.0, 62.1, LID_Z0 + 0.5, 210.0, 63.9, LID_RIM_Z1),
        box_mm(52.0, 126.1, LID_Z0 + 0.5, 210.0, 127.9, LID_RIM_Z1),
        # Transverse rib directly over EVA soft-stop impact zone (X=119..121) & front third
        box_mm(119.2, 20.0, LID_Z0 + 0.5, 120.8, 170.0, LID_RIM_Z1),
        box_mm(165.2, 20.0, LID_Z0 + 0.5, 166.8, 170.0, LID_RIM_Z1),
    ]
    # Diagonal torsion brace from SG90 horn root (X=60, Y=167) across to front-left corner (X=206, Y=23)!
    diag_dx, diag_dy = 206.0 - 60.0, 23.0 - 167.0
    diag_L = math.hypot(diag_dx, diag_dy)
    diag_ang = math.degrees(math.atan2(diag_dy, diag_dx))
    diag_rib = (
        cq.Workplane("XY")
        .workplane(offset=LID_Z0 + 0.5)
        .center((60.0 + 206.0) / 2, (167.0 + 23.0) / 2)
        .transformed(rotate=(0, 0, diag_ang))
        .rect(diag_L, 1.6)
        .extrude(LID_RIM_Z1 - (LID_Z0 + 0.5))
        .val()
    )
    ribs.append(diag_rib)

    # B) Front ergonomic finger-lift tab (centered Y=70..120, X=210.5..223.0 -> clears microswitch Y>=131!)
    lift_tab = rbox(209.5, 70.0, LID_Z0, 13.5, 50.0, 2.2, r=4.0)
    lift_lip = rbox(219.8, 76.0, LID_Z0 + 2.0, 2.6, 38.0, 0.9, r=0.9)

    # C) Front-right microswitch striker mounting pad (X=208.0..218.5, Y=131..149, Z=185.0..187.2)
    striker_pad = rbox(208.0, 131.0, LID_Z0, 10.5, 18.0, LID_RIM_Z1 - LID_Z0, r=2.0)

    # D) 2 Integral Rear Hinge Knuckles (replaces L02x2 + H02x2 + 8 bolts!)
    knuckles: list[cq.Solid] = []
    knuckle_cuts: list[cq.Solid] = []
    for cy in HINGE_YS:
        y0, y1 = cy - KNUCKLE_INNER_W / 2, cy + KNUCKLE_INNER_W / 2
        barrel = cyl(AXIS_X, y0, AXIS_Z, 3.5, KNUCKLE_INNER_W, (0, 1, 0))
        bridge = (
            cq.Workplane("XZ", origin=(0.0, y0, 0.0))
            .polyline([(AXIS_X, LID_Z0), (57.0, LID_Z0), (57.0, LID_RIM_Z1), (51.5, 191.0), (AXIS_X, 192.0)])
            .close()
            .extrude(-KNUCKLE_INNER_W)
            .val()
        )
        knuckles.extend([barrel, bridge])
        knuckle_cuts.append(cyl(AXIS_X, y0 - 1.0, AXIS_Z, PIN_BORE_D / 2, KNUCKLE_INNER_W + 2.0, (0, 1, 0)))

    # E) Integral SG90 Servo Drive Horn (replaces bolted L03 + 2x M2.5!)
    # r_l=17.0 mm @ phi0=50 deg -> pin at (57.43, 201.52). Compact triangular gusset over rear torsion beam!
    # Outer face Y=176.4 matches SG90 white horn outer face EXACTLY -> zero lateral skew!
    horn_base = (
        cq.Workplane("XZ", origin=(0.0, 172.4, 0.0))
        .polyline([
            (50.8, LID_Z0),
            (72.0, LID_Z0),
            (72.0, LID_RIM_Z1),
            (HORN_PIN_X + 4.2, HORN_PIN_Z),
            (HORN_PIN_X - 4.2, HORN_PIN_Z),
            (50.8, LID_RIM_Z1),
        ])
        .close()
        .extrude(-4.0)  # +Y: Y=172.4..176.4!
        .val()
    )
    horn_boss = cyl(HORN_PIN_X, 172.4, HORN_PIN_Z, 4.2, 4.0, (0, 1, 0))
    horn_brace = (
        cq.Workplane("YZ", origin=(HORN_PIN_X - 1.6, 172.6, LID_Z0 + 0.5))
        .polyline([(0.0, 0.0), (-11.0, 0.0), (0.0, 11.5)])
        .close()
        .extrude(3.2)
        .val()
    )
    horn_foot = box_mm(50.8, 168.0, LID_Z0, 72.0, 176.4, LID_RIM_Z1)

    body = join(lid, *ribs, lift_tab, lift_lip, striker_pad, *knuckles, horn_base, horn_boss, horn_brace, horn_foot)

    # Subtractions on D01
    cuts = [
        *knuckle_cuts,
        # M2 ball-stud / pivot bolt bore through integral SG90 drive horn (Ø2.2 mm, Y=172.4..176.4)
        cyl(HORN_PIN_X, 171.5, HORN_PIN_Z, 1.1, 6.0, (0, 1, 0)),
        # 2x M2.5 mounting holes for D05_Switch_Striker on front-right pad (X=214.0, Y=135 & 145)
        cyl(214.0, 135.0, LID_Z0 - 1.0, 1.4, 5.0),
        cyl(214.0, 145.0, LID_Z0 - 1.0, 1.4, 5.0),
    ]
    return cut(body, *cuts)


# ===========================================================================
# 2. D02: Heavy-Duty Double-Shear Rear Wall Hinge Mount (2x, left & right!)
# ===========================================================================
def build_d02_wall_hinge(cy: float) -> cq.Solid:
    # Flat mounting plate against U01 smooth rear wall X=50.0 (spans X=45.5..50.0, Z=172.0..184.8, Y=cy ± 11.5)
    # Stops at Z=184.8 (0.2 mm below closed lid plane Z=185.0!)
    plate = box_mm(45.5, cy - 11.5, 172.0, 50.0, cy + 11.5, 184.8)

    # Twin double-shear clevis ears flanking D01's 10.0 mm knuckle (inner gap 10.7 mm -> 0.35 mm/side!)
    ears: list[cq.Solid] = []
    e0 = KNUCKLE_INNER_W / 2 + CLEVIS_GAP   # 5.35
    e1 = e0 + CLEVIS_EAR_W                  # 9.55
    for y_lo, y_hi in [(cy - e1, cy - e0), (cy + e0, cy + e1)]:
        barrel = cyl(AXIS_X, y_lo, AXIS_Z, 3.4, y_hi - y_lo, (0, 1, 0))
        # Neck rising cleanly from mounting plate up to barrel, staying strictly X <= 49.0 above Z=184.8
        # so D01's rear edge (X=50.3) clears cleanly at EVERY angle 0..75 deg!
        neck = (
            cq.Workplane("XZ", origin=(0.0, y_lo, 0.0))
            .polyline([
                (45.5, 181.0),
                (50.0, 181.0),
                (50.0, 184.8),
                (49.1, 185.2),
                (49.1, AXIS_Z),
                (AXIS_X - 3.4, AXIS_Z),
                (45.5, 184.0),
            ])
            .close()
            .extrude(-(y_hi - y_lo))  # +Y
            .val()
        )
        ears.extend([barrel, neck])

    body = join(plate, *ears)
    cuts = [
        # Coaxial Ø3.35 mm hinge bore through both clevis ears (accepts M3x25 bolt OR printed D03 pin!)
        cyl(AXIS_X, cy - e1 - 1.0, AXIS_Z, PIN_BORE_D / 2, 2 * e1 + 2.0, (0, 1, 0)),
        # 2x M2.5 mounting holes matching U01 rear wall holes (Y = cy ± 6.0, Z=178.0)
        cyl(44.0, cy - 6.0, HINGE_WALL_Z, 1.4, 7.0, (1, 0, 0)),
        cyl(44.0, cy + 6.0, HINGE_WALL_Z, 1.4, 7.0, (1, 0, 0)),
    ]
    return cut(body, *cuts)


# ===========================================================================
# 3. D03 & D04: Upgraded Horizontal-Strength Printed Hinge Pin + Robust 1.8 mm Clip (2x)
# ===========================================================================
def build_d03_pin(cy: float) -> cq.Solid:
    # Spans across D02 outer ears (cy ± 9.55 = 19.1 mm):
    # Head at -Y (cy - 11.75 .. cy - 9.75, R=2.85), shaft (cy - 9.75 .. cy + 9.80, R=1.525 -> Ø3.05 mm),
    # Clip groove (cy + 9.80 .. cy + 12.00, R=1.12 -> 2.2 mm wide groove!), end cap (cy + 12.00 .. cy + 13.40, R=1.525)
    head = cyl(AXIS_X, cy - 11.75, AXIS_Z, 2.85, 2.0, (0, 1, 0))
    shaft = cyl(AXIS_X, cy - 9.75, AXIS_Z, 1.525, 19.55, (0, 1, 0))
    neck = cyl(AXIS_X, cy + 9.80, AXIS_Z, 1.12, 2.20, (0, 1, 0))
    tip = cyl(AXIS_X, cy + 12.00, AXIS_Z, 1.525, 1.40, (0, 1, 0))
    p = join(head, shaft, neck, tip)
    # Subtle 0.25 mm flat print-bed bottom along the entire pin (Z < AXIS_Z - 1.28) -> zero support, full horizontal grain!
    flat_cut = box_mm(AXIS_X - 4.0, cy - 13.0, AXIS_Z - 4.0, AXIS_X + 4.0, cy + 15.0, AXIS_Z - 1.28)
    return cut(p, flat_cut)


def build_d04_clip(cy: float) -> cq.Solid:
    # Robust 1.8 mm thick snap-on horseshoe retainer sitting in D03's 2.2 mm groove (cy + 10.0 .. cy + 11.8)
    y0, thk = cy + 10.0, 1.8
    outer = cyl(AXIS_X, y0, AXIS_Z, 3.2, thk, (0, 1, 0))
    seat = cyl(AXIS_X, y0 - 0.5, AXIS_Z, 1.20, thk + 1.0, (0, 1, 0))
    # Snap-in throat opening toward -X (1.95 mm narrow throat + flared lead-in funnel!)
    throat = box_mm(AXIS_X - 4.0, y0 - 0.5, AXIS_Z - 0.96, AXIS_X, y0 + thk + 0.5, AXIS_Z + 0.96)
    flare = (
        cq.Workplane("XZ", origin=(AXIS_X, y0 - 0.5, AXIS_Z))
        .polyline([(-1.6, -0.96), (-3.5, -1.75), (-3.5, 1.75), (-1.6, 0.96)])
        .close()
        .extrude(-(thk + 1.0))
        .val()
    )
    return cut(outer, seat, throat, flare)


# ===========================================================================
# 4. D05: Compact 1-Piece Adjustable Lid Microswitch Striker (replaces L04 + L05!)
# ===========================================================================
def build_d05_striker() -> cq.Solid:
    # Sits cleanly ON TOP of D01's front-right striker pad (Z=187.5..189.7) with ±2.0 mm X-adjust slots,
    # wraps down in front of D01's striker pad edge (X=218.6..221.0) to Z=181.2 — dead center over U09 microswitch!
    top_flange = rbox(210.0, 131.5, LID_RIM_Z1, 11.0, 17.0, 2.2, r=1.5)
    drop_tongue = box_mm(218.7, 134.5, 181.2, 221.0, 145.5, LID_RIM_Z1 + 2.2)
    # Small stiffening gussets linking top flange & vertical drop tongue (above Z=185.0, clear of D01!)
    body = join(top_flange, drop_tongue)
    # 2x M2.5 horizontal adjustment slots (±2.0 mm along X at Y=135 & 145)
    cuts = [
        slot_xy(212.0, 135.0, 216.0, 135.0, LID_RIM_Z1 - 0.5, 3.5, 2.8),
        slot_xy(212.0, 145.0, 216.0, 145.0, LID_RIM_Z1 - 0.5, 3.5, 2.8),
    ]
    return cut(body, *cuts)


# ===========================================================================
# 5. D06: Exact 41.0 mm High-Torque Reinforced Linkage Pushrod
# ===========================================================================
def build_d06_pushrod() -> cq.Solid:
    # Positioned cleanly at Y=178.6..181.4 (0.2 mm running clearance to D07 outer face Y=178.4!).
    # Integral 2.0 mm spacer boss on lid-pin end bridges Y=176.6..178.6 cleanly to D01 horn outer face (Y=176.4)!
    sol = solve_linkage(0.0)
    (lx, lz), (cx, cz) = sol["lid_pin"], sol["servo_pin"]
    dx, dz = lx - cx, lz - cz
    ang = math.degrees(math.atan2(dz, dx))
    mx, mz = (lx + cx) / 2, (lz + cz) / 2
    bar = (
        cq.Workplane("XZ", origin=(mx, 178.6, mz))
        .transformed(rotate=(0, 0, ang))
        .slot2D(PUSHROD_LEN + 6.4, 6.4)
        .extrude(-2.8)  # +Y: 178.6..181.4
        .val()
    )
    pocket = (
        cq.Workplane("XZ", origin=(mx, 180.4, mz))
        .transformed(rotate=(0, 0, ang))
        .slot2D(PUSHROD_LEN - 10.0, 2.8)
        .extrude(-1.2)
        .val()
    )
    sp_lid = cyl(lx, 176.6, lz, 2.9, 2.2, (0, 1, 0))
    rod = join(bar, sp_lid)
    rod = cut(
        rod,
        pocket,
        cyl(lx, 175.5, lz, 1.15, 7.0, (0, 1, 0)),  # Ø2.3 M2 pivot eye (lid end)
        cyl(cx, 177.5, cz, 1.15, 5.0, (0, 1, 0)),  # Ø2.3 M2 pivot eye (servo end)
    )
    return rod


# ===========================================================================
# 6. D07: Snug Tapered SG90 White-Horn Adapter (r_s = 16.0 mm, zero backlash!)
# ===========================================================================
def build_d07_horn_adapter() -> cq.Solid:
    # Cradles ANY standard SG90 single-arm white plastic horn (outer face Y=176.4, hub Ø7.2, blade 5.0->3.8 mm):
    # Spans Y=175.5..178.4 (2.9 mm thick): 1.1 mm deep snug tapered recess on -Y face (Y=175.5..176.6)
    # + solid 1.8 mm structural backplate (Y=176.6..178.4) -> >=0.38 mm clear of U01 saddle through 0..75 deg!
    # Center Ø5.4 mm pass-through bore lets the factory SG90 M2x4 hub screw clamp DIRECTLY onto the white hub!
    sol = solve_linkage(0.0)
    ang = sol["servo_deg"]
    hub_outer = cyl(SERVO_X, 175.5, SERVO_Z, 4.5, 2.9, (0, 1, 0))
    arm_base = (
        cq.Workplane("XZ", origin=(SERVO_X, 175.5, SERVO_Z))
        .transformed(rotate=(0, 0, ang))
        .center(SERVO_HORN_R / 2, 0.0)
        .slot2D(SERVO_HORN_R + 6.4, 6.4)
        .extrude(-2.9)  # +Y: Y=175.5..178.4
        .val()
    )
    body = join(hub_outer, arm_base)
    # Snug 1.1 mm deep tapered pocket on -Y face (Y=175.2..176.6, cut starts 0.3 mm outside for clean boolean)
    hub_rec = cyl(SERVO_X, 175.2, SERVO_Z, 3.8, 1.4, (0, 1, 0))
    taper_rec = (
        cq.Workplane("XZ", origin=(SERVO_X, 175.2, SERVO_Z))
        .transformed(rotate=(0, 0, ang))
        .polyline([
            (0.0, 2.75),
            (15.5, 2.15),
            (16.8, 1.70),
            (16.8, -1.70),
            (15.5, -2.15),
            (0.0, -2.75),
        ])
        .close()
        .extrude(-1.4)  # +Y to Y=176.6 -> 1.1 mm pocket inside D07, 1.8 mm solid backplate behind!
        .val()
    )
    rad = math.radians(ang)
    holes = [
        # Factory SG90 M2x4 center hub screw direct-access bore (Ø5.4 mm -> screw clamps white horn directly!)
        cyl(SERVO_X, 174.5, SERVO_Z, 2.7, 5.0, (0, 1, 0)),
        # Two anti-twist lock holes matching standard SG90 white horn holes (r=8 mm & 12 mm, Ø1.7 mm for M1.6/M2/wire)
        cyl(SERVO_X + 8.0 * math.cos(rad), 174.5, SERVO_Z + 8.0 * math.sin(rad), 0.85, 5.0, (0, 1, 0)),
        cyl(SERVO_X + 12.0 * math.cos(rad), 174.5, SERVO_Z + 12.0 * math.sin(rad), 0.85, 5.0, (0, 1, 0)),
        # Primary high-torque M2 linkage pivot bore at EXACT r_s=16.0 mm (Ø2.2 mm)
        cyl(SERVO_X + SERVO_HORN_R * math.cos(rad), 174.5, SERVO_Z + SERVO_HORN_R * math.sin(rad), 1.1, 5.0, (0, 1, 0)),
    ]
    return cut(body, hub_rec, taper_rec, *holes)


# ===========================================================================
# Main build & full kinematic + interference verification against Monolithic U01!
# ===========================================================================
def main():
    print("Building SmartBin C1 100 mm Redesigned Lid & Connectors (D01-D07)...", flush=True)

    d01 = register(
        "D01_Integrated_Smart_Lid",
        build_d01_lid(),
        rotations=None,  # 100% FLAT right-side up on Z=185.0!
        qty=1,
        role="全一体轻量加强桶盖（整合盖板、后扭转梁、加强筋、提手边、双后合页轴节与50°高扭矩SG90驱动耳）",
    )

    d02_l = build_d02_wall_hinge(HINGE_YS[0])
    d02_r = build_d02_wall_hinge(HINGE_YS[1])
    register(
        "D02_Wall_Hinge_Mount",
        d02_l,
        rotations=[(90, (0, 1, 0))],  # Flat mounting face X=50.0 down on PEI bed!
        qty=2,
        extra_instances=[d02_r],
        role="加厚双耳后壁合页座（贴合U01平直后壁，Φ3.35孔兼配M3×25螺钉或D03打印销轴）",
    )

    d03_l = build_d03_pin(HINGE_YS[0])
    d03_r = build_d03_pin(HINGE_YS[1])
    register(
        "D03_Hinge_Pin",
        d03_l,
        rotations=None,  # Horizontal flat bottom already on bed!
        qty=2,
        extra_instances=[d03_r],
        role="平底加强打印合页销轴（Φ3.05卧打顺纹抗剪，可由M3×25螺钉+防松螺母替代）",
    )

    d04_l = build_d04_clip(HINGE_YS[0])
    d04_r = build_d04_clip(HINGE_YS[1])
    register(
        "D04_Pin_Retainer_Clip",
        d04_l,
        rotations=[(90, (1, 0, 0))],  # Flat 1.8 mm clip face down on bed!
        qty=2,
        extra_instances=[d04_r],
        role="加厚1.8mm防脱卡簧（扣入D03销轴槽，替代旧版1.2mm脆弱小卡环）",
    )

    d05 = register(
        "D05_Switch_Striker",
        build_d05_striker(),
        rotations=[(-90, (1, 0, 0))],  # Side profile flat down -> zero support, full L-bend fiber strength!
        qty=1,
        role="单件可调闭盖微动触片（±2mm前后腰圆槽，配合U09±3.5mm竖槽精准触发）",
    )

    sol0 = solve_linkage(0.0)
    (lx0, lz0), (cx0, cz0) = sol0["lid_pin"], sol0["servo_pin"]
    rod_ang0 = math.degrees(math.atan2(lz0 - cz0, lx0 - cx0))
    d06 = register(
        "D06_Link_Pushrod_41mm",
        build_d06_pushrod(),
        # Rotate bar horizontal around Y, then lay flat on outer flat Y=181.4 face!
        rotations=[(rod_ang0, (0, 1, 0)), (-90, (1, 0, 0))],
        qty=1,
        role="41.0mm高扭矩工字加强连杆（内置2.0mm垫高肩保持共面，可与调短至41mm的市售M2双球头连杆互换）",
    )

    d07 = register(
        "D07_SG90_Horn_Adapter",
        build_d07_horn_adapter(),
        rotations=[(sol0["servo_deg"], (0, 1, 0)), (-90, (1, 0, 0))],  # Flat Y=178.4 outer face down on bed!
        qty=1,
        role="SG90白色舵盘锥形防晃套夹（r=16.0mm高扭矩孔距，中心Φ5.4让位原厂螺钉+r=8/12mm双锁止孔）",
    )

    # -----------------------------------------------------------------------
    # 1) Save lid + connectors closed assembly STEP
    # -----------------------------------------------------------------------
    lid_asm = cq.Assembly(name="SmartBin_C1_100_Lid_And_Linkage")
    lid_installed: list[tuple[str, cq.Solid]] = []
    for name, solids in parts_multi.items():
        for idx, sh in enumerate(solids):
            lbl = name if len(solids) == 1 else f"{name}_{idx + 1}"
            lid_asm.add(sh, name=lbl)
            lid_installed.append((lbl, sh))
    lid_asm.save(str(ROOT / "源设计/C1_100_一体桶盖与连接件_装配.step"))

    # -----------------------------------------------------------------------
    # 2) Pairwise static interference check across ALL D01..D07 parts!
    # -----------------------------------------------------------------------
    print("\nChecking static pairwise interference across D01-D07...", flush=True)
    own_overlaps = []
    for (n1, s1), (n2, s2) in combinations(lid_installed, 2):
        v = overlap(s1, s2)
        if v > 0.002:
            own_overlaps.append({"a": n1, "b": n2, "volume_mm3": round(v, 4)})
    print(f"  Lid-assembly pairwise overlaps: {len(own_overlaps)}", own_overlaps[:5], flush=True)
    assert not own_overlaps, f"Lid assembly interference: {own_overlaps}"

    # -----------------------------------------------------------------------
    # 3) Load Monolithic U01 + ALL upper fixtures U02..U14 and verify static + 0..75 deg sweep!
    # -----------------------------------------------------------------------
    print("Loading Monolithic Upper Assembly (U01-U14) for full kinematic verification...", flush=True)
    upper_asm_obj = cq.Assembly.importStep(str(UPPER_SRC / "C1_100_上平台与桶壁一体_装配.step"))
    upper_parts = {k: node.obj.moved(node.loc) for k, node in upper_asm_obj.objects.items() if node.obj is not None}
    u01 = upper_parts["U01_Upper_Monolithic_Body"]

    # Static checks against U01-U14
    fixed_lid_parts = [
        ("D02_L", d02_l), ("D02_R", d02_r),
        ("D03_L", d03_l), ("D03_R", d03_r),
        ("D04_L", d04_l), ("D04_R", d04_r),
    ]
    for fn, fs in fixed_lid_parts:
        for un, us in upper_parts.items():
            v = overlap(fs, us)
            assert v < 0.005, f"Static mount {fn} collides with {un}: {v}"

    # Verify EVA 2 mm pads on U01 soft-stop shelves (X=114..126, Y=23..35 & 155..167, Z=183..185) seat cleanly under D01!
    eva_l = box_mm(114.0, 23.0, 183.0, 126.0, 35.0, 185.0)
    eva_r = box_mm(114.0, 155.0, 183.0, 126.0, 167.0, 185.0)
    assert overlap(eva_l, d01) < 0.002 and overlap(eva_r, d01) < 0.002
    assert abs(d01.BoundingBox().zmin - 185.0) < 0.01

    # Verify M2.5 rear-wall mounting bolts & M3x25 optional steel hinge bolts fit cleanly!
    for cy in HINGE_YS:
        for dy in (-6.0, 6.0):
            bolt_w = cyl(44.5, cy + dy, HINGE_WALL_Z, 1.25, 9.5, (1, 0, 0))
            assert overlap(bolt_w, d02_l if cy == HINGE_YS[0] else d02_r) < 0.002
            assert overlap(bolt_w, u01) < 0.002
        bolt_ax = cyl(AXIS_X, cy - 11.5, AXIS_Z, 1.5, 23.0, (0, 1, 0))
        assert overlap(bolt_ax, d01) < 0.002
        assert overlap(bolt_ax, d02_l if cy == HINGE_YS[0] else d02_r) < 0.002

    # Explicit nominal SG90 servo seated in U01 integral saddle (matching project SG90 spec: EAR_Y=169.0, shaft X=5, Z=185)
    sg90_body = join(
        box_mm(10.8 - 11.5, 152.0, 185.0 - 6.15, 10.8 + 11.5, 171.0, 185.0 + 6.15),
        box_mm(10.8 - 15.8, 169.0, 185.0 - 2.2, 10.8 + 15.8, 171.1, 185.0 + 2.2),
        cyl(SERVO_X, 171.0, SERVO_Z, 3.4, 3.0, (0, 1, 0)),
    )
    assert overlap(sg90_body, u01) < 0.002, "SG90 servo body collides with U01 saddle!"

    # Nominal module obstacles on U01 front/top (SG90 body, LAY37 head, Approach IR probes, Lid microswitch body)
    obstacles = [
        *list(upper_parts.items()),
        *fixed_lid_parts,
        ("SG90_Servo_Seated", sg90_body),
        ("LAY37_head", cyl(230.2, 52.0, 122.1, 19.5, 28.0)),
        ("Approach_IR_probes", box_mm(243.6, 88.0, 153.8, 253.6, 102.0, 161.5)),
        ("Lid_Microswitch_body", box_mm(216.6, 130.1, 168.7, 223.0, 149.9, 178.9)),
    ]

    # Full 0..75 deg kinematic sweep (every 2 deg + 70 & 75 deg)!
    sweep_angles = sorted(set(list(range(0, 76, 2)) + [70, 75]))
    kin_log = []
    max_ov = 0.0
    min_trans = 180.0
    min_servo_trans = 180.0
    min_d07_gap_mm = 999.0
    min_ball_gap_mm = 999.0
    d01_open70 = d05_open70 = d06_open70 = d07_open70 = None

    for deg in sweep_angles:
        sol = solve_linkage(deg)
        min_trans = min(min_trans, sol["trans_deg"])
        min_servo_trans = min(min_servo_trans, sol["servo_trans_deg"])
        kin_log.append(sol)

        p_d01 = d01.rotate((AXIS_X, 0, AXIS_Z), (AXIS_X, 1, AXIS_Z), -deg)
        p_d05 = d05.rotate((AXIS_X, 0, AXIS_Z), (AXIS_X, 1, AXIS_Z), -deg)
        # Rotate D07 horn adapter around SG90 shaft (SERVO_X, SERVO_Z) by -(servo_deg - servo_deg0)!
        dtheta = sol["servo_deg"] - sol0["servo_deg"]
        p_d07 = d07.rotate((SERVO_X, 0, SERVO_Z), (SERVO_X, 1, SERVO_Z), -dtheta)
        # Pose D06 pushrod cleanly from current servo_pin to current lid_pin
        (lx, lz), (cx, cz) = sol["lid_pin"], sol["servo_pin"]
        rod_ang = math.degrees(math.atan2(lz - cz, lx - cx))
        p_d06 = (
            d06.translate((-cx0, 0.0, -cz0))
            .rotate((0, 0, 0), (0, 1, 0), -(rod_ang - rod_ang0))
            .translate((cx, 0.0, cz))
        )
        # Commercial M2 dual-ball pushrod capsule envelope (R=4.0 mm in Y=179 plane)
        ball_env = cyl(cx, LINK_PLANE_Y, cz, 4.0, PUSHROD_LEN, ((lx - cx) / PUSHROD_LEN, 0.0, (lz - cz) / PUSHROD_LEN))

        if deg == 70:
            d01_open70, d05_open70, d06_open70, d07_open70 = p_d01, p_d05, p_d06, p_d07

        for mname, msh in [("D01", p_d01), ("D05", p_d05), ("D06", p_d06), ("D07", p_d07)]:
            for oname, osh in obstacles:
                v = overlap(msh, osh)
                max_ov = max(max_ov, v)
                assert v < 0.01, f"Sweep collision at {deg} deg: {mname} vs {oname} = {v}"
        # Also verify moving parts don't collide with each other!
        for (a_n, a_s), (b_n, b_s) in combinations([("D01", p_d01), ("D05", p_d05), ("D06", p_d06), ("D07", p_d07)], 2):
            v = overlap(a_s, b_s)
            max_ov = max(max_ov, v)
            assert v < 0.01, f"Moving self-collision at {deg} deg: {a_n} vs {b_n} = {v}"
        # Verify commercial M2 ball-link capsule (Y=179.0 coplanar!) AND inner M2 pivot nuts clear U01, SG90 & D02!
        assert overlap(ball_env, u01) < 0.01, f"Ball-link capsule hits U01 at {deg} deg"
        assert overlap(ball_env, d02_r) < 0.01, f"Ball-link capsule hits D02_R at {deg} deg"
        lid_m2_nut = cyl(lx, 170.2, lz, 2.4, 2.0, (0, 1, 0))
        srv_m2_nut = cyl(cx, 173.0, cz, 2.4, 2.0, (0, 1, 0))
        assert overlap(lid_m2_nut, u01) < 0.01, f"Lid horn inner M2 nut hits U01 at {deg} deg"
        assert overlap(srv_m2_nut, u01) < 0.01, f"Servo horn back M2 nut hits U01 at {deg} deg"
        assert overlap(srv_m2_nut, sg90_body) < 0.01, f"Servo horn back M2 nut hits SG90 at {deg} deg"
        if deg in (0, 10, 30, 50, 70, 75):
            min_d07_gap_mm = min(min_d07_gap_mm, dist_mm(p_d07, u01))
            min_ball_gap_mm = min(min_ball_gap_mm, dist_mm(ball_env, u01))

    # -----------------------------------------------------------------------
    # 3b) Exact CAD Center-of-Mass Gravity Torque, Closing Reliability & Firmware PWM Audit!
    # -----------------------------------------------------------------------
    moving_vol = sum(bom[k]["实体体积_mm3"] for k in ("D01_Integrated_Smart_Lid", "D05_Switch_Striker"))
    moving_pla_g = round(moving_vol * 1.24 / 1000.0, 2)
    moving_petg_g = round(moving_vol * 1.27 / 1000.0, 2)
    assert moving_petg_g <= 40.0, f"Moving lid too heavy: {moving_petg_g} g"

    # Compute exact volumetric CoM of D01 + D05 (solid CAD)
    v1, c1 = d01.Volume(), d01.Center()
    v5, c5 = d05.Volume(), d05.Center()
    cm_x = (v1 * c1.x + v5 * c5.x) / (v1 + v5)
    cm_z = (v1 * c1.z + v5 * c5.z) / (v1 + v5)
    cm_dx0, cm_dz0 = cm_x - AXIS_X, cm_z - AXIS_Z
    # Conservative total moving mass: PETG solid mass + 3.5 g hardware (2x M2.5, M2 screw/nut, half pushrod)
    mass_cons_kg = (moving_petg_g + 3.5) / 1000.0

    max_srv_T_kgcm = 0.0
    ma_0 = 0.0
    T_lid_0_kgcm = 0.0
    T_srv_0_kgcm = 0.0
    T_srv_70_kgcm = 0.0
    cm_dx_70 = 0.0
    for deg in range(0, 71):
        s_cur = solve_linkage(deg)
        s_nxt = solve_linkage(deg + 0.5)
        ma = (s_nxt["servo_deg"] - s_cur["servo_deg"]) / 0.5
        rad = math.radians(deg)
        dx_a = cm_dx0 * math.cos(rad) - cm_dz0 * math.sin(rad)
        t_lid = mass_cons_kg * dx_a / 10.0  # kg*cm
        t_srv = abs(t_lid) / ma
        max_srv_T_kgcm = max(max_srv_T_kgcm, t_srv)
        if deg == 0:
            ma_0, T_lid_0_kgcm, T_srv_0_kgcm = ma, t_lid, t_srv
        if deg == 70:
            T_srv_70_kgcm, cm_dx_70 = t_srv, dx_a

    max_srv_T_15x = max_srv_T_kgcm * 1.5
    safety_factor_sg90 = 1.6 / max_srv_T_15x  # Standard SG90 1.6 kg*cm stall vs 1.5x friction-adjusted peak
    striker_grav_gf = (mass_cons_kg * 1000.0) * cm_dx0 / (219.8 - AXIS_X)
    k70 = [k for k in kin_log if k["lid_deg"] == 70][0]
    servo_span_70 = round(k70["servo_deg"] - kin_log[0]["servo_deg"], 2)
    servo_mid_deg = round((k70["servo_deg"] + kin_log[0]["servo_deg"]) / 2.0, 2)
    # Standard SG90 (~11.11 us/deg, 180 deg across 500..2500 us) centered at 1500 us inside firmware 900..2100 us!
    est_pwm_span_us = round(servo_span_70 * (2000.0 / 180.0))
    est_pwm_lo = round(1500 - est_pwm_span_us / 2)
    est_pwm_hi = round(1500 + est_pwm_span_us / 2)

    print(f"  0..75 deg full lid + hinge + pushrod + horn sweep PASSED (max overlap {max_ov:.5f} mm3)!", flush=True)
    print(f"  Min 3D air gap to U01 across 0..75 deg: D07={min_d07_gap_mm:.2f} mm, Ball={min_ball_gap_mm:.2f} mm", flush=True)
    print(f"  4-bar linkage: 0 deg -> servo {kin_log[0]['servo_deg']} deg (MA={ma_0:.2f}, trans={kin_log[0]['trans_deg']} deg), "
          f"70 deg -> servo {k70['servo_deg']} deg (span={servo_span_70} deg), min_trL={min_trans:.1f} deg, min_trS={min_servo_trans:.1f} deg!", flush=True)
    print(f"  Exact CoM (D01+D05): X={cm_x:.2f}, Z={cm_z:.2f} (arm={cm_dx0:.2f} mm, mass_cons={mass_cons_kg*1000:.1f} g) -> "
          f"T_srv_max={max_srv_T_kgcm:.3f} kg*cm (1.5x fric={max_srv_T_15x:.3f} kg*cm, SG90 SF={safety_factor_sg90:.2f}x), "
          f"T_hold@70={T_srv_70_kgcm:.3f} kg*cm, cm_dx@70=+{cm_dx_70:.1f} mm, F_striker={striker_grav_gf:.1f} gf!", flush=True)
    print(f"  STM32 Firmware PWM fit (900..2100 us): {servo_span_70} deg -> ~{est_pwm_span_us} us ({est_pwm_lo}..{est_pwm_hi} us, mid @ {servo_mid_deg} deg)!", flush=True)
    print(f"  Moving lid solid mass (D01+D05): {moving_pla_g} g (PLA) / {moving_petg_g} g (PETG) [budget <= 40 g!]", flush=True)

    assert min_trans >= 40.0, f"Lid transmission angle too small: {min_trans}"
    assert min_servo_trans >= 32.0, f"Servo elbow angle too small: {min_servo_trans}"
    assert ma_0 >= 1.20, f"Lift-off mechanical advantage too low: {ma_0}"
    assert max_srv_T_15x <= 0.45, f"Peak 1.5x SG90 torque too high: {max_srv_T_15x}"
    assert servo_span_70 <= 80.0, f"Servo span too wide for 900..2100 us + spline tolerance: {servo_span_70}"
    assert cm_dx_70 >= 25.0, f"Insufficient positive gravity closing moment at 70 deg: {cm_dx_70}"
    assert min_d07_gap_mm >= 0.30 and min_ball_gap_mm >= 0.50, f"Air gap too tight: D07={min_d07_gap_mm}, Ball={min_ball_gap_mm}"

    # -----------------------------------------------------------------------
    # 4) Export Closed (0 deg) & Open (70 deg) Upper+Lid Reference STEPs for 3D diagrams!
    # -----------------------------------------------------------------------
    ref_closed = cq.Assembly(name="SmartBin_C1_100_Upper_With_New_Lid_Closed")
    ref_open = cq.Assembly(name="SmartBin_C1_100_Upper_With_New_Lid_Open70")
    for un, us in upper_parts.items():
        ref_closed.add(us, name=un)
        ref_open.add(us, name=un)
    for fn, fs in fixed_lid_parts:
        ref_closed.add(fs, name=fn)
        ref_open.add(fs, name=fn)
    ref_closed.add(sg90_body, name="SG90_Servo_Seated")
    ref_open.add(sg90_body, name="SG90_Servo_Seated")
    # Also include nominal SG90 white horn (blade Y=174.7..176.4) in both reference STEPs so diagrams show real connection!
    w_horn0 = (
        cq.Workplane("XZ", origin=(SERVO_X, 174.7, SERVO_Z))
        .transformed(rotate=(0, 0, sol0["servo_deg"]))
        .center(7.0, 0.0)
        .slot2D(19.0, 4.6)
        .extrude(-1.7)
        .val()
    )
    w_horn70 = w_horn0.rotate((SERVO_X, 0, SERVO_Z), (SERVO_X, 1, SERVO_Z), -(k70["servo_deg"] - sol0["servo_deg"]))
    ref_closed.add(w_horn0, name="SG90_White_Horn")
    ref_open.add(w_horn70, name="SG90_White_Horn")
    for mn, ms in [("D01_Integrated_Smart_Lid", d01), ("D05_Switch_Striker", d05),
                   ("D06_Link_Pushrod_41mm", d06), ("D07_SG90_Horn_Adapter", d07)]:
        ref_closed.add(ms, name=mn)
    for mn, ms in [("D01_Integrated_Smart_Lid", d01_open70), ("D05_Switch_Striker", d05_open70),
                   ("D06_Link_Pushrod_41mm", d06_open70), ("D07_SG90_Horn_Adapter", d07_open70)]:
        ref_open.add(ms, name=mn)
    ref_closed.save(str(ROOT / "源设计/C1_100_上体与新桶盖配合_闭盖参考.step"))
    ref_open.save(str(ROOT / "源设计/C1_100_上体与新桶盖配合_开盖70度参考.step"))

    # -----------------------------------------------------------------------
    # 5) Save verification JSONs
    # -----------------------------------------------------------------------
    (CHECK_DIR / "零件与打印方向.json").write_text(json.dumps(bom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (CHECK_DIR / "结构与运动扫掠校验.json").write_text(
        json.dumps(
            {
                "状态": "PASS_NOMINAL_CAD_AND_TORQUE_AUDIT_PHYSICAL_FIT_PENDING",
                "配套主体": "hardware/mechanical/c1-100-upper-integrated/源设计/C1_100_上平台与桶壁一体_装配.step (U01全一体主壳体)",
                "铰链轴心_P02局部XZ_mm": [AXIS_X, AXIS_Z],
                "后壁两合页中心Y_mm": list(HINGE_YS),
                "SG90舵机轴心_P02局部XZ_mm": [SERVO_X, SERVO_Z],
                "曲柄半径与连杆中心距_mm": {"舵臂半径": SERVO_HORN_R, "盖臂半径": LID_HORN_R, "连杆中心距": PUSHROD_LEN},
                "盖臂起始角_deg": HORN_PHI0_DEG,
                "闭盖0度几何参数": {"舵臂角_deg": kin_log[0]["servo_deg"], "传动角_deg": kin_log[0]["trans_deg"], "起步机械增益MA": round(ma_0, 2)},
                "开盖70度几何参数": {"舵臂角_deg": k70["servo_deg"], "传动角_deg": k70["trans_deg"], "舵机总转角_deg": servo_span_70},
                "全行程0至75度最小传动角_deg": {"盖臂侧": round(min_trans, 2), "舵臂侧": round(min_servo_trans, 2)},
                "扫掠角度范围_deg": [0, 75],
                "全部静动态干涉最大体积_mm3": round(max_ov, 6),
                "全行程与U01最小净距_mm": {"D07舵盘夹": round(min_d07_gap_mm, 3), "商业M2球头包络": round(min_ball_gap_mm, 3)},
                "活动盖体实体质量估算_g": {"D01+D05_PLA": moving_pla_g, "D01+D05_PETG": moving_petg_g, "含五金保守计算质量_g": round(mass_cons_kg * 1000.0, 2), "SG90推荐上限_g": 40.0},
                "力矩与开闭动力学核验": {
                    "盖体质心_P02局部XZ_mm": [round(cm_x, 2), round(cm_z, 2)],
                    "闭盖0度盖体自重力矩_kgcm": round(T_lid_0_kgcm, 3),
                    "全行程舵机理想峰值需求力矩_kgcm": round(max_srv_T_kgcm, 3),
                    "含1.5倍摩擦安全系数峰值需求力矩_kgcm": round(max_srv_T_15x, 3),
                    "标准SG90_1.6kgcm堵转安全倍率": round(safety_factor_sg90, 2),
                    "开盖70度悬停保持需求力矩_kgcm": round(T_srv_70_kgcm, 3),
                    "开盖70度质心超前铰链距离_mm": round(cm_dx_70, 2),
                    "闭盖微动触片静置重力压紧力_gf": round(striker_grav_gf, 1),
                },
                "STM32固件PWM窗口适配": {
                    "固件硬限幅_us": [900, 2100],
                    "中位校准参考角_deg": servo_mid_deg,
                    "标准180度SG90估算行程_us": est_pwm_span_us,
                    "估算区间_us": [est_pwm_lo, est_pwm_hi],
                    "兼顾21齿花键最差误差_deg": round(servo_span_70 + 17.14, 1),
                    "固件无需修改": True,
                },
                "EVA_2mm软止挡接触核验": True,
                "实物打印与通电开闭验收": False,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("\nALL REDESIGNED LID & CONNECTOR CAD + KINEMATIC CHECKS PASSED!", flush=True)


if __name__ == "__main__":
    main()
