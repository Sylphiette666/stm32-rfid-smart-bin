"""Build the single-piece P02-to-SG90 support and check its nominal fit."""

import json
from math import acos, atan2, cos, degrees, hypot, radians, sin
from pathlib import Path

import cadquery as cq
import trimesh


OUT = Path(__file__).resolve().parent
PARTS = OUT.parent
PLATFORM_TOP = 5.0
PRINT_FACE = 197.0
BASE_HOLES = (40.0, 70.0)
BASE_Y = 180.0
BASE_TRAVEL = 2.0
SERVO_X, SERVO_Z = 5.0, 185.0
HINGE_X = 46.5
BODY_LENGTH, BODY_HEIGHT = 23.0, 12.3
EAR_PITCH = 27.5
BODY_X = 10.8
EAR_Y = 169.0
BALL_Y = 179.0
WINDOW_LENGTH, WINDOW_HEIGHT = 24.4, 13.6


def box(x0, y0, z0, x1, y1, z1):
    start = cq.Vector(x0, y0, z0)
    return cq.Solid.makeBox(x1-x0, y1-y0, z1-z0, start)


def cylinder(point, diameter, length, axis):
    return cq.Solid.makeCylinder(diameter/2, length, cq.Vector(*point), cq.Vector(*axis))


def xz_prism(profile, y0, y1):
    wire = cq.Wire.makePolygon([(x, y0, z) for x, z in profile], close=True)
    return cq.Solid.extrudeLinear(wire, [], cq.Vector(0, y1-y0, 0))


def loft_rectangles(sections):
    wires = []
    for y, x0, z0, x1, z1 in sections:
        wires.append(cq.Wire.makePolygon(
            [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], close=True,
        ))
    return cq.Solid.makeLoft(wires, ruled=True)


def base_slot(x):
    y0, y1 = BASE_Y-BASE_TRAVEL, BASE_Y+BASE_TRAVEL
    web = box(x-1.75, y0, 4, x+1.75, y1, 11)
    ends = [cylinder((x, y, 4), 3.5, 7, (0, 0, 1)) for y in (y0, y1)]
    return web.fuse(*ends).clean()


def ear_slot(x, window_edge):
    # Each slot opens into the U-shaped saddle. The pad retains full
    # thickness above, below and on the outside of each SG90 ear.
    lo, hi = sorted((x, window_edge))
    return box(lo, 163, SERVO_Z-1.25, hi, 170, SERVO_Z+1.25).fuse(
        cylinder((x, 163, SERVO_Z), 2.5, 7, (0, 1, 0)),
    )


def build():
    # Two low screw pads and a rear web replace the tray and P03 foot.
    foot = box(33, 189, PLATFORM_TOP, 77, PRINT_FACE, 10)
    pads = [box(x-6.5, 173.5, PLATFORM_TOP, x+6.5, 191, 10) for x in BASE_HOLES]
    # An open triangle replaces the 60 mm wide full-height backplate.
    main = xz_prism([(33, 9), (44, 9), (36, 166), (24, 169)], 187, PRINT_FACE)
    brace = xz_prism([(66, 9), (76, 9), (35, 145), (27, 147)], 190, PRINT_FACE)
    beam = loft_rectangles([
        (164, -10.5, 174, 34.0, 178.6),
        (174, -10.5, 169, 34.0, 178.6),
        (186, -10.5, 162, 35.0, 176),
        (PRINT_FACE, -10.5, 160, 36.0, 175),
    ])
    left = loft_rectangles([
        (164, -10.5, 174.5, -0.5, 193.5),
        (169, -10.5, 174, -0.5, 193.5),
        (179, -10.5, 168, -7.1, 192.5),
        (PRINT_FACE, -10.5, 162, -7.1, 190),
    ])
    right = loft_rectangles([
        (164, 22.1, 174.5, 34.0, 193.5),
        (169, 22.1, 174, 34.0, 193.5),
        (179, 28.8, 168, 34.0, 192.5),
        (PRINT_FACE, 28.8, 162, 36.0, 190),
    ])
    # Small buttresses distribute the mast load into the two screw pads.
    roots = [
        loft_rectangles([
            (182.5, x-4.7, 9, x+4.7, 10.5),
            (190.0, x-5.5, 9, x+5.5, 19.0),
            (PRINT_FACE, x-5.5, 9, x+5.5, 24.0),
        ])
        for x in BASE_HOLES
    ]
    mount = foot.fuse(*pads, main, brace, beam, left, right, *roots)
    left_edge = BODY_X-WINDOW_LENGTH/2
    right_edge = BODY_X+WINDOW_LENGTH/2
    mouth = box(left_edge, 163, SERVO_Z-WINDOW_HEIGHT/2, right_edge, 198, 200)
    # Clear a straight screwdriver path and allow the ear pads to approach
    # their seating plane from the open side of the saddle.
    ear_centres = (BODY_X-EAR_PITCH/2, BODY_X+EAR_PITCH/2)
    relief = box(-5.9, EAR_Y, 180.6, 27.5, 198, 190.0)
    tool_paths = [
        cylinder((x, EAR_Y, SERVO_Z), 7.2, 29, (0, 1, 0)) for x in ear_centres
    ]
    for x in BASE_HOLES:
        tool_paths.append(box(x-4.5, BASE_Y-BASE_TRAVEL, 10,
                              x+4.5, BASE_Y+BASE_TRAVEL, 30))
        tool_paths.extend(
            cylinder((x, BASE_Y+y, 10), 9, 20, (0, 0, 1))
            for y in (-BASE_TRAVEL, BASE_TRAVEL)
        )
    return mount.cut(
        mouth, relief, *tool_paths, *[base_slot(x) for x in BASE_HOLES],
        ear_slot(ear_centres[0], left_edge), ear_slot(ear_centres[1], right_edge),
    ).clean()


def load(path):
    return cq.importers.importStep(str(path)).val()


def overlap(first, second):
    a, b = first.BoundingBox(), second.BoundingBox()
    for axis in "xyz":
        lower = max(getattr(a, axis+"min"), getattr(b, axis+"min"))
        upper = min(getattr(a, axis+"max"), getattr(b, axis+"max"))
        if upper - lower < 1e-6:
            return 0.0
    return first.intersect(second).Volume()


def sphere_at(point, radius):
    return cq.Solid.makeSphere(radius, cq.Vector(*point), angleDegrees1=-90)


def capsule(start, end, radius):
    a, b = cq.Vector(*start), cq.Vector(*end)
    return (
        cq.Solid.makeCylinder(radius, (b-a).Length, a, (b-a).normalized()),
        sphere_at(start, radius), sphere_at(end, radius),
    )


def kinematics(lid_angle):
    phi = radians(20+lid_angle)
    lid_x, lid_z = HINGE_X+20*cos(phi), SERVO_Z+20*sin(phi)
    dx, dz = lid_x-SERVO_X, lid_z-SERVO_Z
    distance = hypot(dx, dz)
    theta = atan2(dz, dx) + acos((distance**2+20**2-50**2)/(40*distance))
    servo_x, servo_z = SERVO_X+20*cos(theta), SERVO_Z+20*sin(theta)
    rod_angle = atan2(lid_z-servo_z, lid_x-servo_x)
    return theta, rod_angle, (servo_x, BALL_Y, servo_z), (lid_x, BALL_Y, lid_z)


def verify(mount):
    assert mount.isValid() and len(mount.Solids()) == 1
    upper = load(PARTS/"integrated-pla-20261104/step/UPPER_INTEGRATED.step")
    lid_directory = PARTS/"lid-fine-20261103/step"
    lid_parts = [load(lid_directory/f"{p}_ASSEMBLY.step")
                 for p in ("L01_LIGHT_LID", "L03_LINK_ARM")]
    body = box(BODY_X-BODY_LENGTH/2, EAR_Y-17, SERVO_Z-BODY_HEIGHT/2,
               BODY_X+BODY_LENGTH/2, EAR_Y, SERVO_Z+BODY_HEIGHT/2)
    ear_envelope = box(BODY_X-16, EAR_Y, SERVO_Z-2.5,
                       BODY_X+16, EAR_Y+2.5, SERVO_Z+2.5)
    shaft_boss = cylinder((SERVO_X, EAR_Y, SERVO_Z), 7, 10, (0, 1, 0))
    for distance in range(45):
        for piece in (body, ear_envelope, shaft_boss):
            assert overlap(piece.translate((0, distance, 0)), mount) < .002, (
                "nominal servo insertion", distance,
            )
    ears = (BODY_X-EAR_PITCH/2, BODY_X+EAR_PITCH/2)
    for x in ears:
        shank = cylinder((x, 162, SERVO_Z), 2, 10, (0, 1, 0))
        tool = cylinder((x, EAR_Y+.01, SERVO_Z), 7, 25, (0, 1, 0))
        assert overlap(shank, mount) < .002, ("M2 shank", x)
        assert overlap(tool, mount) < .002, ("M2 tool path", x)
    poses = []
    for delta_y in (-BASE_TRAVEL, 0, BASE_TRAVEL):
        shifted = mount.translate((0, delta_y, 0))
        assert overlap(shifted, upper) < .02, ("platform / upper body", delta_y)
        for x in BASE_HOLES:
            bolt = cylinder((x, BASE_Y, 1), 3, 14, (0, 0, 1))
            washer = cylinder((x, BASE_Y, 10.005), 9, 12, (0, 0, 1))
            assert overlap(bolt, shifted) < .002, ("M3 shank", x, delta_y)
            assert overlap(washer, shifted) < .002, ("M3 washer / head access", x, delta_y)
        for q in range(0, 71, 2):
            theta, rod_angle, servo_ball, lid_ball = kinematics(q)
            assert abs(hypot(lid_ball[0]-servo_ball[0], lid_ball[2]-servo_ball[2])-50) < 1e-6
            rod = capsule(servo_ball, lid_ball, 4)
            # Check a nominal 5 mm wide crank between the shaft and ball.
            crank = capsule((SERVO_X, BALL_Y-1, SERVO_Z),
                            (servo_ball[0], BALL_Y-1, servo_ball[2]), 2.5)
            for piece in (*rod, *crank):
                assert overlap(piece, shifted) < .002, ("linkage", q, delta_y)
            for piece in lid_parts:
                moving = piece.rotate((HINGE_X, 0, SERVO_Z), (HINGE_X, 1, SERVO_Z), -q)
                assert overlap(moving, shifted) < .002, ("lid / L03", q, delta_y)
            if delta_y == 0:
                poses.append({"lid_deg": q, "servo_arm_deg": round(degrees(theta), 3),
                              "rod_deg": round(degrees(rod_angle), 3),
                              "servo_ball_mm": list(servo_ball), "lid_ball_mm": list(lid_ball)})
    assert all(a["servo_arm_deg"] < b["servo_arm_deg"] for a, b in zip(poses, poses[1:]))
    previous = sum(
        load(PARTS/"step"/f"{name}.step").Volume()
        for name in ("P03_servo_adjustable_stand", "P04_servo_adjustable_tray")
    ) + sum(
        trimesh.load_mesh(PARTS/"sg90-p03-adapter-20261130"/f"{name}.stl").volume
        for name in ("A01_P03_offset_base", "A02_SG90_sliding_seat")
    )
    return {
        "status": "PASS_NOMINAL_CAD",
        "reference": "P02: X toward lid front, Y outward at servo side, Z up",
        "servo_housing_mm": [BODY_LENGTH, BODY_HEIGHT],
        "assumed_shaft_offset_from_housing_center_mm": round(SERVO_X-BODY_X, 3),
        "servo_ear_pitch_mm": EAR_PITCH,
        "servo_ear_plane_y_mm": EAR_Y,
        "nominal_linkage_plane_y_mm": BALL_Y,
        "servo_axis_xz_mm": [SERVO_X, SERVO_Z],
        "lid_hinge_axis_xz_mm": [HINGE_X, SERVO_Z],
        "mounting_holes_xy_mm": [[x, BASE_Y] for x in BASE_HOLES],
        "mounting_travel_y_mm": [-BASE_TRAVEL, BASE_TRAVEL],
        "mounting_tool_clearance_diameter_mm": 9,
        "insertion_envelope_ear_mm": [32, 2.5, 5],
        "insertion_sample_step_mm": 1,
        "sampled_poses": poses,
        "checked_mount_y_offsets_mm": [-BASE_TRAVEL, 0, BASE_TRAVEL],
        "solid_volume_mm3": round(mount.Volume(), 1),
        "old_four_piece_solid_volume_mm3": round(previous, 1),
        "solid_volume_reduction_percent": round(100*(1-mount.Volume()/previous), 1),
        "physical_assembly_or_load_verified": False,
    }


def export(mount):
    assembly = OUT/"P03_SG90_INTEGRATED.step"
    cq.exporters.export(mount, str(assembly))
    assert load(assembly).isValid()
    # The broad outer truss face contacts the bed. The print X axis follows
    # assembly X, print Y follows assembly Z, and height increases inward.
    pose = mount.rotate((0, 0, 0), (1, 0, 0), -90)
    bounds = pose.BoundingBox()
    pose = pose.translate((-bounds.xmin, -bounds.ymin, -bounds.zmin))
    stl = OUT/"P03_SG90_INTEGRATED_PRINT.stl"
    cq.exporters.export(pose, str(stl), tolerance=.012, angularTolerance=.06)
    mesh = trimesh.load_mesh(stl)
    assert mesh.is_watertight and len(mesh.split()) == 1
    assert abs(mesh.volume/mount.Volume()-1) < .002
    return {"print_bounding_box_mm": mesh.extents.round(3).tolist(),
            "print_mesh_watertight": True, "print_mesh_connected_components": 1}


if __name__ == "__main__":
    mount = build()
    report = verify(mount)
    report.update(export(mount))
    (OUT/"cad-check.json").write_text(json.dumps(report, indent=2)+"\n")
