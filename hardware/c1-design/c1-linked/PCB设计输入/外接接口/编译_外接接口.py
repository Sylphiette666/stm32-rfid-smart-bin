"""Generate the C1 external connector assets without opening the EDA editor."""

import argparse
import json
import math
from itertools import combinations
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
DEFAULT_ASSEMBLY = Path.home() / (
    ".codex/visualizations/2026/12/03/01a239a3-431f-7481-b079-814dc70d0480/"
    "smartbin-lower-assembly.html"
)

# Numbering follows the authoritative electrical pin table. The display names
# are short enough for board silkscreen and retain the harness functions.
PORTS = [
    ("电池输入", "BAT", "MINIFIT_2", "−Y"),
    ("降压输入与回板", "BUCK IN/OUT", "VH_4", "−Y"),
    ("左电机", "MOTOR L", "VH_2", "−Y"),
    ("右电机", "MOTOR R", "VH_2", "−Y"),
    ("舵机", "SERVO", "VH_3", "−Y"),
    ("急停双常闭", "E-STOP", "XH_4", "+Y"),
    ("调试", "UART", "HDR254_3", "−X"),
    ("OLED", "OLED", "PH_4", "+Y"),
    ("RC522", "RFID", "PH_7", "+Y"),
    ("编码器", "ENCODER", "PH_5", "+Y"),
    ("MODE", "MODE", "PH_3", "+Y"),
    ("BACK", "BACK", "PH_3", "+Y"),
    ("喇叭", "SPK", "PH_2", "+Y"),
    ("超声", "SONAR", "PH_4", "+Y"),
    ("DHT11", "DHT11", "PH_3", "+Y"),
    ("光敏", "LIGHT", "PH_3", "+Y"),
    ("对射发射", "F3 TX", "PH_2", "+Y"),
    ("对射接收", "F3 RX", "PH_3", "+Y"),
    ("闭盖", "LID SW", "PH_2", "+Y"),
    ("照明", "LAMP", "PH_2", "+Y"),
    ("靠近", "PROX", "PH_3", "+Y"),
    ("循迹", "TRACK", "PH_5", "+X"),
    ("前避障", "FRONT IR", "PH_3", "+X"),
    ("碰撞", "BUMPER", "PH_2", "+X"),
]

DATASHEETS = {
    "MINIFIT": [
        "https://www.molex.com/en-us/products/part-detail/39281023",
        "https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/556/5566/039281043_sd.pdf",
    ],
    "VH": ["https://www.jst-mfg.com/product/pdf/eng/eVH.pdf"],
    "PH": ["https://www.jst-mfg.com/product/pdf/eng/ePH.pdf"],
    "XH": ["https://www.jst-mfg.com/product/pdf/eng/eXH.pdf"],
    "HDR254": ["https://www.samtec.com/products/tsw-103-07-g-s"],
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def mil(mm):
    return round(mm / 0.0254, 4)


def geometry(family, number):
    # x grows from circuit 1 toward circuit 2, y points toward the short edge
    # of the header body. For Mini-Fit the 2 x 1 housing has been oriented so
    # that its two terminal centers grow along the local x axis as well.
    # Form data: pitch, housing edge beyond extreme pads, y limits from pad
    # row, finished drill, copper dimensions, assembled clearance allowance.
    if family == "VH":
        return 3.96, (1.95, 1.95), (-4.8, 3.7), 1.7, (2.7, 2.7), 17, f"B{number}P-VH", f"VHR-{number}N", "SVH-21T-P1.1"
    if family == "PH":
        return 2.0, (1.95, 1.95), (-2.8, 1.7), 0.8, (1.4, 1.75), 8, f"B{number}B-PH-K-S", f"PHR-{number}", "SPH-002T-P0.5S"
    if family == "XH":
        return 2.5, (2.45, 2.45), (-3.4, 2.35), 1.0, (1.7, 1.95), 10, "B4B-XH-A", "XHP-4", "SXH-001T-P0.6"
    if family == "MINIFIT":
        return 5.5, (2.25, 3.25), (-2.7, 2.7), 1.4, (3.3, 2.7), 26, "39-28-1023", "39-01-2020", "39-00-0039"
    assert family == "HDR254"
    return 2.54, (1.27, 1.27), (-1.27, 1.27), 1.1, (1.85, 1.85), 12, "TSW-103-07-G-S", "Three 2.54 mm female test leads", ""


def connection_symbol(number):
    a = 40
    b = 10 * number
    outline = [-a, b, a, b, a, -b, -a, -b, -a, b]
    pins = []
    for n in range(number):
        pins.append({"number": str(n + 1), "name": f"P{n + 1}", "x": -a - 20,
                     "y": b - 10 - 20 * n, "rotation": 180, "length": 20,
                     "shape": "None", "pinType": "Passive"})
    return {"outline": outline, "pins": pins}


def make_footprint(ix, box, drill, copper):
    hx, hy = (value / 2 for value in copper)
    pads = []
    for i, x in enumerate(ix, 1):
        shape = ["RECT", mil(2 * hx), mil(2 * hy), 0] if i == 1 else ["ELLIPSE", mil(2 * hx), mil(2 * hy)]
        pads.append({"number": str(i), "layer": 12, "x": mil(x), "y": 0,
                     "rotation": 0, "shape": shape,
                     "hole": ["ROUND", mil(drill)], "metallization": True})
    # 6 mil silk with extra clearance from copper at the small UART header.
    x0, y0, x1, y1 = box
    x0, y0, x1, y1 = x0 - 0.16, y0 - 0.16, x1 + 0.16, y1 + 0.16
    polygon = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    # A small dash inward from the corner identifies the pin-1 end. The square
    # copper pad remains the footprint's placement/programming fiducial.
    corner = [(x0 + 0.35, y1 + 0.26), (x0 + 0.90, y1 + 0.26)]
    segments = list(zip(polygon, polygon[1:])) + [tuple(corner)]
    lines = [{"layer": 3, "startX": mil(a), "startY": mil(b), "endX": mil(c), "endY": mil(d), "width": 6}
             for ((a, b), (c, d)) in segments]
    return {"pads": pads, "lines": lines}


def to_placement(ref, approved, box, rotation, pcb):
    # Align physical body centers, then translate to the midpoint of the
    # plated holes. This accounts for asymmetric PH/XH/VH housings.
    lx, ly, rx, ry = box
    local_cx, local_cy = ((lx + rx) / 2, (ly + ry) / 2)
    a = approved["x"] + approved["a"] / 2
    b = approved["y"] + approved["b"] / 2
    shifts = {0: (local_cx, local_cy), 90: (-local_cy, local_cx),
              180: (-local_cx, -local_cy), 270: (local_cy, -local_cx)}
    sx, sy = shifts[rotation]
    xy = [round(a - sx - pcb["x"], 4), round(b - sy - pcb["y"], 4)]
    w, h = (rx - lx, ry - ly) if rotation % 180 == 0 else (ry - ly, rx - lx)
    occupied = [a - w / 2, b - h / 2, a + w / 2, b + h / 2]
    limit = [approved["x"], approved["y"], approved["x"] + approved["a"], approved["y"] + approved["b"]]
    assert all(lo - 1e-7 <= z <= hi + 1e-7 for lo, z, hi in
               zip((limit[0], limit[1]) * 2, occupied, (limit[2], limit[3]) * 2)), (
                   ref, "connector exceeds approved plan-view envelope", occupied, limit)
    return xy, occupied


def in_box_distance(point, box):
    x, y = point
    a, b, c, d = box
    return math.hypot(max(a - x, x - c, 0.0), max(b - y, y - d, 0.0))


def overlap(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assembly", type=Path, default=DEFAULT_ASSEMBLY)
    args = parser.parse_args()
    layout_data = re.search(r'<script id="sb-layout-datums" type="application/json">(.*?)</script>',
                            args.assembly.read_text(encoding="utf-8"), re.S)
    assert layout_data, "missing approved assembly data"
    layout = json.loads(layout_data.group(1))
    electrical = read_json(HERE.parent / "C1_电气设计输入.json")
    art = {"version": 1, "xy_convention": "PCB lower-left, X right, Y up, top view",
           "anchor": "electrical pad-row midpoint", "assets": {}, "placements": []}
    board = layout["pcb"]
    assert [board["x"], board["y"]] == electrical["board"]["mechanical_xy_origin"]
    assert len(electrical["ports"]) == len(PORTS) == 24
    for port, (label, tag, asset, exit_direction) in zip(electrical["ports"], PORTS):
        ref = port["ref"]
        assert ref == f"J{len(art['placements']) + 1}"
        family, number = asset.split("_")
        number = int(number)
        assert sorted(int(pin) for pin in port["pins"]) == list(range(1, number + 1)), ref
        pitch, x_ends, y_ends, drill, copper, height, mpn, housing, contact = geometry(family, number)
        if asset not in art["assets"]:
            iy = (number - 1) * pitch / 2
            ix = [round(n * pitch - iy, 4) for n in range(number)]
            box = [-iy - x_ends[0], y_ends[0], iy + x_ends[1], y_ends[1]]
            fpname = f"{asset}.footprint.json"
            symname = f"{asset}.symbol.json"
            write_json(HERE / fpname, make_footprint(ix, box, drill, copper))
            write_json(HERE / symname, connection_symbol(number))
            art["assets"][asset] = {"footprint": fpname, "symbol": symname, "mpn": mpn,
                                    "housing": housing, "contact": contact, "pitch_mm": pitch,
                                    "body_bbox_local_mm": box, "height_allowance_mm": height,
                                    "pin1_local_mm": [ix[0], 0], "finished_pth_mm": drill,
                                    "sources": DATASHEETS[family]}
        details = art["assets"][asset]
        approved = layout["connector_envelopes"][label]
        # Front sensors have their rows running longitudinally along the front
        # edge (low Y to high Y). Pin 1 of all other rows is at low X.
        rotation = 90 if exit_direction == "+X" else 0
        xy, bbox = to_placement(ref, approved, details["body_bbox_local_mm"], rotation, board)
        assert 0 < xy[0] < board["a"] and 0 < xy[1] < board["b"]
        assert height < layout["upper_underside_z"] - approved["z"]
        assert all(in_box_distance(support, bbox) > 3.5 for support in layout["pcb_supports"]), (ref, bbox)
        for module in layout["modules"].values():
            mx, my = module["x"], module["y"]
            assert not overlap(bbox, [mx, my, mx + module["a"], my + module["b"]]), (ref, bbox)
        art["placements"].append({"ref": ref, "function": port["title"], "tag": tag,
                                  "library_key": asset, "footprint": details["footprint"], "symbol": details["symbol"],
                                  "mpn": mpn, "xy_mm": xy, "xy_mil": [mil(q) for q in xy],
                                  "rotation_deg": rotation, "pins": port["pins"],
                                  "insertion_axis": "+Z", "loom_exit_after_insertion": exit_direction,
                                  "body_bbox_chassis_mm": [round(z, 4) for z in bbox]})
    placed = art["placements"]
    for a, b in combinations(placed, 2):
        assert not overlap(a["body_bbox_chassis_mm"], b["body_bbox_chassis_mm"]), (a["ref"], b["ref"])
    assert sum(len(p["pins"]) for p in placed) == sum(len(p["pins"]) for p in electrical["ports"])
    assert len({next(p for p in placed if p["ref"] == ref)["library_key"] for ref in ("J1", "J2", "J6")}) == 3
    write_json(HERE / "接口放置.json", art)
    print(f"Validated {len(placed)} connectors, {sum(len(p['pins']) for p in placed)} terminals, {len(art['assets'])} asset geometries")


if __name__ == "__main__":
    main()
