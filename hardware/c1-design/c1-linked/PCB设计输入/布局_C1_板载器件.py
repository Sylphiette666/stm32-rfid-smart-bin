"""Place C1's onboard circuit around the approved fixed module and connector envelopes."""

import argparse
from collections import defaultdict
from itertools import product
from math import floor
from pathlib import Path
import re

from 编排_C1_工程 import INPUT, STATE, as_manifest, read, write


GRID = 0.8
CELL = 6
EDGE_GAP = 2


def overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def box_for(item):
    return item["x"], item["y"], item["x"] + item["a"], item["y"] + item["b"]


def margin(box, extra):
    return box[0] - extra, box[1] - extra, box[2] + extra, box[3] + extra


def offset(box, dx, dy):
    return box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy


def pose(x, y, angle):
    if angle == 90:
        return -y, x
    if angle == 180:
        return -x, -y
    if angle == 270:
        return y, -x
    return x, y


def mil(values):
    return [round(v / .0254, 4) for v in values]


def within(a, b):
    return b[0] <= a[0] < a[2] <= b[2] and b[1] <= a[1] < a[3] <= b[3]


def bounds(points):
    return tuple(f(p[i] for p in points) for f in (min, max) for i in range(2))


class Index:
    def __init__(self):
        self.cells = defaultdict(list)
        self.boxes = {}

    def keys(self, area):
        ix1, iy1, ix2, iy2 = (floor(v / CELL) for v in area)
        return product(range(ix1, ix2 + 1), range(iy1, iy2 + 1))

    def add(self, key, area):
        assert key not in self.boxes
        self.boxes[key] = area
        for cell in self.keys(area):
            self.cells[cell].append(key)

    def clear(self, area):
        return all(not overlap(area, self.boxes[key])
                   for cell in self.keys(area) for key in self.cells.get(cell, ()))


def geometry(footprint):
    pads = {}
    points = []
    for p in footprint["pads"]:
        x, y = (p[k] * .0254 for k in ("x", "y"))
        if p["shape"][0] not in {"RECT", "ELLIPSE", "OVAL"}:
            raise ValueError(("Unknown onboard pad shape", p))
        width, height = (p["shape"][i] * .0254 for i in (1, 2))
        if p.get("rotation", 0) % 180 == 90:
            width, height = height, width
        points.extend(((x - width / 2, y - height / 2), (x + width / 2, y + height / 2)))
        pads[p["number"]] = (x, y)
    for line in footprint.get("lines", []):
        w = line["width"] * .0254 / 2
        for a, b in (("startX", "startY"), ("endX", "endY")):
            x, y = line[a] * .0254, line[b] * .0254
            points.extend(((x - w, y - w), (x + w, y + w)))
    assert points and pads
    return pads, bounds(points)


def assembly_datums(path):
    html = path.read_text(encoding="utf-8")
    m = re.search(r'<script id="sb-layout-datums" type="application/json">\s*(.*?)\s*</script>', html, re.S)
    if not m:
        raise ValueError(("Approved assembly did not contain the mechanical datums", path))
    import json
    return json.loads(m[1])


def build_fixed(design, modules, connectors):
    obstacles = Index()
    for key, item in design["modules"].items():
        obstacles.add("Module " + key, margin(box_for(item), .85))
    for key, item in design["connector_envelopes"].items():
        obstacles.add("Connector " + key, margin(box_for(item), .8))
    for ref, item in modules["placement"].items():
        for kind in ("body_bbox_chassis_mm", "socket_bbox_chassis_mm"):
            if item.get(kind):
                obstacles.add(ref + kind, margin(item[kind], .9))
        if "antenna_keepout_chassis_mm" in item:
            obstacles.add(ref + " RF", item["antenna_keepout_chassis_mm"])
    for i, (x, y) in enumerate(design["pcb_supports"], 1):
        obstacles.add(f"Washer {i}", (x - 4, y - 4, x + 4, y + 4))
    # Preserve service and board-level routing room between power plugs and their loads.
    obstacles.add("Motor and power routing corridor", (83, 67, 163, 73))
    obstacles.add("TF card", (18, 106.7, 30, 127.8))
    fixed = defaultdict(list)
    previous = read(INPUT / "C1_模块座与逐脚板网.json")["modules"]
    for ref, item in previous.items():
        for p in item["pads"]:
            where = p.get("on_chassis_xy_mm")
            if where and p["net"]:
                fixed[p["net"]].append(tuple(where))
    for instance in modules["instances"] + connectors["instances"]:
        row = (modules["placement"] if instance["ref"].startswith("M") else connectors["placement"])[instance["ref"]]
        manifest = modules if instance["ref"].startswith("M") else connectors
        library = manifest["devices"][instance["device"]]["footprint"]
        pads, _ = geometry(read(manifest["folder"] / manifest["footprints"][library]))
        x, y = (v * .0254 for v in row["pcb_anchor_mil"])
        for pin, net in instance["pins"].items():
            tx, ty = pose(*pads[pin], row.get("rotation_deg", 0))
            if net:
                fixed[net].append((18 + x + tx, 56 + y + ty))
    return obstacles, fixed


HINTS = {
    "C1": (115, 83), "C2": (164, 82), "C3": (98, 83),
    "C4": (123, 79), "C5": (159, 82), "C6": (95, 79),
    "Q1": (157, 154), "Q2": (128, 95), "Q3": (144, 153),
    "U1": (91, 87), "U2": (153, 111), "U3": (152, 116),
    "U4": (152, 122), "U5": (151, 128), "U6": (159, 125),
    "U7": (76, 157), "U8": (63, 112), "U9": (123, 87), "U10": (120, 77),
}
GROUP_HINTS = {
    "adc": (94, 80), "ahct": (92, 88), "buzzer": (123, 143), "dht": (58, 165),
    "encoder": (79, 162), "estop": (143, 136), "i2c": (94, 98),
    "input_buffers": (145, 120), "led": (104, 158), "power": (103, 85),
    "spi": (65, 146), "switches": (98, 160), "ultrasonic": (55, 161), "voice": (56, 116),
}
PAIRS = {
    "U1": ("C8", "R6", "R7"), "U2": ("C9", "R38", "R39", "R52", "D1"),
    "U3": ("C10", "R40", "R41", "R53", "D2"), "U4": ("C11", "R42", "R43", "R54", "D3"),
    "U5": ("C12", "R44", "R45", "R55"), "U6": ("C13", "R46", "R47", "R56"),
    "U7": ("C14", "R48", "R49", "R57", "D4"), "U8": ("C15", "R50", "R58"),
    "U9": ("C16", "R19", "R20", "R21", "R22", "R23", "Q2"),
    "U10": ("C17", "R59", "R60"),
    "Q1": ("R15", "R16"), "Q3": ("R17", "R18", "R24"), "Q4": ("R3", "R4", "R5"),
    "R1": ("R2", "C7", "JP9"),
}
SHORT = {ref: host for host, neighbours in PAIRS.items() for ref in neighbours}
HUBS = {"GND", "5V_BUS", "3V3_EXT", "3V3_CORE", "VBAT_SW"}


def anchor(item, placed):
    ref, group = item["ref"], item.get("group", "")
    if ref in SHORT and SHORT[ref] in placed:
        return tuple(placed[SHORT[ref]]["chassis_anchor_mm"]), 6 if ref.startswith("C") else 3.5
    if ref in HINTS:
        return HINTS[ref], 3
    if group in GROUP_HINTS:
        return GROUP_HINTS[group], 1.3
    return (108, 115), .7


def choose(item, pads, body, valid, obstacles, placed, net_index):
    target, weight = anchor(item, placed)
    x_rng = range(ceil_grid(valid[0]), floor(valid[2] / GRID) + 1)
    y_rng = range(ceil_grid(valid[1]), floor(valid[3] / GRID) + 1)
    candidates = sorted(((x * GRID, y * GRID) for x, y in product(x_rng, y_rng)),
                        key=lambda p: abs(p[0] - target[0]) + abs(p[1] - target[1]))
    corners = [(x, y) for x, y in product((body[0], body[2]), (body[1], body[3]))]
    angles = {a: (bounds([pose(x, y, a) for x, y in corners]),
                  {pin: pose(x, y, a) for pin, (x, y) in pads.items()}) for a in (0, 90, 180, 270)}
    attached = {pin: net_index[net] for pin, net in item["pins"].items() if net and net not in HUBS and net_index[net]}
    best = None
    for x, y in candidates:
        base = weight * (abs(x - target[0]) + abs(y - target[1]))
        if best and base >= best[0]:
            break
        for angle, (shape, coords) in angles.items():
            body_box = offset(shape, x, y)
            guarded = margin(body_box, .65)
            if not within(guarded, valid) or not obstacles.clear(guarded):
                continue
            wire_cost = 0
            for pin, points in attached.items():
                px, py = coords[pin]
                wire_cost += min(abs(x + px - a) + abs(y + py - b) for a, b in points)
            score = base + wire_cost + (.02 if angle in (90, 270) else 0)
            if best is None or score < best[0]:
                best = (score, x, y, angle, body_box, coords)
    return best


def ceil_grid(value):
    return -floor(-value / GRID)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("assembly", type=Path, help="the accepted C1 assembly drawing")
    args = parser.parse_args()
    design = assembly_datums(args.assembly)
    modules, connectors, onboard = (as_manifest(name) for name in ("modules", "connectors", "onboard"))
    obstacles, net_index = build_fixed(design, modules, connectors)
    valid = margin(box_for(design["pcb"]), -EDGE_GAP)
    instances = {i["ref"]: i for i in onboard["instances"]}
    catalog = {}
    metadata = {}
    for item in instances.values():
        variant = onboard["devices"][item["device"]]["footprint"]
        if variant not in catalog:
            catalog[variant] = geometry(read(onboard["folder"] / onboard["footprints"][variant]))
        pads, box = catalog[variant]
        if "courtyard_mm" in item:
            measured = item["courtyard_mm"]
            box = tuple(f(box[i], measured[i]) for i, f in enumerate((min, min, max, max)))
        assert set(pads) == set(item["pins"]), (item["ref"], set(pads) ^ set(item["pins"]))
        area = (box[2] - box[0]) * (box[3] - box[1])
        metadata[item["ref"]] = (pads, box, area)
    placed = {}
    order = sorted(instances, key=lambda ref: (0 if ref in HINTS else 1, -metadata[ref][2], ref))
    for ref in order:
        part = instances[ref]
        pads, body, _ = metadata[ref]
        result = choose(part, pads, body, valid, obstacles, placed, net_index)
        if result is None:
            raise RuntimeError(("Could not physically place", ref, body))
        score, x, y, rotation, box, coords = result
        obstacles.add(ref, margin(box, .65))
        for pin, net in part["pins"].items():
            if net:
                dx, dy = coords[pin]
                net_index[net].append((x + dx, y + dy))
        placed[ref] = {"chassis_anchor_mm": [round(x, 4), round(y, 4)], "pcb_anchor_mil": mil((x - 18, y - 56)),
                       "rotation_deg": rotation, "body_bbox_chassis_mm": [round(v, 4) for v in box]}
    assert len(placed) == len(instances) == 93
    write(STATE / "onboard_placement.json", placed)
    print("Placed", len(placed), "onboard parts inside the approved C1 placement and mounting geometry.")


if __name__ == "__main__":
    main()
