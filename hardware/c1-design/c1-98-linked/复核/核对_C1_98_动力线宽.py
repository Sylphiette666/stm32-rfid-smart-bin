#!/usr/bin/env python3
"""Prove that every named C1 high-current connection has a route width witness."""

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import sys

C1 = Path(__file__).resolve().parents[2] / "c1-linked"
MIL_MM = 0.0254

sys.path.insert(0, str(C1 / "复核"))
import 核对_C1_铜连通性 as copper  # noqa: E402

LAYERS = frozenset({1, 2})
# All mm. Ground uses a verified cluster, so an alternate path between its
# terminals through wide copper is acceptable.
PATHS = {
    "VBAT_SW": [(3.0, ["J1.1", "J2.1"])],
    "5V_BUS": [(3.0, ["J2.3", "J5.2"]), (1.3, ["J2.3", "M04.L01"])],
    "GND": [(2.8, ["J2.4", "J1.2", "J2.2", "J5.1"]),
            (2.0, ["J2.4", "M04.L03"]), (2.0, ["M04.L03", "M04.L08"])],
    "MOTOR_A1": [(1.0, ["M04.L04", "J3.1"])],
    "MOTOR_A2": [(1.0, ["M04.L05", "J3.2"])],
    "MOTOR_B1": [(1.0, ["M04.L07", "J4.1"])],
    "MOTOR_B2": [(1.0, ["M04.L06", "J4.2"])],
}


def parent_paths(items, start):
    neighbors = defaultdict(list)
    for i, first in enumerate(items):
        for j, second in enumerate(items[i + 1:], i + 1):
            if copper.contact(first, second):
                neighbors[i].append(j)
                neighbors[j].append(i)
    parents = {start: None}
    queue = deque([start])
    while queue:
        parent = queue.popleft()
        for neighbor in neighbors[parent]:
            if neighbor not in parents:
                parents[neighbor] = parent
                queue.append(neighbor)
    return parents


def inspect(board, *, include_vias=True, trunk_only=False, l08_local_mm=2.0):
    issues = []
    endpoints = copper.pad_inventory(board, issues, verify_capture=False)
    if issues:
        raise ValueError(issues)
    routes = defaultdict(list)
    for kind in ("lines", "arcs", "vias"):
        for item in board["copper"].get(kind, []):
            if item["net"] in PATHS:
                routes[item["net"]].append((kind, item, copper.route_object(item, kind, LAYERS)))
    result = []
    for net, proofs in PATHS.items():
        assigned = [(name, raw) for name, (known, raw) in endpoints.items() if known == net]
        for requirement_mm, required in proofs:
            if trunk_only and net in ("5V_BUS", "GND") and requirement_mm < 2.8:
                continue
            if required == ["M04.L03", "M04.L08"]:
                requirement_mm = l08_local_mm
            items = [copper.placed_pad(name, raw, LAYERS) for name, raw in assigned]
            present = {item.name: i for i, item in enumerate(items)}
            records = {}
            for kind, raw, item in routes[net]:
                if kind == "vias":
                    # The 0.8 / 0.4 mm barrel preserves the former MOTOR_B1 via
                    # diameter. Main 3 mm / 2.8 mm trunks require copper without a via.
                    if not include_vias or requirement_mm >= 2.8:
                        continue
                    if raw["diameter"] * MIL_MM < .796 or raw["holeDiameter"] * MIL_MM < .399:
                        continue
                elif item.width * MIL_MM + .00128 < requirement_mm:
                    continue
                items.append(item)
                records[item.name] = raw
            start, *targets = required
            parents = parent_paths(items, present[start])
            for target in targets:
                path = []
                cursor = present[target]
                if cursor in parents:
                    while parents[cursor] is not None:
                        path.append(items[cursor])
                        cursor = parents[cursor]
                    path.append(items[cursor])
                result.append({
                    "net": net, "from": start, "to": target,
                    "required_min_trace_mm": requirement_mm,
                    "verified": bool(path),
                    "min_trace_mm": min((round(item.width * MIL_MM, 6) for item in path if item.width is not None), default=None),
                    "vias": [
                        {"id": item.name, "pad_mm": records[item.name]["diameter"] * MIL_MM,
                         "drill_mm": records[item.name]["holeDiameter"] * MIL_MM}
                        for item in path if item.kind == "vias"
                    ],
                    "witness": [item.name for item in reversed(path)],
                })
    return {"passed": all(entry["verified"] for entry in result), "paths": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_dump", type=Path)
    parser.add_argument("--trunk-only", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--l08-local-mm", type=float, default=2.0,
                        help="allow an explicit revised width only for M04.L08–L03")
    args = parser.parse_args()
    if not 1.0 <= args.l08_local_mm <= 2.8:
        parser.error("--l08-local-mm must be between 1 mm and 2.8 mm")
    result = inspect(json.loads(args.native_dump.read_bytes()), trunk_only=args.trunk_only,
                     l08_local_mm=args.l08_local_mm)
    summary = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(summary)
    else:
        print(summary, end="")
    return int(not result["passed"])


if __name__ == "__main__":
    sys.exit(main())
