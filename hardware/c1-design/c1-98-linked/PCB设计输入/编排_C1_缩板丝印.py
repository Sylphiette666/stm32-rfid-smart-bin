"""Place current reference text away from exposed copper on either PCB side."""

import argparse
import json
from itertools import product
from pathlib import Path


def shifted(box, x, y):
    return (box[0] + x, box[1] + y, box[2] + x, box[3] + y)


def expanded(box, clearance):
    return (box[0] - clearance, box[1] - clearance,
            box[2] + clearance, box[3] + clearance)


def meets(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def bbox(geometry, upper=False):
    keys = ("MinX", "MinY", "MaxX", "MaxY") if upper else ("minX", "minY", "maxX", "maxY")
    return tuple(geometry[key] for key in keys)


def pad_box(pad):
    half_width, half_height = pad["width"] / 2, pad["height"] / 2
    return shifted((-half_width, -half_height, half_width, half_height), pad["x"], pad["y"])


def locate(board):
    xs, ys = zip(*board["outline"]["points"])
    left, right = min(xs) + 18, max(xs) - 18
    bottom, top = min(ys) + 18, max(ys) - 18
    components = {c["primitiveId"]: c for c in board["components"]}
    all_pads = [p for c in components.values() for p in c["pads"]]
    by_layer = {
        layer: [expanded(pad_box(p), 10) for p in all_pads if p["layer"] in (layer - 2, 12)]
        for layer in (3, 4)
    }
    for region in board["copper"]["fills"]:
        if region["layer"] == 12:
            for obstacles in by_layer.values():
                obstacles.append(expanded(bbox(region["bbox"]), 14))
    text = sorted((label for label in board["silk"] if label.get("visible")),
                  key=lambda p: (not p["Text"].startswith(("J", "M")), p["Text"]))
    positions, unresolved = [], []

    for label in text:
        rect = bbox(label["BBox"], upper=True)
        obstacles = by_layer[label["Layer"]]
        board_component = components.get(label["CompID"])
        off = (0, 0)
        if board_component:
            x, y = board_component["x"], board_component["y"]
            off = (x - (rect[0] + rect[2]) / 2, y - (rect[1] + rect[3]) / 2)
        step = 13
        grid = range(-12 * step, 12 * step + 1, step)
        candidates = sorted(
            {(dx + origin[0], dy + origin[1])
             for dx, dy in product(grid, repeat=2) for origin in ((0, 0), off)},
            key=lambda offset: (offset[0] ** 2 + offset[1] ** 2, offset),
        )
        for dx, dy in candidates:
            shifted_rect = shifted(rect, dx, dy)
            x0, y0, x1, y1 = shifted_rect
            if x0 < left or y0 < bottom or x1 > right or y1 > top:
                continue
            if any(meets(shifted_rect, p) for p in obstacles):
                continue
            obstacles.append(expanded(shifted_rect, 4))
            if abs(dx) + abs(dy) > 0.005:
                positions.append((label["ID"], label["Text"], label["X"] + dx, label["Y"] + dy))
            break
        else:
            unresolved.append(label["Text"])
    return positions, unresolved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    board = json.loads(args.board.read_text())
    assert board["capture"]["projectName"] == "SmartBin_C1_98"
    positions, unresolved = locate(board)
    steps = [{"id": f"move-label-{i}-{text}", "action": "pcb.silk.set",
              "payload": {"primitiveIds": [part_id], "x": round(x, 4), "y": round(y, 4)}}
             for i, (part_id, text, x, y) in enumerate(positions)]
    steps.append({"id": "save", "action": "pcb.save", "assert": {"$.saved": "true"}})
    plan = {"version": 1, "meta": {"name": "SmartBin_C1_98_silk",
            "doc": board["capture"]["documentUuid"]}, "steps": steps}
    args.plan.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"moved": len(positions), "unresolved": unresolved}, ensure_ascii=False))


if __name__ == "__main__":
    main()
