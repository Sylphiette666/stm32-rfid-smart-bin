#!/usr/bin/env python3
"""核对 C1 PCB 回读和嘉立创 EDA 官方制造导出。仅使用 Python 标准库。"""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import sys
from zipfile import BadZipFile, ZipFile


PRIOR_DIR = Path(__file__).resolve().parents[2] / "c1-linked"
DESIGN_DIR = PRIOR_DIR / "PCB设计输入"
OLD_BOARD = PRIOR_DIR / ".easyeda/C1-assembly/pcb_release.json"
COMPACT_DIMS = (98, 98)
COMPACT_HOLES = ((6, 6), (92, 6), (6, 92), (92, 92))
MIL_MM = 0.0254
XY_TOL_MM = 0.02
RADIUS_TOL_MM = 0.005
SLOT_SIZES = {"M04": (1.1, 3.4), "M06": (1.1, 2.4)}
REQUIRED_LAYERS = {
    ".gtl": "TopLayer",
    ".gbl": "BottomLayer",
    ".gts": "TopSolderMaskLayer",
    ".gbs": "BottomSolderMaskLayer",
    ".gto": "TopSilkscreenLayer",
    ".gko": "BoardOutlineLayer",
}
GERBER_FORMAT = re.compile(r"%FSLAX([0-9])([0-9])Y([0-9])([0-9])\*%")
OUTLINE_MOVE = re.compile(r"(?:G01)?X(-?\d+)Y(-?\d+)D0([12])")
DRILL_COORD = r"X([+-]?[\d.]+)Y([+-]?[\d.]+)"


def positive_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def xy_near(a, b, tol=XY_TOL_MM):
    return math.dist(a, b) <= tol


def open_json(path):
    result = json.loads(path.read_bytes())
    if not isinstance(result, dict):
        raise ValueError(f"JSON 顶层应为对象：{path}")
    return result


def describe_file(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": str(path.resolve()), "sha256": digest.hexdigest()}


def read_sources(electrical, physical):
    board = electrical["board"]
    origin_x, origin_y = board["mechanical_xy_origin"]

    def board_xy(xy):
        return tuple(round(a - b, 5) for a, b in zip(xy, (origin_x, origin_y)))

    expected = {}
    for item in electrical["parts"] + electrical["ports"]:
        ref = item["ref"]
        if ref in expected or not item["pins"]:
            raise ValueError(f"电气输入位号重复或无引脚：{ref}")
        expected[ref] = item["pins"]

    modules = physical["modules"]
    if set(modules) != set(electrical["modules"]):
        raise ValueError("电气输入和实物模块表的模块位号不同")
    slots = {}
    for ref, module in modules.items():
        if ref in expected:
            raise ValueError(f"模块位号重复：{ref}")
        pins = {}
        for pad in module["pads"]:
            pin, net, intent = (pad[key] for key in ("position", "net", "intent"))
            if pin in pins or intent != ("connect" if net else "nc"):
                raise ValueError(f"模块焊盘位号重复，或电气意图待核实：{ref}.{pin}")
            pins[pin] = net
            if ref in SLOT_SIZES and pin.startswith("R"):
                slots[f"{ref}.{pin}"] = {
                    "center": board_xy(pad["on_chassis_xy_mm"]),
                    "size": SLOT_SIZES[ref],
                }
        expected[ref] = pins

    holes = [board_xy(xy) for xy in board["motherboard_holes_mechanical_xy"]]
    if (
        len(expected) != 126
        or len(holes) != 6
        or len(slots) != 16
        or tuple(board["xy_mm"]) != (156, 126)
        or board["hole_diameter_candidate_mm"] != 3.2
    ):
        raise ValueError("设计输入与 C1 的 126 器件、156×126 轮廓、6 孔、16 槽基准不一致")
    return expected, tuple(board["xy_mm"]), holes, slots


def compact_slot_expectations(old_board, placements, old_slots):
    centers = {record["ref"]: record for record in placements["components"]}
    parts = {record["designator"]: record for record in old_board["components"]}
    answer = {}
    for label, expected in old_slots.items():
        ref, pin = label.split(".")
        old = parts[ref]
        new = centers[ref]
        if old["layer"] != 1 or new["layer"] != 1:
            raise ValueError(f"{ref} 的插件母座必须位于元件面")
        angle = math.radians(new["rotation"] - old["rotation"])
        old_x, old_y = old["x"] * MIL_MM, old["y"] * MIL_MM
        offset_x, offset_y = (expected["center"][0] - old_x, expected["center"][1] - old_y)
        center = (
            new["x"] * MIL_MM + offset_x * math.cos(angle) - offset_y * math.sin(angle),
            new["y"] * MIL_MM + offset_x * math.sin(angle) + offset_y * math.cos(angle),
        )
        old_pad = next(pad for pad in old["pads"] if pad["padNumber"] == pin)
        axis = (old_pad["rotation"] + old_pad["holeRotation"] + math.degrees(angle)) % 180
        answer[label] = {"center": center, "axis_angle_deg": axis, "size": expected["size"]}
    return answer


def check_pads(snapshot, expected, slots):
    components = snapshot.get("components")
    if not isinstance(components, list):
        raise ValueError("PCB 回读缺少 components，请使用 easyeda pcb dump --include-copper")
    problems = []
    observed = {}
    for component in components:
        ref = component.get("designator")
        if not ref or ref in observed:
            problems.append({"duplicate_or_empty_designator": ref})
            continue
        observed[ref] = component

    for ref in sorted(set(expected) ^ set(observed)):
        problems.append({"missing_component" if ref in expected else "extra_component": ref})
    nc = []
    for ref in sorted(set(expected) & set(observed)):
        component = observed[ref]
        if not isinstance(component.get("pads"), list) or component.get("padFailures"):
            problems.append({"unknown_pad_inventory": ref, "failures": component.get("padFailures")})
            continue
        actual = {}
        for pad in component["pads"]:
            number = pad.get("padNumber")
            pin = f"{ref}.{number}"
            if not isinstance(number, str) or not number or number in actual:
                problems.append({"duplicate_or_empty_pad": pin})
                continue
            if "net" not in pad or pad["net"] is not None and not isinstance(pad["net"], str):
                problems.append({"unknown_pad_net": pin})
                continue
            actual[number] = pad["net"] or None
            if pin in slots:
                center = [pad[axis] * MIL_MM for axis in ("x", "y")]
                if not xy_near(center, slots[pin]["center"]):
                    problems.append({
                        "slot_pad": pin,
                        "expected_center_mm": slots[pin]["center"],
                        "actual_center_mm": center,
                    })
        for number, expected_net in expected[ref].items():
            pin = f"{ref}.{number}"
            if number not in actual:
                problems.append({"missing_pad": pin})
            elif actual[number] != expected_net:
                problems.append({
                    "pad": pin, "expected_net": expected_net, "actual_net": actual[number],
                })
            elif expected_net is None:
                nc.append(pin)
        for number in sorted(set(actual) - set(expected[ref])):
            problems.append({"extra_pad": f"{ref}.{number}"})

    return {
        "passed": not problems,
        "expected_components": len(expected),
        "observed_components": len(components),
        "expected_pads": sum(len(pins) for pins in expected.values()),
        "expected_nc": sum(net is None for pins in expected.values() for net in pins.values()),
        "verified_module_nc_count": sum(pin.startswith("M") for pin in nc),
        "verified_nc": nc,
        "problems": problems,
    }


def check_snapshot_copper(snapshot, dimensions, min_trace_mm):
    copper = snapshot.get("copper")
    if not isinstance(copper, dict):
        raise ValueError("PCB 回读缺少 copper，请用 --include-copper")
    availability = copper.get("availability", {})
    problems = []
    measured_widths = []
    if snapshot.get("copperLayers") != 2:
        problems.append({"expected_copper_layers": 2, "actual": snapshot.get("copperLayers")})
    outline = snapshot.get("outline") or {}
    outline_size = None
    if outline.get("source") != "polygon" or len(outline.get("points") or []) < 3:
        problems.append({"native_outline": "无法验证真实外框中心线"})
    else:
        # The native rendered bbox includes the board outline stroke.
        outline_size = [(max(axis) - min(axis)) * MIL_MM for axis in zip(*outline["points"])]
        if not xy_near(outline_size, dimensions):
            problems.append({"expected_outline_mm": dimensions, "native_outline_mm": outline_size})
    for category in ("routing", "vias", "pours", "poured", "regions", "fills"):
        if availability.get(category) != "available":
            problems.append({"unavailable_copper_category": category, "status": availability.get(category)})
    if copper.get("arcsAvailable") is not True:
        problems.append({"unavailable_track_arcs": copper.get("arcsAvailable")})
    rules = snapshot.get("rules", {})
    native_min = None
    if (
        rules.get("source") == "live"
        and "trackWidthMin" in (rules.get("measured") or [])
        and positive_number(rules.get("trackWidthMinMil"))
    ):
        native_min = rules["trackWidthMinMil"] * MIL_MM
    min_width = max((value for value in (native_min, min_trace_mm) if value is not None), default=None)
    if min_width is None:
        problems.append({"minimum_trace_width": "未获得实测原生规则，缺少 --min-trace-mm"})

    for category in ("lines", "arcs"):
        items = copper.get(category)
        if not isinstance(items, list):
            problems.append({"missing_track_inventory": category})
            continue
        for item in items:
            if item.get("layer") not in (1, 2):
                continue
            width = item.get("lineWidth")
            if not positive_number(width) or item.get("lineWidthAvailability", "available") != "available":
                problems.append({"unknown_trace_width": item.get("primitiveId"), "net": item.get("net")})
                continue
            width_mm = width * MIL_MM
            measured_widths.append(width_mm)
            # CLI 规则字段按 0.01 mil 量化，容差取该量化精度。
            if min_width is not None and width_mm + 0.000254 < min_width:
                problems.append({
                    "undersize_trace": item.get("primitiveId"),
                    "net": item.get("net"), "width_mm": round(width_mm, 6),
                })
    if not measured_widths:
        problems.append({"observed_copper_tracks": 0})
    return {
        "passed": not problems,
        "copper_layers": snapshot.get("copperLayers"),
        "native_outline_polygon_size_mm": outline_size,
        "min_required_trace_mm": min_width,
        "native_rule_min_trace_mm": native_min,
        "requested_min_trace_mm": min_trace_mm,
        "measured_copper_tracks": len(measured_widths),
        "min_observed_trace_mm": round(min(measured_widths), 6) if measured_widths else None,
        "problems": problems,
    }


def gerber_contours(text):
    fmt = GERBER_FORMAT.search(text)
    if fmt is None or "%MOMM*%" not in text:
        raise ValueError("GKO 缺少绝对公制坐标格式")
    scale_x = 10 ** int(fmt[2])
    scale_y = 10 ** int(fmt[4])
    # 嘉立创一键导出的 C1 板框与圆孔均为独立闭合 G01 轮廓。
    commands = re.sub(r"%[^%]+%|G04[^*]*\*", "", text)
    contours = []
    for field in commands.split("*"):
        field = field.strip()
        if not field or re.fullmatch(r"G75|G01|M02|(?:G54)?D\d+", field):
            continue
        move = OUTLINE_MOVE.fullmatch(field)
        if move is None:
            raise ValueError(f"GKO 中出现未核实的轮廓命令：{field}")
        if move[3] == "2":
            contours.append([])
        if not contours:
            raise ValueError("GKO 中出现没有起点的板框线段")
        contours[-1].append((int(move[1]) / scale_x, int(move[2]) / scale_y))
    for contour in contours:
        if len(contour) < 4 or not xy_near(contour[0], contour[-1], 0.001):
            raise ValueError("GKO 含未闭合轮廓")
    return contours


def check_profile(text, dimensions, expected_holes):
    contours = gerber_contours(text)
    if len(contours) != 1 + len(expected_holes):
        raise ValueError(f"GKO 有 {len(contours)} 轮廓，预期 1 个外板框与 {len(expected_holes)} 个切孔")
    width, height = dimensions
    corners = [(0, 0), (width, 0), (width, height), (0, height)]
    outer_candidates = [
        c for c in contours
        if len(c) == 5 and all(any(xy_near(p, q) for p in c[:-1]) for q in corners)
    ]
    if len(outer_candidates) != 1:
        raise ValueError(f"GKO 未找到唯一的 {width}×{height} mm 矩形外板框")
    outer = outer_candidates[0]
    if any(
        abs(point[0] - following[0]) > XY_TOL_MM and abs(point[1] - following[1]) > XY_TOL_MM
        for point, following in zip(outer, outer[1:])
    ):
        raise ValueError("GKO 外板框包含对角或交叉板边")

    cutouts = []
    for center in expected_holes:
        matches = []
        for index, ring in enumerate(contours):
            if len(ring) < 33:
                continue
            circle_center = tuple((min(axis) + max(axis)) / 2 for axis in zip(*ring))
            if not xy_near(circle_center, center):
                continue
            distances = [math.dist(center, point) for point in ring[:-1]]
            if any(abs(distance - 1.6) > RADIUS_TOL_MM for distance in distances):
                raise ValueError(f"GKO 中 {center} 的切孔轮廓偏离 Ø3.2 mm")
            # 检查覆盖一周并排除跨跳、回扫与重复轮廓。
            angles = [math.atan2(y - center[1], x - center[0]) for x, y in ring]
            turns = [math.remainder(b - a, math.tau) for a, b in zip(angles, angles[1:])]
            if (
                not (all(0 < t < 0.21 for t in turns) or all(-0.21 < t < 0 for t in turns))
                or not math.isclose(abs(sum(turns)), math.tau, abs_tol=1e-6)
            ):
                raise ValueError(f"GKO 中 {center} 的切孔周向路径异常")
            matches.append((index, circle_center))
        if len(matches) != 1:
            raise ValueError(f"GKO 中切孔中心 {center} 的匹配数为 {len(matches)}")
        cutouts.append({"center_mm": matches[0][1], "diameter_mm": 3.2})
    return {"outside_mm": dimensions, "cutouts": cutouts}


def read_excellon(text):
    unit_marker = re.search(r"^(METRIC|INCH),(LZ|TZ),(0+)\.(0+)\s*$", text, re.MULTILINE)
    plating = re.search(r"^;TYPE=(PLATED|NON_PLATED|NON-PLATED)\s*$", text, re.MULTILINE)
    if not unit_marker or not plating or not {"M48", "M30"} <= set(text.split()):
        raise ValueError("钻孔文件缺少嘉立创 Excellon 单位、镀孔类型或首尾标记")
    scale = 1 if unit_marker[1] == "METRIC" else 25.4
    explicit_decimals = re.search(r"[XY][+-]?\d+\.\d", text) is not None

    def coord(value):
        if explicit_decimals or "." in value:
            return float(value) * scale
        unsigned = value.lstrip("+-")
        places = len(unit_marker[4])
        if unit_marker[2] == "TZ":
            unsigned = unsigned.ljust(len(unit_marker[3]) + places, "0")
        sign = -1 if value.startswith("-") else 1
        return sign * int(unsigned) * scale / 10 ** places

    tools = {}
    drills = []
    slots = []
    selected = None
    for line in text.splitlines():
        line = line.strip()
        if (
            not line
            or line.startswith(";")
            or line == unit_marker[0].strip()
            or line in {"M48", "%", "G05", "G90", "M30"}
        ):
            continue
        declaration = re.fullmatch(r"T(\d+)C([\d.]+)", line)
        selection = re.fullmatch(r"T(\d+)", line)
        move = re.fullmatch(DRILL_COORD + r"(?:G85" + DRILL_COORD + ")?", line)
        if declaration:
            tools[int(declaration[1])] = float(declaration[2]) * scale
        elif selection and int(selection[1]) in tools:
            selected = tools[int(selection[1])]
        elif move and positive_number(selected):
            start = (coord(move[1]), coord(move[2]))
            if move[3] is None:
                drills.append((start, selected))
                continue
            end = (coord(move[3]), coord(move[4]))
            center = tuple((a + b) / 2 for a, b in zip(start, end))
            slots.append({
                "center_mm": center,
                "width_mm": selected,
                "length_mm": round(math.dist(start, end) + selected, 6),
                "axis_angle_deg": math.degrees(math.atan2(end[1] - start[1], end[0] - start[0])) % 180,
            })
        else:
            raise ValueError(f"出现未核实的 Excellon 指令：{line}")
    return plating[1] == "PLATED", drills, slots


def check_slots(actual_slots, expected_slots):
    if len(actual_slots) != len(expected_slots):
        raise ValueError(f"PTH 有 {len(actual_slots)} 个长槽，预期 {len(expected_slots)}")
    matches = {}
    for pad, expected in expected_slots.items():
        near = [item for item in actual_slots if xy_near(item["center_mm"], expected["center"])]
        if len(near) != 1:
            raise ValueError(f"PTH 对应 {pad} 的中心 {expected['center']}，匹配数为 {len(near)}")
        slot = near[0]
        width, length = expected["size"]
        if (
            abs(math.remainder(slot["axis_angle_deg"] - expected["axis_angle_deg"], 180)) > 0.02
            or abs(slot["width_mm"] - width) > 0.01
            or abs(slot["length_mm"] - length) > 0.01
        ):
            raise ValueError(f"PTH 对应 {pad} 预期横槽 {width}×{length} mm，实际 {slot}")
        matches[pad] = slot
    return matches


def native_round_drills(snapshot):
    pads = []
    for component in snapshot["components"]:
        for pad in component["pads"]:
            if pad["layer"] != 12:
                continue
            label = f"{component['designator']}.{pad['padNumber']}"
            if pad.get("metallization") is not True:
                raise ValueError(f"原生板回读有计划外的非镀通焊盘：{label}")
            hole = pad.get("hole")
            if not isinstance(hole, list) or len(hole) < 2 or not positive_number(hole[1]):
                raise ValueError(f"原生板回读缺少有效钻孔尺寸：{label}")
            if hole[0] == "SLOT":
                continue
            if hole[0] != "ROUND":
                raise ValueError(f"原生板回读含未知钻孔形状：{label} {hole[0]}")
            if any(pad.get(key) not in (None, 0) for key in ("holeOffsetX", "holeOffsetY")):
                raise ValueError(f"圆孔有计划外的偏移：{label}")
            pads.append((label, (pad["x"] * MIL_MM, pad["y"] * MIL_MM), hole[1] * MIL_MM))

    copper = snapshot.get("copper") or {}
    raw_vias = copper.get("vias")
    if not isinstance(raw_vias, list) or copper.get("availability", {}).get("vias") != "available":
        raise ValueError("无法以原生 PCB 回读确定完整的过孔清单")
    vias = []
    for via in raw_vias:
        diameter = via.get("holeDiameter")
        if not positive_number(diameter):
            raise ValueError(f"原生 PCB 过孔钻径未知：{via.get('primitiveId')}")
        vias.append((via["primitiveId"], (via["x"] * MIL_MM, via["y"] * MIL_MM), diameter * MIL_MM))
    return pads, vias


def check_round_drills(file_name, actual, expected):
    if len(actual) != len(expected):
        raise ValueError(f"{file_name} 的圆孔数为 {len(actual)}，预期 {len(expected)}")
    for i, (hit, _) in enumerate(actual):
        if any(xy_near(hit, later) for later, _ in actual[i + 1:]):
            raise ValueError(f"{file_name} 同一孔位有重复圆孔：{hit} mm")
    used = set()
    for label, center, diameter in expected:
        matches = [
            i for i, (hit, size) in enumerate(actual)
            if xy_near(center, hit) and abs(size - diameter) <= 0.005
        ]
        if len(matches) != 1 or matches[0] in used:
            raise ValueError(
                f"{file_name} 的 {label} 孔位或孔径异常，预期 {center} mm、Ø{diameter:.4f} mm，"
                f"匹配数 {len(matches)}，或已匹配到其他原生孔"
            )
        used.add(matches[0])


def check_gerber_zip(path, dimensions, expected_holes, slots, snapshot):
    with ZipFile(path) as zip_file:
        corrupt = zip_file.testzip()
        if corrupt is not None:
            raise ValueError(f"Gerber ZIP CRC 校验失败：{corrupt}")
        members = {}
        for info in zip_file.infolist():
            name = PurePosixPath(info.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in info.filename:
                raise ValueError(f"Gerber ZIP 路径异常：{info.filename}")
            if info.is_dir():
                continue
            leaf = name.name.lower()
            if leaf in members:
                raise ValueError(f"Gerber ZIP 含重复文件名：{info.filename}")
            members[leaf] = info

        def read(info):
            return zip_file.read(info).decode("utf-8-sig")

        layers = {}
        for suffix, label in REQUIRED_LAYERS.items():
            found = [info for leaf, info in members.items() if leaf.endswith(suffix)]
            if len(found) != 1:
                raise ValueError(f"Gerber ZIP 预期唯一 {suffix} 层，实际 {len(found)}")
            info = found[0]
            data = read(info)
            if f"G04 Layer: {label}*" not in data or not re.search(r"M02\*\s*$", data):
                raise ValueError(f"Gerber 文件层头或结束标记异常：{info.filename}")
            if not GERBER_FORMAT.search(data) or "%MOMM*%" not in data:
                raise ValueError(f"Gerber 文件坐标格式异常：{info.filename}")
            if suffix not in {".gko", ".gto"} and not re.search(r"(?:X-?\d+|Y-?\d+)D0[13]\*", data):
                raise ValueError(f"Gerber 铜层或阻焊层没有可识别绘图对象：{info.filename}")
            layers[suffix] = info.filename
            if suffix == ".gko":
                profile = check_profile(data, dimensions, expected_holes)

        pth = members.get("drill_pth_through.drl")
        if pth is None:
            raise ValueError("Gerber ZIP 缺少 Drill_PTH_Through.DRL")
        plated, drills, actual_slots = read_excellon(read(pth))
        if not plated or not drills:
            raise ValueError("PTH 通孔文件应包含普通镀通孔")
        pads, vias = native_round_drills(snapshot)
        # 嘉立创的 Via 文件只单列过孔。合计 PTH 文件已包含相同的每个过孔。
        check_round_drills(pth.filename, drills, pads + vias)
        via_file = members.get("drill_pth_through_via.drl")
        if via_file is not None:
            via_plated, via_drills, via_slots = read_excellon(read(via_file))
            if not via_plated or via_slots:
                raise ValueError(f"{via_file.filename} 应只含镀通圆形过孔")
            check_round_drills(via_file.filename, via_drills, vias)
        other_drills = []
        for leaf, info in members.items():
            if not leaf.endswith(".drl") or info in (pth, via_file):
                continue
            is_plated, round_holes, other_slots = read_excellon(read(info))
            if is_plated or other_slots:
                raise ValueError(f"二层 C1 导出了计划外的镀孔或长槽钻孔文件：{info.filename}")
            other_drills.extend(round_holes)
        for center in expected_holes:
            if any(xy_near(center, point) for point, _ in drills + other_drills):
                raise ValueError(f"安装切孔 {center} 重复出现在 Profile 与钻孔文件中")
        if other_drills:
            raise ValueError("C1 的非镀通孔应全部通过 GKO 切孔轮廓加工，发现计划外的非镀通圆孔")
        return {
            "passed": True,
            "files": sorted(info.filename for info in members.values()),
            "required_layers": layers,
            "profile": profile,
            "pth_round_count": len(drills),
            "pth_component_round_count": len(pads),
            "pth_via_round_count": len(vias),
            "via_drill_subset_file": via_file.filename if via_file is not None else None,
            "pth_slot_count": len(actual_slots),
            "pth_slots": check_slots(actual_slots, slots),
        }


def check_drc(path):
    if path is None:
        return {"passed": None, "status": "未提供原生 DRC"}
    result = open_json(path)
    passed = result.get("passed")
    violations = result.get("violations")
    total = result.get("total")
    if (
        not isinstance(passed, bool)
        or not isinstance(violations, list)
        or not isinstance(total, int)
        or total != len(violations)
        or (result.get("nativeResult") or {}).get("passed") != passed
    ):
        raise ValueError("DRC 报告格式不符，请使用 easyeda pcb drc --json")
    return {
        "passed": passed and total == 0,
        "native_passed": passed,
        "total": total,
        "counts": result.get("counts"),
        "violations": violations,
    }


def run_check(action):
    try:
        return action()
    except (AttributeError, KeyError, TypeError, ValueError, OSError, BadZipFile) as error:
        return {"passed": False, "error": str(error)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, required=True, help="pcb dump --include-copper 输出")
    parser.add_argument("--gerber", type=Path, required=True, help="官方一键导出的 Gerber ZIP")
    parser.add_argument("--drc", type=Path, required=True, help="同一版本 pcb drc --json --strict 输出")
    parser.add_argument("--placement", type=Path, required=True, help="确认的新版相对板框器件坐标")
    parser.add_argument("--out", type=Path, help="预检报告，缺省输出到终端")
    parser.add_argument("--min-trace-mm", type=float, help="计划中规定的最小线宽，与原生实测采用更严格者")
    args = parser.parse_args(argv)
    if args.min_trace_mm is not None and not positive_number(args.min_trace_mm):
        parser.error("--min-trace-mm 必须为正数")

    inputs = {
        "pcb_dump": args.dump,
        "gerber_zip": args.gerber,
        "electrical_source": DESIGN_DIR / "C1_电气设计输入.json",
        "module_pin_source": DESIGN_DIR / "C1_模块座与逐脚板网.json",
        "placement": args.placement,
        "old_pad_positions": OLD_BOARD,
    }
    if args.drc is not None:
        inputs["native_drc"] = args.drc

    report = {"inputs": {}, "checks": {}}
    try:
        for name, path in inputs.items():
            report["inputs"][name] = describe_file(path)
        expected, _, _, old_slots = read_sources(
            open_json(inputs["electrical_source"]), open_json(inputs["module_pin_source"]),
        )
        slots = compact_slot_expectations(open_json(inputs["old_pad_positions"]), open_json(args.placement), old_slots)
        dimensions, holes = COMPACT_DIMS, COMPACT_HOLES
        snapshot = open_json(args.dump)
    except (KeyError, TypeError, ValueError, OSError) as error:
        report["input_error"] = str(error)
        report["passed"] = False
    else:
        report["native_snapshot"] = {
            "project": snapshot.get("project"),
            "captured_at": snapshot.get("capturedAt"),
            "semantic_sha256": snapshot.get("semanticSha256"),
        }
        checks = report["checks"]
        checks["components_pads_nets"] = run_check(lambda: check_pads(snapshot, expected, slots))
        checks["native_copper"] = run_check(
            lambda: check_snapshot_copper(snapshot, dimensions, args.min_trace_mm),
        )
        checks["gerber_profile_and_drills"] = run_check(
            lambda: check_gerber_zip(args.gerber, dimensions, holes, slots, snapshot),
        )
        checks["native_drc"] = run_check(lambda: check_drc(args.drc))
        report["passed"] = all(check["passed"] is not False for check in checks.values())
        report["native_drc_verified"] = checks["native_drc"]["passed"] is True
    if not report["passed"]:
        report["status"] = "预检发现问题"
    elif report["native_drc_verified"]:
        report["status"] = "结构预检和原生 DRC 均通过"
    else:
        report["status"] = "结构预检通过，原生 DRC 待核验"
    report["scope"] = [
        "应从同一已保存的 PCB 版本获取回读、DRC 与制造导出。",
        "核查器件与焊盘网名、回读中的走线宽度、制造文件结构和外形及钻孔。",
        "断线、铜箔短路、各类铜间距、载流能力和实际装配需要相应检查。",
    ]
    result = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out is None:
        sys.stdout.write(result)
    else:
        args.out.write_text(result, encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
