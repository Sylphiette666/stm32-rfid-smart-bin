"""Build an identity-bound EasyEDA placement playbook from measured coordinates."""
import argparse
import json
from pathlib import Path


PROJECT_UUID = "80af2d74d1befc16028576cce4c0cc35fb6cd0648af46fa650d6b7a3a9a3e97e"
DOCUMENT_UUID = "bfd06b7ee5e6b47f"


def load(path):
    return json.loads(path.read_text())


def checked_parts(board):
    observed = board["capture"]
    if (
        observed["projectUuid"] != PROJECT_UUID
        or observed["documentUuid"] != DOCUMENT_UUID
        or not observed["identityVerified"]
    ):
        raise ValueError("PCB snapshot does not belong to SmartBin_C1_98/PCB1")
    parts = {part["designator"]: part for part in board["components"]}
    if len(parts) != 126 or len(parts) != len(board["components"]):
        raise ValueError("Expected the original 126 uniquely named footprints")
    return parts


def plan_parts(parts, targets):
    placements = targets["components"]
    refs = {target["ref"] for target in placements}
    if len(placements) != len(refs) or not refs or refs - parts.keys():
        raise ValueError("Invalid or repeated designator in placement plan")
    if targets["unit"] != "mil" or targets["board_mm"] != [98, 98]:
        raise ValueError("Wrong board dimensions or units")
    steps = []
    for target in placements:
        ref = target["ref"]
        part = parts[ref]
        patch = {key: target[key] for key in ("x", "y", "rotation", "layer")}
        if (
            all(abs(float(part[key]) - float(patch[key])) <= 0.005 for key in ("x", "y"))
            and part["rotation"] % 360 == patch["rotation"] % 360
            and part["layer"] == patch["layer"]
        ):
            continue
        steps.append({
            "id": f"move-{ref}", "action": "pcb.component.modify",
            "payload": {"primitiveId": part["primitiveId"], "patch": patch},
        })
    return steps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot", "placements", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--rf-keepout", action="store_true")
    args = parser.parse_args()
    targets = load(args.placements)
    steps = plan_parts(checked_parts(load(args.snapshot)), targets)
    if args.rf_keepout:
        x0, y0, x1, y1 = targets["antenna_keepout_mm"]
        points = [[round(x / 0.0254, 4), round(y / 0.0254, 4)]
                  for x, y in ((x0, y0), (x0, y1), (x1, y1), (x1, y0))]
        steps.append({
            "id": "hc05-antenna-copper-keepout", "action": "pcb.region.create",
            "payload": {"points": points, "layer": 12, "locked": True,
                        "ruleType": ["no-wires", "no-fills", "no-pours"]},
        })
    steps.append({"id": "save", "action": "pcb.save", "assert": {"$.saved": "true"}})
    plan = {"version": 1, "meta": {"name": "SmartBin_C1_98_layout", "doc": DOCUMENT_UUID},
            "steps": steps}
    args.output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
