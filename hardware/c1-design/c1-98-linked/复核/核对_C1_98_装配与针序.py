"""Reconcile the 98 mm PCB export with the design and matching print datums."""

import argparse
import csv
import json
from math import hypot
from pathlib import Path


MM_PER_MIL = 0.0254
LOCAL_HOLES = [(6, 6), (6, 92), (92, 6), (92, 92)]
CHASSIS_DATUM = (47, 70)


def read(path):
    return json.loads(path.read_text())


def pins_for(board):
    return {
        (component["designator"], pin["padNumber"]): (pin.get("net") or "")
        for component in board["components"]
        for pin in component["pads"]
    }


def cutouts(board):
    for shape in board["copper"]["fills"]:
        if shape.get("layer") != 12 or shape.get("net"):
            continue
        path = shape["source"]
        if path[2] != "L" or not all(isinstance(v, (int, float)) for v in path[3:]):
            raise ValueError("Unexpected cutout geometry")
        number_pairs = [*path[:2], *path[3:]]
        xs = [value * MM_PER_MIL for value in number_pairs[::2]]
        ys = [value * MM_PER_MIL for value in number_pairs[1::2]]
        yield [(max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2,
               max(xs) - min(xs), max(ys) - min(ys)]


def check(board, baseline, target, pins_table):
    assert board["capture"]["projectName"] == "SmartBin_C1_98"
    assert board["capture"]["identityVerified"]
    assert len(board["components"]) == 126
    expected_refs = {part["ref"]: part for part in target["components"]}
    assert len(expected_refs) == 126
    assert set(expected_refs) == {part["designator"] for part in board["components"]}

    outline = board["outline"]["points"]
    expected_outline = {(0, 0), (0, 98), (98, 98), (98, 0)}
    assert {(round(x * MM_PER_MIL, 4), round(y * MM_PER_MIL, 4))
            for x, y in outline} == expected_outline
    actual_holes = sorted(tuple(round(v, 3) for v in hole) for hole in cutouts(board))
    assert actual_holes == [(x, y, 3.2, 3.2) for x, y in LOCAL_HOLES]

    pads = pins_for(board)
    assert pins_for(baseline) == pads and len(pads) == 438
    for row in pins_table:
        assert pads[row["位号"], row["针号"]] == row["母板网名"], row

    for measured in board["components"]:
        expected = expected_refs[measured["designator"]]
        assert (
            hypot(measured["x"] - expected["x"], measured["y"] - expected["y"]) < 0.1
            and measured["rotation"] % 360 == expected["rotation"] % 360
            and measured["layer"] == expected["layer"]
        ), (measured["designator"], "pose mismatch")

    return {
        "project": board["capture"]["projectName"],
        "pcb_size_mm": [98, 98],
        "pcb_corner_centers_mm": [list(x[:2]) for x in actual_holes],
        "pcb_corner_diameter_mm": 3.2,
        "required_chassis_centers_mm": [
            [x + CHASSIS_DATUM[0], y + CHASSIS_DATUM[1]] for x, y in LOCAL_HOLES
        ],
        "hole_spacing_mm": [86, 86],
        "layer_count": board["copperLayers"],
        "verified_footprint_poses": len(expected_refs),
        "verified_original_pad_net_assignments": len(pads),
        "verified_harness_pins": len(pins_table),
        "refs_on_bottom": sorted(part["designator"] for part in board["components"]
                                 if part["layer"] == 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("board", "baseline", "target", "pins_csv"):
        parser.add_argument(key, type=Path)
    parser.add_argument("print_geometry", type=Path)
    args = parser.parse_args()
    with args.pins_csv.open(encoding="utf-8-sig", newline="") as source:
        table = list(csv.DictReader(source))
    result = check(read(args.board), read(args.baseline), read(args.target), table)
    printing = read(args.print_geometry)
    assert printing["PCB外形_mm"] == result["pcb_size_mm"]
    assert printing["PCB外形原点在下平台_mm"] == list(CHASSIS_DATUM)
    assert printing["PCB安装孔径_mm"] == result["pcb_corner_diameter_mm"]
    assert printing["PCB安装孔中心距_mm"] == result["hole_spacing_mm"]
    assert sorted(printing["安装组合"]["PCB孔"]) == result["required_chassis_centers_mm"]
    assert not printing["PCB裸板实体正体积干涉_mm3"]
    assert not printing["PCB板底空间正体积干涉_mm3"]
    result.update(pcb_to_print_aligned=True, pcb_seating_z_mm=printing["承托Z_mm"],
                  nominal_bottom_clearance_mm=printing["PCB底面名义净高_mm"])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
