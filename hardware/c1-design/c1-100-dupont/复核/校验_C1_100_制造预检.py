#!/usr/bin/env python3
"""Verify a SmartBin C1 100 mm native board and JLCPCB manufacturing ZIP without writing to EDA."""

import argparse
from collections import Counter
import csv
import importlib.util
import json
import math
from pathlib import Path, PurePosixPath
import re
import sys
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
OLD_98 = WORKSPACE / "c1-98-linked"
OLD_C1 = WORKSPACE / "c1-linked"
MIL = .0254
POSITION_TOLERANCE_MM = .02
BOARD_HOLES = ((6, 6), (94, 6), (6, 94), (94, 94))
REQUIRED_OUTLINE_MM = (100, 100)
PROJECT = "SmartBin_C1_100_Dupont"
ASSUMED_OUTER_COPPER_OZ = 1
MINIMUM_1_OZ_TRACE_MM = .10
J_REFS = {f"J{i}" for i in range(1, 25)}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cam = load("c1_100_legacy_cam", OLD_98 / "复核/校验_C1_98_制造预检.py")
geo = load("c1_100_legacy_geo", OLD_C1 / "复核/核对_C1_铜连通性.py")
clearance = load("c1_100_legacy_clearance", OLD_98 / "复核/核对_C1_98_铜与钻孔净距.py")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def xy_from_origin(point, origin):
    return (point[0] - origin[0], point[1] - origin[1])


def read_connector_expectations(path):
    expected = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            label = f"{row['位号']}.{row['实物针号']}"
            check(label not in expected, f"Duplicate expected connector pad {label}")
            net = row["电气网络"]
            expected[label] = (
                "" if net == "NC" else net,
                (float(row["PCB局部X_mm"]), float(row["PCB局部Y_mm"])),
            )
    check({label.split(".")[0] for label in expected} == J_REFS, "Expected connector reference set differs from J1–J24")
    check(len(expected) == 84 and sum(not pair[0] for pair in expected.values()) == 8, "Expected 84 connector pads, including 8 NC")
    return expected


def native_origin(board):
    capture = board.get("capture", {})
    check(capture.get("projectName") == PROJECT and capture.get("documentType") == "pcb"
          and capture.get("identityVerified") is True, f"Missing verified PCB capture of {PROJECT}")
    points = board["outline"]["points"]
    points_mm = [(x * MIL, y * MIL) for x, y in points]
    x_origin, y_origin = min(p[0] for p in points_mm), min(p[1] for p in points_mm)
    outline = [xy_from_origin(point, (x_origin, y_origin)) for point in points_mm]
    if len(outline) == 5 and math.dist(outline[0], outline[-1]) < .001:
        outline.pop()
    profile_corners = {(0, 0), (100, 0), (0, 100), (100, 100)}
    check(len(outline) == 4 and {tuple(round(v, 2) for v in xy) for xy in outline} == profile_corners,
          f"Expected native 100 × 100 mm rectangle, got {outline}")
    check(all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= .001
              for a, b in zip(outline, outline[1:] + outline[:1])),
          f"Unexpected diagonal PCB edge in {outline}")
    return (x_origin, y_origin)


def native_connectors(board, old_board, expected, origin):
    issues = []
    current = geo.pad_inventory(board, issues, verify_capture=True)
    old = geo.pad_inventory(old_board, issues, verify_capture=True)
    check(not issues, f"Incomplete board pad capture {issues}")
    prior = {label: net for label, (net, _) in old.items() if label.split(".")[0] not in J_REFS}
    current_prior = {label: net for label, (net, _) in current.items() if label.split(".")[0] not in J_REFS}
    check(prior == current_prior, "Non-J device net or pad inventory changed relative to verified C1_98")
    actual = {label: entry for label, entry in current.items() if label.split(".")[0] in J_REFS}
    check(actual.keys() == expected.keys(), "Native connector pad names differ from pinout table")
    max_delta = 0.0
    for label, (target_net, target_center) in expected.items():
        net, pad = actual[label]
        point = xy_from_origin((pad["x"] * MIL, pad["y"] * MIL), origin)
        delta = math.dist(point, target_center)
        max_delta = max(max_delta, delta)
        check(net == target_net, f"{label}: expected {target_net!r}, native board has {net!r}")
        check(delta <= POSITION_TOLERANCE_MM, f"{label}: {delta:.4f} mm placement delta exceeds tolerance")
        check(pad.get("layer") == 12 and pad.get("metallization") is True and pad["hole"][0] == "ROUND",
              f"{label}: expected round plated through-hole pad")
    return {
        "passed": True,
        "connector_count": len(J_REFS),
        "verified_connector_pads": len(actual),
        "verified_connector_nc": sum(not net for net, _ in expected.values()),
        "other_pads_match_c1_98": len(prior),
        "max_position_delta_mm": round(max_delta, 6),
    }


def native_slots(board, origin):
    slots = {}
    for component in board["components"]:
        for pad in component["pads"]:
            hole = pad.get("hole") or ()
            if not hole or hole[0] != "SLOT":
                continue
            label = f"{component['designator']}.{pad['padNumber']}"
            check(pad["metallization"] is True and pad["layer"] == 12, f"Expected plated slot {label}")
            drilled = geo.pad_hole(pad, geo.xy(pad), pad["rotation"])
            check(len(drilled.points) == 2, f"Unsupported slot {label}")
            ((x0, y0), (x1, y1)) = drilled.points
            center = xy_from_origin(((x0 + x1) * MIL / 2, (y0 + y1) * MIL / 2), origin)
            slots[label] = {"center": center, "size": (hole[1] * MIL, hole[2] * MIL),
                            "axis_angle_deg": math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180}
    check(len(slots) == 16 and Counter(label.split(".")[0] for label in slots) == {"M04": 8, "M06": 8},
          f"Unexpected native plated slot inventory {list(slots)}")
    return slots


def check_copper_clearance(board, origin):
    result = clearance.audit(board)
    # The C1_98 geometry checker hardcodes its old four mounting-hole coordinates.
    # Keep its independent drilled/copper checks, and remeasure this revision's NPTHs.
    kind = "copper_to_npth"
    result["minima"].pop(kind, None)
    result["failures"].pop(kind, None)
    result["failure_counts"].pop(kind, None)
    discrepancies = []
    nearest = None
    minimum_mm = .20
    elements = clearance.inventory(board)
    for index, center in enumerate(BOARD_HOLES, 1):
        native = tuple((coordinate + zero) / MIL for coordinate, zero in zip(center, origin))
        hole = clearance.geo.Shape((native,), 1.6 / MIL)
        for net, item in elements:
            if clearance.box_gap(item.bounds, hole.bounds) > 165:
                continue
            gap = min(clearance.shape_gap(copper, hole) for copper in item.solids) * MIL
            witness = {"gap_mm": round(gap, 6), "minimum_mm": minimum_mm,
                       "objects": [item.name, f"MH{index}"], "nets": [net, ""]}
            if nearest is None or gap < nearest["gap_mm"]:
                nearest = witness
            if gap < minimum_mm - 1e-7:
                discrepancies.append(witness)
    if nearest is not None:
        result["minima"][kind] = nearest
    if discrepancies:
        result["failures"][kind] = sorted(discrepancies, key=lambda item: item["gap_mm"])
        result["failure_counts"][kind] = len(discrepancies)
    result["passed"] = result["pass_all_thresholds"] = not bool(result["failures"])
    return result


def check_profile(text):
    contours = cam.gerber_contours(text)
    check(len(contours) in (1, 5), f"Unexpected Gerber outline contour count {len(contours)}")
    outer_candidates = [path for path in contours if len(path) == 5]
    check(len(outer_candidates) == 1, "Could not identify the unique rectangular outer profile")
    outer = outer_candidates[0]
    origin = min(x for x, _ in outer), min(y for _, y in outer)
    corners = [(0, 0), (100, 0), (100, 100), (0, 100)]
    normalized = [xy_from_origin(point, origin) for point in outer]
    check(all(any(cam.xy_near(a, b) for a in normalized[:-1]) for b in corners), f"Bad outer profile {normalized}")
    check(all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= .001
              for a, b in zip(normalized, normalized[1:])), "Diagonal Gerber board edge")
    holes = []
    for ring in contours:
        if ring is outer:
            continue
        check(len(ring) >= 33, "Too few segments for a circular mounting cutout")
        center = tuple((max(values) + min(values)) / 2 for values in zip(*ring))
        check(all(abs(math.dist(center, v) - 1.6) <= cam.RADIUS_TOL_MM for v in ring[:-1]),
              f"Mounting cutout is not Ø3.2 mm at {center}")
        angles = [math.atan2(y - center[1], x - center[0]) for x, y in ring]
        turns = [math.remainder(b - a, math.tau) for a, b in zip(angles, angles[1:])]
        check((all(0 < t < .21 for t in turns) or all(-.21 < t < 0 for t in turns))
              and math.isclose(abs(sum(turns)), math.tau, abs_tol=1e-6),
              f"Mounting cutout contour does not travel around the full circle at {center}")
        holes.append((xy_from_origin(center, origin), 3.2))
    return origin, holes


def flashes(text):
    fmt = cam.GERBER_FORMAT.search(text)
    scale = (10 ** int(fmt[2]), 10 ** int(fmt[4]))
    found = []
    dark = True
    current = [None, None]
    for match in re.finditer(r"%(LPD|LPC)\*%|(?:G0[123])?(X-?\d+)?(Y-?\d+)?D0([123])\*", text):
        if match[1] is not None:
            dark = match[1] == "LPD"
            continue
        if match[2] is not None:
            current[0] = int(match[2][1:]) / scale[0]
        if match[3] is not None:
            current[1] = int(match[3][1:]) / scale[1]
        if match[4] == "3" and dark and current[0] is not None and current[1] is not None:
            found.append(tuple(current))
    return found


def check_archive(path, board, native_datum, endpoint_expectations):
    with ZipFile(path) as archive:
        check(archive.testzip() is None, "A ZIP file CRC check failed")
        members = {}
        for info in archive.infolist():
            name = PurePosixPath(info.filename)
            check(not name.is_absolute() and ".." not in name.parts and "\\" not in info.filename,
                  f"Unsafe archive entry {info.filename}")
            if info.is_dir():
                continue
            leaf = name.name.lower()
            check(leaf not in members, f"Duplicate archive member {info.filename}")
            members[leaf] = info
        layer_contents = {}
        layer_names = {}
        required_layers = {**cam.REQUIRED_LAYERS, ".gbo": "BottomSilkscreenLayer"}
        for extension, layer in required_layers.items():
            found = [info for leaf, info in members.items() if leaf.endswith(extension)]
            check(len(found) == 1, f"Expected one {extension}, found {len(found)}")
            text = archive.read(found[0]).decode("utf-8-sig")
            check(f"G04 Layer: {layer}*" in text and re.search(r"M02\*\s*$", text)
                  and cam.GERBER_FORMAT.search(text) and "%MOMM*%" in text,
                  f"Unrecognized Gerber file {found[0].filename}")
            if extension in (".gtl", ".gbl", ".gts", ".gbs"):
                check(re.search(r"(?:X-?\d+|Y-?\d+)D0[13]\*", text),
                      f"No supported plotting operations in required layer {found[0].filename}")
            layer_contents[extension] = text
            layer_names[extension] = found[0].filename
        origin, cutouts = check_profile(layer_contents[".gko"])

        connector_flash_counts = {}
        for extension in (".gtl", ".gbl"):
            coordinates = [xy_from_origin(flash, origin) for flash in flashes(layer_contents[extension])]
            missing_flashes = [label for label, (_, center) in endpoint_expectations.items()
                               if not any(cam.xy_near(center, flash) for flash in coordinates)]
            check(not missing_flashes, f"{extension} lacks positive connector pad flashes: {missing_flashes}")
            connector_flash_counts[extension] = len(endpoint_expectations)

        via_subset = None
        pth_round = None
        npth_round = []
        pth_slots = None
        for name, info in members.items():
            if not name.endswith(".drl"):
                continue
            plated, raw_round, raw_slots = cam.read_excellon(archive.read(info).decode("utf-8-sig"))
            normalized_round = [(xy_from_origin(hit, origin), size) for hit, size in raw_round]
            normalized_slots = [{**slot, "center_mm": xy_from_origin(slot["center_mm"], origin)} for slot in raw_slots]
            if name == "drill_pth_through.drl":
                check(plated and bool(normalized_round), "Expected plated round holes in Drill_PTH_Through.DRL")
                pth_round, pth_slots = normalized_round, normalized_slots
            elif name == "drill_pth_through_via.drl":
                check(plated and not normalized_slots, "Via subset must contain only plated round drills")
                via_subset = normalized_round
            else:
                check(not plated and not normalized_slots, f"Unexpected drill entry {info.filename}")
                npth_round.extend(normalized_round)
        check(pth_round is not None, "Missing Drill_PTH_Through.DRL")
        pads, vias = cam.native_round_drills(board)
        check(all(not any(cam.xy_near(center, hit) for hit, _ in pth_round) for center in BOARD_HOLES),
              "A mechanical mounting hole appears in the PTH drill list")
        def normalized_hits(hits):
            return [(name, xy_from_origin(center, native_datum), diameter) for name, center, diameter in hits]
        cam.check_round_drills("Drill_PTH_Through.DRL", pth_round, normalized_hits(pads + vias))
        if via_subset is not None:
            cam.check_round_drills("Drill_PTH_Through_Via.DRL", via_subset, normalized_hits(vias))
        materialized_slots = cam.check_slots(pth_slots, native_slots(board, native_datum))
        hole_method = "Gerber profile cutouts" if cutouts else "NPTH Excellon"
        check(not (cutouts and npth_round), "Mounting holes are reported as both profile cutouts and NPTH drills")
        cam.check_round_drills(hole_method, cutouts or npth_round,
                               [(f"MH{i}", center, 3.2) for i, center in enumerate(BOARD_HOLES, 1)])
        return {
            "passed": True, "required_layers": layer_names, "board_outline_mm": REQUIRED_OUTLINE_MM,
            "observed_gerber_origin_mm": origin, "mounting_hole_method": hole_method,
            "mounting_holes_board_relative_mm": [{"center": xy, "diameter": 3.2} for xy in BOARD_HOLES],
            "plated_rounds": len(pth_round), "component_rounds": len(pads), "vias": len(vias),
            "plated_slots": len(materialized_slots), "slots": materialized_slots,
            "positive_connector_pad_flashes": connector_flash_counts,
            "via_subset_present": via_subset is not None,
        }


def strict_drc(path):
    data = cam.open_json(path)
    result = data.get("result", data)
    violations = result.get("violations")
    check(isinstance(violations, list) and result.get("passed") is True and not violations,
          f"Native DRC did not pass with an empty violations list (top-level groups: {len(violations or [])})")
    check((result.get("nativeResult") or {"passed": True}).get("passed") is True,
          "Normalized DRC conflicts with native DRC")
    return {"passed": True, "reported_violations": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, required=True, help="Identity-verified final native copper dump")
    parser.add_argument("--drc", type=Path, required=True, help="Strict native DRC output from the same saved project")
    parser.add_argument("--gerber", type=Path, required=True, help="One-click manufacturing ZIP from the same saved project")
    parser.add_argument("--out", type=Path, help="Write the manufacturing result to this JSON")
    parser.add_argument("--pins", type=Path, default=ROOT / "PCB设计输入/C1_100_杜邦接口针序.csv")
    parser.add_argument("--old-dump", type=Path, default=OLD_98 / ".easyeda/最终_完整回读.json")
    args = parser.parse_args()
    report = {"expected_project": PROJECT, "planned_outer_copper_oz": ASSUMED_OUTER_COPPER_OZ,
              "scope": "PCB artwork, drill agreement, pad nets, copper trace widths, copper and drill spacing, "
                       "and same-net tracks/vias; "
                       "thickness is selected at ordering, and no functional or material testing was performed.",
              "input_files": {}, "checks": {}}
    checks = report["checks"]
    try:
        for key in ("dump", "drc", "gerber", "pins", "old_dump"):
            report["input_files"][key] = cam.describe_file(getattr(args, key))
        board = cam.open_json(args.dump)
        origin = native_origin(board)
        old = cam.open_json(args.old_dump)
        endpoints = read_connector_expectations(args.pins)
        actions = {
            "native_connectors": lambda: native_connectors(board, old, endpoints, origin),
            "native_copper_widths": lambda: cam.check_snapshot_copper(board, REQUIRED_OUTLINE_MM, MINIMUM_1_OZ_TRACE_MM),
            "native_copper_drill_clearances": lambda: check_copper_clearance(board, origin),
            "native_drc": lambda: strict_drc(args.drc),
            "gerber_layers_and_drills": lambda: check_archive(args.gerber, board, origin, endpoints),
            "track_via_connectivity": lambda: geo.validate(board, None, {}),
        }
        for name, action in actions.items():
            checks[name] = cam.run_check(action)
        report["passed"] = all(result["passed"] is True for result in checks.values())
    except (KeyError, OSError, TypeError, ValueError, BadZipFile) as error:
        report["passed"] = False
        report["fatal_error"] = str(error)
    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(payload)
        print(json.dumps({"passed": report["passed"], "output": str(args.out),
                          "checks": {key: item["passed"] for key, item in checks.items()}}, ensure_ascii=False))
    else:
        print(payload, end="")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
