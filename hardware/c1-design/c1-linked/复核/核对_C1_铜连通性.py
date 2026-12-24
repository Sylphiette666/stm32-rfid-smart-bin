#!/usr/bin/env python3
"""Check C1's placed pad nets and routed copper from a native EasyEDA dump."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path


EPS = 1e-7
ARC_SAGITTA_MIL = 0.02
Point = tuple[float, float]


def distance(a: Point, b: Point) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def cross(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def point_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    if length_sq <= EPS * EPS:
        return distance(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_sq))
    return distance(p, (a[0] + t * dx, a[1] + t * dy))


def segment_distance(a: Point, b: Point, c: Point, d: Point) -> float:
    ab_c, ab_d = cross(a, b, c), cross(a, b, d)
    cd_a, cd_b = cross(c, d, a), cross(c, d, b)
    if ab_c * ab_d < 0 and cd_a * cd_b < 0:
        return 0.0
    return min(point_segment(a, c, d), point_segment(b, c, d),
               point_segment(c, a, b), point_segment(d, a, b))


@dataclass(frozen=True)
class Shape:
    """A convex core swept by a disc, or a solid convex polygon."""

    points: tuple[Point, ...]
    radius: float = 0.0

    @property
    def edges(self):
        if len(self.points) <= 2:
            return ((self.points[0], self.points[-1]),)
        return tuple(zip(self.points, self.points[1:] + self.points[:1]))

    @property
    def bounds(self):
        x, y = zip(*self.points)
        return min(x) - self.radius, min(y) - self.radius, max(x) + self.radius, max(y) + self.radius

    def contains(self, other: Shape) -> bool:
        if len(self.points) <= 2:
            return all(point_segment(p, self.points[0], self.points[-1]) + other.radius <= self.radius + EPS
                       for p in other.points)
        return all(cross(a, b, p) >= distance(a, b) * (other.radius - EPS)
                   for a, b in self.edges for p in other.points)


def shapes_touch(a: Shape, b: Shape) -> bool:
    if len(a.points) > 2 and a.contains(Shape((b.points[0],))):
        return True
    if len(b.points) > 2 and b.contains(Shape((a.points[0],))):
        return True
    reach = a.radius + b.radius
    return any(segment_distance(p, q, r, s) <= reach + EPS
               for p, q in a.edges for r, s in b.edges)


def drilled_shapes_touch(a: Shape, b: Shape, hole_a: Shape, hole_b: Shape) -> bool:
    # Inscribed polygon samples plus the actual swept-disc boundary. A witness
    # must lie on or in both outer shapes and outside both drill openings.
    samples = [*a.points, *b.points]
    if len(a.points) <= 2 and len(b.points) <= 2:
        for p in a.points:
            for q in b.points:
                dx, dy = q[0] - p[0], q[1] - p[1]
                length = math.hypot(dx, dy)
                if length > EPS:
                    samples.append((p[0] + a.radius * dx / length, p[1] + a.radius * dy / length))
                    samples.append((q[0] - b.radius * dx / length, q[1] - b.radius * dy / length))
    for outer in (a, b):
        for p in outer.points:
            for i in range(32):
                angle = i * math.tau / 32
                samples.append((p[0] + outer.radius * math.cos(angle), p[1] + outer.radius * math.sin(angle)))
    for sample in samples:
        point = Shape((sample,))
        if a.contains(point) and b.contains(point) and not hole_a.contains(point) and not hole_b.contains(point):
            return True
    return False


@dataclass(frozen=True)
class Copper:
    name: str
    kind: str
    layers: frozenset[int]
    solids: tuple[Shape, ...]
    bounds: tuple[float, float, float, float]
    hole: Shape | None = None
    width: float | None = None


def copper(name, kind, layers, solids, *, hole=None, width=None):
    boxes = tuple(zip(*(shape.bounds for shape in solids)))
    box = (min(boxes[0]), min(boxes[1]), max(boxes[2]), max(boxes[3]))
    if hole is not None and not solids[0].contains(hole):
        raise ValueError("drill opening is outside the known copper envelope")
    return Copper(name, kind, frozenset(layers), solids, box, hole, width)


def contact(a: Copper, b: Copper) -> bool:
    if not a.layers & b.layers:
        return False
    ax0, ay0, ax1, ay1 = a.bounds
    bx0, by0, bx1, by1 = b.bounds
    if ax1 < bx0 - EPS or bx1 < ax0 - EPS or ay1 < by0 - EPS or by1 < ay0 - EPS:
        return False
    for shape_a in a.solids:
        for shape_b in b.solids:
            if not shapes_touch(shape_a, shape_b):
                continue
            if a.hole and b.hole:
                if drilled_shapes_touch(shape_a, shape_b, a.hole, b.hole):
                    return True
            elif not ((a.hole and a.hole.contains(shape_b)) or (b.hole and b.hole.contains(shape_a))):
                return True
    return False


def number(value, field, *, positive=False):
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or not math.isfinite(value) or (positive and value <= 0)):
        raise ValueError(f"invalid {field}: {value!r}")
    return float(value)


def xy(record, x="x", y="y"):
    return number(record.get(x), x), number(record.get(y), y)


def name_of(record, field):
    name = record.get(field)
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"missing {field}")
    return name


def net_of(record):
    net = record.get("net")
    if net is None or net == "":
        return ""
    return name_of(record, "net")


def transform(points, center, degrees):
    angle = math.radians(degrees)
    cosine, sine = math.cos(angle), math.sin(angle)
    return tuple((center[0] + x * cosine - y * sine, center[1] + x * sine + y * cosine)
                 for x, y in points)


def stadium(center, w, h, angle):
    half = abs(w - h) / 2
    direction = angle + (90 if h > w else 0)
    return Shape(transform(((-half, 0), (half, 0)), center, direction), min(w, h) / 2)


def pad_shape(pad, center, angle):
    if pad.get("specialPadPresent") or pad.get("specialPad"):
        raise ValueError("layer-specific pad copper is unsupported")
    known = pad.get("availability", {})
    for field in ("shape", "specialPad"):
        if known.get(field, "available") != "available":
            raise ValueError(f"{field} capture unavailable")
    shape = pad.get("shape")
    if not isinstance(shape, list) or len(shape) < 3:
        raise ValueError(f"unsupported native pad shape {shape!r}")
    kind = shape[0]
    w = number(shape[1], "shape width", positive=True)
    h = number(shape[2], "shape height", positive=True)
    rx, ry = w / 2, h / 2
    if kind == "OVAL":
        return stadium(center, w, h, angle)
    if kind == "ELLIPSE":
        if w == h:
            return Shape((center,), rx)
        points = tuple((rx * math.cos(i * math.tau / 64), ry * math.sin(i * math.tau / 64))
                       for i in range(64))
    elif kind == "RECT" and (len(shape) == 3 or shape[3] == 0):
        points = ((-rx, -ry), (rx, -ry), (rx, ry), (-rx, ry))
    else:
        raise ValueError(f"unsupported native pad shape {shape!r}")
    return Shape(transform(points, center, angle))


def pad_hole(pad, center, angle):
    actual = pad.get("hole")
    if actual is None or actual == [] or actual == ["ROUND", 0]:
        if pad.get("layer") == 12:
            raise ValueError("MULTI pad has no raw drill record")
        return None
    if not isinstance(actual, list) or len(actual) < 2:
        raise ValueError(f"invalid raw drill {actual!r}")
    for key in ("holeOffsetX", "holeOffsetY"):
        if pad.get(key) not in (None, 0):
            raise ValueError("cannot verify nonzero native drill offset")
    # C1's EasyEDA Pro capture returns the raw ROUND/SLOT tuple in mil.
    # The SDK's derived holeGeometry is scaled incorrectly in this release.
    dia = number(actual[1], "raw drill diameter", positive=True)
    if actual[0] == "ROUND":
        return Shape((center,), dia / 2)
    if actual[0] == "SLOT" and len(actual) >= 3:
        length = number(actual[2], "raw slot length", positive=True)
        if length < dia:
            raise ValueError("raw slot length is below its width")
        hole_rotation = number(pad.get("holeRotation") or 0, "slot rotation")
        return stadium(center, length, dia, angle + hole_rotation)
    raise ValueError(f"unsupported raw drill {actual!r}")


def placed_pad(ref, pad, layers):
    center = xy(pad)
    rotation = number(pad.get("rotation"), "rotation")
    layer = pad.get("layer")
    if layer == 12 and pad.get("metallization") is False:
        raise ValueError("net-assigned MULTI pad is non-plated")
    if layer != 12 and layer not in layers:
        raise ValueError(f"unknown pad copper layer {layer!r}")
    solid = pad_shape(pad, center, rotation)
    hole = pad_hole(pad, center, rotation)
    return copper(ref, "pad", layers if layer == 12 else (layer,), (solid,), hole=hole)


def arc_shapes(a, b, width, angle):
    # Signed sweep follows the connector's y-up arc convention. Inscribe its
    # chord capsules by shrinking the radius by the sagitta so they cannot
    # create a path outside the actual routed arc.
    theta = math.radians(angle)
    chord = distance(a, b)
    if not EPS < abs(theta) < math.tau - EPS or chord <= EPS:
        raise ValueError("invalid arc endpoint or sweep")
    offset = chord / (2 * math.tan(theta / 2))
    center = ((a[0] + b[0]) / 2 - offset * (b[1] - a[1]) / chord,
              (a[1] + b[1]) / 2 + offset * (b[0] - a[0]) / chord)
    radius = distance(a, center)
    start = math.atan2(a[1] - center[1], a[0] - center[0])
    sagitta = min(ARC_SAGITTA_MIL, width / 8)
    step = min(math.pi / 2, 4 * math.asin(min(1.0, math.sqrt(sagitta / (2 * radius)))))
    count = math.ceil(abs(theta) / step)
    if count > 10000:
        raise ValueError("arc approximation exceeds the proof limit")
    interior = tuple((center[0] + radius * math.cos(start + theta * i / count),
                      center[1] + radius * math.sin(start + theta * i / count))
                     for i in range(1, count))
    points = (a, *interior, b)
    tube = tuple(Shape((p, q), width / 2 - sagitta) for p, q in zip(points, points[1:]))
    return (Shape((a,), width / 2), *tube, Shape((b,), width / 2))


def route_object(record, kind, layers):
    name = name_of(record, "primitiveId")
    if kind == "vias":
        center = xy(record)
        outer = number(record.get("diameter"), "via diameter", positive=True)
        drill = number(record.get("holeDiameter"), "via drill", positive=True)
        if drill >= outer:
            raise ValueError("via diameter must exceed drill diameter")
        hole = Shape((center,), drill / 2)
        return copper(name, kind, layers, (Shape((center,), outer / 2),), hole=hole)
    layer = record.get("layer")
    if layer not in layers:
        raise ValueError(f"route on unavailable copper layer {layer!r}")
    a, b = xy(record, "startX", "startY"), xy(record, "endX", "endY")
    width = number(record.get("lineWidth"), "lineWidth", positive=True)
    if kind == "arcs":
        solids = arc_shapes(a, b, width, number(record.get("arcAngle"), "arcAngle"))
    else:
        solids = (Shape((a, b), width / 2),)
    return copper(name, kind, (layer,), solids, width=width)


def pad_inventory(board, issues, *, verify_capture):
    entries = {}
    for i, component in enumerate(board["components"]):
        try:
            ref = name_of(component, "designator")
            if verify_capture:
                known = component.get("availability", {}).get("pads")
                if known not in (None, "available") or component.get("padFailures") or component.get("captureErrors", {}).get("pads"):
                    issues.append(f"{ref}: incomplete pad capture")
            pads = component.get("pads")
            if not isinstance(pads, list):
                raise ValueError(f"{ref}: missing pads array")
            for pad in pads:
                pin = name_of(pad, "padNumber")
                label = f"{ref}.{pin}"
                if label in entries:
                    issues.append(f"{label}: duplicate physical pad reference")
                else:
                    entries[label] = net_of(pad), pad
        except (TypeError, AttributeError, ValueError) as exc:
            issues.append(f"components[{i}]: {exc}")
    return entries


def network_summary(elements, endpoints, minimum):
    parent = list(range(len(elements)))

    def find(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, first in enumerate(elements):
        for j in range(i + 1, len(elements)):
            if find(i) != find(j) and contact(first, elements[j]):
                parent[find(j)] = find(i)

    groups = defaultdict(list)
    members = Counter()
    for i, element in enumerate(elements):
        group = find(i)
        members[group] += 1
        if element.kind == "pad":
            groups[group].append(element.name)
    branches = sorted(sorted(pads) for pads in groups.values())
    connected = len(branches) == 1 and len(branches[0]) == len(endpoints)
    isolated = sum(count for group, count in members.items() if group not in groups)
    widths = [element.width for element in elements if element.width is not None]
    below = [element.name for element in elements
             if minimum is not None and element.width is not None and element.width + EPS < minimum]
    counts = Counter(element.kind for element in elements)
    result = {
        "status": "connected" if connected and len(endpoints) > 1 else
                  "single_pad" if connected else "unproven",
        "pads": sorted(endpoints),
        "pad_groups": branches,
        "unmodeled_pads": sorted(set(endpoints) - {pad for branch in branches for pad in branch}),
        "unattached_route_primitives": isolated,
        "lines": counts["lines"],
        "arcs": counts["arcs"],
        "vias": counts["vias"],
        "trace_width_min_mil": min(widths, default=None),
        "trace_width_max_mil": max(widths, default=None),
    }
    if minimum is not None:
        result.update(width_requirement_mil=minimum, below_width_minimum=below,
                      width_check_pass=bool(widths) and not below)
    return result


def validate(board, expected, minimum_widths):
    issues = []
    layers = frozenset((1, 2))
    if board.get("copperLayers") != 2 or board.get("availability", {}).get("layers") != "available":
        issues.append("native capture does not establish the two-layer C1 stackup")
    if board.get("componentsAvailability") != "available":
        issues.append("native capture does not establish complete component inventory")
    if not isinstance(board.get("components"), list):
        raise ValueError("no board components array in native snapshot")
    endpoints = defaultdict(list)
    elements = defaultdict(list)
    entries = pad_inventory(board, issues, verify_capture=True)
    if expected is not None:
        wanted = pad_inventory(expected, issues, verify_capture=False)
        for label in sorted(set(wanted) | set(entries)):
            if label not in entries:
                issues.append(f"{label}: absent from native board")
            elif label not in wanted:
                issues.append(f"{label}: absent from expected PCB input")
            elif entries[label][0] != wanted[label][0]:
                issues.append(f"{label}: board net {entries[label][0]!r} differs from expected {wanted[label][0]!r}")
    for ref, (net, pad) in entries.items():
        if net:
            endpoints[net].append(ref)
            try:
                elements[net].append(placed_pad(ref, pad, layers))
            except ValueError as exc:
                issues.append(f"{ref}: {exc}")
    if not endpoints:
        issues.append("no net-assigned pads captured")

    raw = board.get("copper") or {}
    status = raw.get("availability", {})
    if status.get("routing") != "available" or raw.get("arcsAvailable") is not True:
        issues.append("native route/arc inventory unavailable; capture with easyeda pcb dump --include-copper")
    if status.get("vias") != "available":
        issues.append("native via inventory unavailable")
    netless = []
    seen_ids = set()
    for kind in ("lines", "arcs", "vias"):
        collection = raw.get(kind)
        if not isinstance(collection, list):
            issues.append(f"missing native {kind} array")
            continue
        for i, item in enumerate(collection):
            try:
                obj = route_object(item, kind, layers)
                if obj.name in seen_ids:
                    issues.append(f"duplicate routed primitive ID {obj.name!r}")
                seen_ids.add(obj.name)
                net = net_of(item)
                if net:
                    elements[net].append(obj)
                else:
                    netless.append(obj.name)
            except (ValueError, AttributeError, TypeError) as exc:
                issues.append(f"{kind}[{i}]: {exc}")

    names = set(endpoints) | set(elements) | set(minimum_widths)
    networks = {net: network_summary(elements[net], endpoints[net], minimum_widths.get(net))
                for net in sorted(names)}
    counts = Counter(item["status"] for item in networks.values())
    not_proven = [net for net, item in networks.items() if item["status"] == "unproven"]
    width_fail = [net for net, item in networks.items() if item.get("width_check_pass") is False]
    unattended_copper = [net for net, item in networks.items() if item["unattached_route_primitives"]]
    return {
        "project": board.get("project"),
        "captured_at": board.get("capturedAt"),
        "capture_sha256": board.get("semanticSha256"),
        "capture_identity_verified": (board.get("capture") or {}).get("identityVerified"),
        "passed": not any((issues, netless, not_proven, width_fail, unattended_copper)),
        "scope": "same-net copper touching through component pads, tracks, arcs and vias",
        "capture_issues": issues,
        "netless_route_primitives": netless,
        "unproven_nets": not_proven,
        "width_fail_nets": width_fail,
        "nets_with_unattached_route_primitives": unattended_copper,
        "counts": {"footprinted_pads": len(entries), "assigned_pads": sum(map(len, endpoints.values())),
                   "nets": len(networks), "connected_nets": counts["connected"],
                   "single_pad_nets": counts["single_pad"], "unproven_nets": counts["unproven"],
                   "routed_primitives": len(seen_ids)},
        "limitations": [
            "Pours, fills, plane and polygon regions are excluded. GND passes only with physical routed copper to every pad.",
            "Two-layer C1 stackup only. SDK vias have no from/to layers; C1 uses ordinary through vias.",
            "Read raw mil ROUND/SLOT drill tuple. The C1 SDK capture's derived holeGeometry is ignored.",
            "Noncircular ellipse and curved track contact areas are under-approximated. Drilled-pad pairs require a common copper witness.",
            "This audit checks same-net connection and supplied width floors. Run native DRC and CAM checks for clearances and other manufacturing rules.",
        ],
        "observed_pour_availability": {key: status.get(key, "unknown") for key in ("pours", "poured", "fills", "regions")},
        "nets": networks,
    }


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="easyeda pcb dump --include-copper JSON")
    parser.add_argument("--expect", type=Path, help="expected placed-pad geometry and net names")
    parser.add_argument("--min-width", action="append", default=[], metavar="NET=MIL", help="enforce a trace width floor per net")
    parser.add_argument("--out", type=Path, help="save full JSON report")
    args = parser.parse_args()
    try:
        minimum_widths = {}
        for option in args.min_width:
            name, separator, raw = option.rpartition("=")
            if not separator or not name or name in minimum_widths:
                raise ValueError(f"expected one width entry NET=MIL per net, got {option!r}")
            minimum_widths[name] = number(float(raw), "--min-width", positive=True)
        expected = read_json(args.expect) if args.expect else None
        report = validate(read_json(args.snapshot), expected, minimum_widths)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(2, f"Invalid input: {exc}\n")

    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary = {key: value for key, value in report.items() if key not in ("nets", "limitations")}
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
