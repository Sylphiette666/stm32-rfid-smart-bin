"""Compile and apply the reviewed C1 inputs through EasyEDA's typed commands."""

import argparse
import json
from math import ceil, isclose
from pathlib import Path
import subprocess
import time


INPUT = Path(__file__).resolve().parent
ROOT = INPUT.parent
STATE = ROOT / ".easyeda" / "C1-assembly"
PROJECT = "SmartBin_C1"
PROJECT_UUID = "58ab7d01ea1d530b8a4badcc6c9f3237926133bfba49317194a99e852b722f63"
SCHEMATIC_UUID = "0ba5fa3ded34329e"
PCB_UUID = "bfd06b7ee5e6b47f"
P1_UUID = "a2b8fd9544dca9c9"
LIBRARY = "SmartBin_C1_Module_Sockets"
PRIMARY_MODULES = {"M01", "M02", "M04", "M06"}
NATIVE_CLI = "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def run(*args, doc=None, plain=False, timeout=90):
    command = ["easyeda", *map(str, args), "--project", PROJECT]
    if doc is not None:
        command += ["--doc", doc]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError((command[:9], proc.returncode, proc.stderr, proc.stdout)) from error
    if proc.returncode or (not plain and payload.get("ok") is not True):
        raise RuntimeError((command[:9], proc.returncode, proc.stderr, payload))
    return payload if plain else payload["result"]


def reload_saved(doc):
    proc = subprocess.run(["easyeda", "doc", "reload", doc, "--json", "--project", PROJECT],
                          capture_output=True, text=True, timeout=90)
    data = json.loads(proc.stdout)
    if not proc.returncode and data.get("saved") is True and data.get("reloaded") == doc:
        return data
    if (data.get("saved") is True and data.get("closed") is True and not data.get("reloaded")
            and data.get("failedStage") == "close-settle"):
        active = run("project", "doc")
        if active.get("uuid") != doc:
            subprocess.run(["easyeda", "doc", "open", doc, "--project", PROJECT], check=True,
                           capture_output=True, text=True, timeout=45)
            state = run("doc", "ready", doc, "--json", plain=True)
            assert state.get("ready") is True and state["active"]["documentUuid"] == doc, state
            return {"saved": True, "reloaded": doc, "nativeCloseRecovery": state}
    raise RuntimeError((doc, proc.stderr, data))


def check_project():
    actual = run("project", "info")
    uuid = actual.get("uuid") or actual.get("projectUuid")
    if uuid is None:
        uuid = actual.get("project", {}).get("uuid")
    if uuid != PROJECT_UUID:
        raise RuntimeError(("Unexpected active EasyEDA project", actual))


def inspect_saved_footprint(asset, path):
    active = run("project", "doc")
    assert active["uuid"] == asset and active["documentType"] == "footprint", active
    sessions = json.loads(subprocess.check_output([NATIVE_CLI, "session", "list"], timeout=10))
    queue = [session["sessionId"] for session in sessions["value"]
             if Path(session["title"].split(" |", 1)[0]).name == PROJECT]
    assert len(queue) == 1, sessions
    code = """
const ps = await eda.pcb_PrimitivePad.getAll();
const lines = await eda.pcb_PrimitivePolyline.getAll();
return {pads:ps.map(p=>({number:p.getState_PadNumber(),x:p.getState_X(),y:p.getState_Y(),
    shape:p.getState_Pad(),hole:p.getState_Hole(),layer:p.getState_Layer(),
    rotation:p.getState_Rotation(),metallization:p.getState_Metallization()})), lines:lines.length};
"""
    response = json.loads(subprocess.check_output(
        [NATIVE_CLI, "invoke", "--session", queue[0], "--code", code], timeout=15))
    assert response["ok"], response
    wanted = read(path)
    actual = response["value"]
    by_num = {p["number"]: p for p in actual["pads"]}
    assert len(by_num) == len(wanted["pads"]) and actual["lines"] == len(wanted.get("lines", [])), actual
    for pin in wanted["pads"]:
        found = by_num[pin["number"]]
        assert all(isclose(found[key],pin[key],abs_tol=.12) for key in ("x","y")), (pin,found)
        assert found["layer"] == pin["layer"] and found["rotation"] == pin.get("rotation",0), (pin,found)
        assert found["shape"][0] == pin["shape"][0] and found["metallization"] == pin.get("metallization",True), (pin,found)
        if pin["shape"][0] in {"RECT","ELLIPSE"}:
            assert all(isclose(a,b,abs_tol=.12) for a,b in zip(found["shape"][1:3],pin["shape"][1:3])), (pin,found)
        assert found["hole"] == pin.get("hole"), (pin,found)
    assert run("project", "doc")["uuid"] == asset
    assert run("pcb", "save")["saved"] is True
    return {"verified": True, "tabId": active["tabId"]}


def library_asset(kind, name, path, record):
    if "uuid" not in record:
        made = run("lib", kind, "create", "--library", LIBRARY, "--name", name)
        assert made["verified"] and made["libraryUuid"] == LIBRARY, made
        record["uuid"] = made["uuid"]
        write(STATE / "assets.json", assets)
    if record.get("built"):
        return record
    try:
        result = run("lib", kind, "build", "--library", LIBRARY, "--uuid", record["uuid"],
                     "--spec", path, timeout=120)
    except RuntimeError as error:
        if kind != "footprint" or "writeStall" not in str(error):
            raise
        result = inspect_saved_footprint(record["uuid"], path)
        record["verified_after_timeout"] = "Native pad geometry and line inventory matched; explicit save returned true."
    assert result["verified"], result
    record["built"] = True
    write(STATE / "assets.json", assets)
    if result.get("tabId"):
        try:
            run("call", "document.close", "--payload",
                json.dumps({"uuid": record["uuid"], "tabId": result["tabId"]}))
        except RuntimeError as error:
            print("Saved library tab remains open", record["uuid"], str(error)[:140], flush=True)
    return record


def build_assets(manifest):
    for key, device in manifest["devices"].items():
        for attr, table in (("symbol", "symbols"), ("footprint", "footprints")):
            geometry_key = device[attr]
            record = assets[attr].setdefault(geometry_key, {})
            library_asset(attr, f"C1_{geometry_key}", manifest["folder"] / manifest[table][geometry_key], record)
        if key in assets["device"]:
            continue
        sym = assets["symbol"][device["symbol"]]["uuid"]
        fp = assets["footprint"][device["footprint"]]["uuid"]
        args = ["lib", "device", "create", "--library", LIBRARY, "--name", device["name"],
                "--designator", device["ref_prefix"], "--symbol-library", LIBRARY, "--symbol-uuid", sym,
                "--footprint-library", LIBRARY, "--footprint-uuid", fp]
        if device.get("mpn"):
            args += ["--mpn", device["mpn"]]
        if device.get("supplier_id"):
            args += ["--supplier-id", device["supplier_id"]]
        props = device.get("properties", {}).copy()
        if device.get("value"):
            props.setdefault("Value", device["value"])
        if props:
            args += ["--properties", json.dumps(props, ensure_ascii=False)]
        result = run(*args)
        assert result["verified"] and result["libraryUuid"] == LIBRARY, result
        assets["device"][key] = result["uuid"]
        write(STATE / "assets.json", assets)
        print("Device", key, result["uuid"], flush=True)


def require_pin_match(instance, definition):
    expected = set(instance["pins"])
    actual = {pin["number"] for pin in definition["pins"]}
    if expected != actual:
        raise ValueError((instance["ref"], "symbol versus circuit", sorted(expected ^ actual)))


def pin_escape(pin, net):
    left = pin["rotation"] == 180
    if not left and pin["rotation"] != 0:
        raise ValueError(("A horizontal pin is required", pin))
    text = 4.5 * len(net) + 10
    distance = max(40, ceil(text / 5) * 5) if left else 35
    return ("left" if left else "right"), distance, text


def diagram_envelope(symbol, instance):
    outline = symbol["outline"]
    envelope = [min(outline[::2]) - 4, min(outline[1::2]) - 4,
                max(outline[::2]) + 4, max(outline[1::2]) + 20]
    for pin in symbol["pins"]:
        x, y = pin["x"], pin["y"]
        net = instance["pins"][pin["number"]]
        if net:
            direction, length, label_width = pin_escape(pin, net)
            endpoint = x + (-length if direction == "left" else length)
            envelope[0] = min(x, endpoint, envelope[0])
            envelope[2] = max(x, endpoint + label_width, envelope[2])
        else:
            envelope[0] = min(envelope[0], x - 8)
            envelope[2] = max(envelope[2], x + 8)
        envelope[1] = min(envelope[1], y - 8)
        envelope[3] = max(envelope[3], y + 14)
    return envelope


def page_plan(manifest, title):
    queue = []
    for instance in manifest["instances"]:
        symbol_path = manifest["symbols"][manifest["devices"][instance["device"]]["symbol"]]
        definition = read(manifest["folder"] / symbol_path)
        require_pin_match(instance, definition)
        queue.append((instance, definition, diagram_envelope(definition, instance)))
    pages = []
    pending = []
    x_cursor, top, row_height = 36, 793, 0
    for instance, definition, box in queue:
        width, height = box[2] - box[0], box[3] - box[1]
        if x_cursor + width > 1134:
            x_cursor, top, row_height = 36, top - row_height - 24, 0
        if top - height < 224:
            pages.append(pending)
            pending = []
            x_cursor, top, row_height = 36, 793, 0
        x = ceil((x_cursor - box[0]) / 5) * 5
        y = int((top - box[3]) // 5) * 5
        assert x + box[2] < 1150 and y + box[1] > 210, (instance["ref"], box)
        pending.append((instance, definition, x, y))
        x_cursor = x + box[2] + 30
        row_height = max(row_height, top - (y + box[1]))
    if pending:
        pages.append(pending)
    return [(f"{title} {i:02d}" if len(pages) > 1 else title, parts)
            for i, parts in enumerate(pages, 1)]


def schematic_pages():
    response = run("call", "schematic.pages.list")
    if "pages" in response:
        return {page["name"]: page["uuid"] for page in response["pages"]}
    raise RuntimeError(("Unknown EasyEDA page list", response))


def make_page(name):
    pages = schematic_pages()
    if name in pages:
        return pages[name]
    made = run("sch", "page-new", "--schematic", SCHEMATIC_UUID)
    uuid = made.get("pageUuid") or made.get("uuid")
    assert uuid and uuid not in pages.values(), made
    run("sch", "page-rename", "--page", uuid, "--name", name)
    return uuid


def verify_page(page, instances):
    wanted = {i["ref"]: i["pins"] for i in instances}
    for _ in range(4):
        response = run("sch", "read", doc=page)
        pieces = {c["designator"]: c for c in response["components"] if c.get("designator")}
        if set(pieces) == set(wanted) and all(p.get("uniqueId") for p in pieces.values()):
            break
        time.sleep(.45)
    assert set(pieces) == set(wanted), (page, sorted(set(pieces) ^ set(wanted)))
    verified = {}
    for ref, part in pieces.items():
        current = {pin["number"]: pin["net"] or None for pin in part["pins"]}
        assert wanted[ref] == current and part.get("uniqueId"), (ref, wanted[ref], current)
        verified[ref] = {"uniqueId": part["uniqueId"], "pins": current, "page": page}
    return verified


def add_page(name, payload):
    doc = make_page(name)
    parts = run("sch", "list", doc=doc)["components"]
    current = {c["designator"]: c for c in parts if c.get("designator") and c.get("type") != "netLabel"}
    refs = {part["ref"] for part, _, _, _ in payload}
    if set(current) - refs:
        raise RuntimeError(("Unrecognized part in generated C1 page", doc, sorted(set(current) - refs)))
    for instance, symbol, x, y in payload:
        ref = instance["ref"]
        if ref in current:
            actual = current[ref]
            assert abs(actual["x"] - x) < .1 and abs(actual["y"] - y) < .1, (ref, actual)
            continue
        placed = run("sch", "place", "--lib", LIBRARY, "--uuid", assets["device"][instance["device"]],
                     "--designator", ref, "--unique-id", f"c1_{ref.lower()}", "--x", x, "--y", y, doc=doc)
        assert placed["component"]["designator"] == ref, placed
        if instance.get("dnp"):
            run("sch", "modify", "--id", placed["primitiveId"],
                "--patch", '{"addIntoBom":false}', doc=doc)
    measured = run("sch", "geometry", doc=doc)
    measured = {c["designator"]: c for c in measured["components"] if c["designator"] in refs}
    live = run("sch", "read", doc=doc)
    nets = {c["designator"]: {pin["number"]: pin["net"] or None for pin in c["pins"]}
            for c in live["components"] if c.get("designator") in refs}
    for instance, symbol, x, y in payload:
        ref = instance["ref"]
        native_pins = {pin["pinNumber"]: pin for pin in measured[ref]["pins"]}
        nc = []
        for pin in symbol["pins"]:
            key = pin["number"]
            real = native_pins[key]
            assert abs(real["x"] - pin["x"] - x) <= .1 and abs(real["y"] - pin["y"] - y) <= .1, (ref, pin, real)
            assert real["rotation"] == pin["rotation"], (ref, pin, real)
            want = instance["pins"][key]
            was = nets.get(ref, {}).get(key)
            if was is not None and was != want:
                raise RuntimeError((ref, key, "unexpected live pin network", was, want))
            if want is None:
                if not real.get("noConnected"):
                    nc.append(key)
                continue
            if was == want:
                continue
            direction, distance, _ = pin_escape(pin, want)
            connected = run("sch", "connect", "--pin", f"{ref}:{key}", "--kind", "net_label",
                            "--net", want, "--direction", direction, "--offset", distance, doc=doc)
            assert connected.get("wirePrimitiveId"), connected
        if nc:
            run("sch", "no-connect", "--designator", ref, "--pin", ",".join(nc), doc=doc)
        print("Schematic", name, ref, flush=True)
    saved = reload_saved(doc)
    assert saved["saved"] is True and saved["reloaded"] == doc, saved
    entries = verify_page(doc, [p[0] for p in payload])
    assignments.update(entries)
    write(STATE / "schematic_pins.json", assignments)


def placed_board():
    snapshot = run("pcb", "dump", doc=PCB_UUID, plain=True)
    return {p["designator"]: p for p in snapshot["components"]}


def add_pcb(placement, parts):
    current = placed_board()
    for instance in parts:
        ref = instance["ref"]
        intended = placement[ref]
        x, y = intended["pcb_anchor_mil"]
        angle = intended.get("rotation_deg", 0)
        confirmed = assignments[ref]
        assert instance["pins"] == confirmed["pins"], (ref, instance["pins"], confirmed)
        selected = {key: value for key, value in confirmed["pins"].items() if value}
        if ref in current:
            candidate = current[ref]
            equal = (candidate.get("uniqueId") == confirmed["uniqueId"]
                     and abs(candidate["x"] - x) < .1 and abs(candidate["y"] - y) < .1
                     and {p["padNumber"]: p["net"] or None for p in candidate["pads"]} == confirmed["pins"])
            if not equal:
                raise RuntimeError((ref, "Existing PCB instance differs", intended, candidate))
            continue
        created = run("pcb", "add-component", "--library", LIBRARY, "--uuid", assets["device"][instance["device"]],
                      "--designator", ref, "--unique-id", confirmed["uniqueId"], "--x", x, "--y", y,
                      "--rotation", angle, "--nets", json.dumps(selected), doc=PCB_UUID)
        assert created["primitiveId"], created
        print("PCB", ref, created["primitiveId"], flush=True)
    saved = reload_saved(PCB_UUID)
    assert saved["saved"] is True and saved["reloaded"] == PCB_UUID
    current = placed_board()
    for item in parts:
        ref = item["ref"]
        assert current[ref]["uniqueId"] == assignments[ref]["uniqueId"], ref
        assert {p["padNumber"]: p["net"] or None for p in current[ref]["pads"]} == item["pins"], ref
    write(STATE / "board_components.json", current)


def as_manifest(kind):
    if kind == "modules":
        folder = INPUT / "嘉立创剩余模块"
        src = read(folder / "placements.json")["modules"]
        devices, symbols, footprints, items = {}, {}, {}, []
        for ref, item in src.items():
            symbols[ref] = f"{ref}_母座.symbol.json"
            footprints[ref] = f"{ref}_母座.footprint.json"
            devices[ref] = {"name": f"C1_{ref}_Socket", "symbol": ref, "footprint": ref, "ref_prefix": "M",
                            "mpn": item.get("mpn") or "", "value": item.get("model", "")}
            items.append({"ref": ref, "device": ref, "pins": {p["number"]: p["net"] for p in item["pins"]}})
        return {"folder": folder, "devices": devices, "symbols": symbols, "footprints": footprints,
                "instances": items, "placement": src}
    if kind == "connectors":
        folder = INPUT / "外接接口"
        data = read(folder / "接口放置.json")
        devices, symbols, footprints, items, placement = {}, {}, {}, [], {}
        for row in data["placements"]:
            key = row["library_key"]
            symbols[key] = row["symbol"]
            footprints[key] = row["footprint"]
            devices[key] = {"name": f"C1_{key}", "symbol": key, "footprint": key,
                            "ref_prefix": "J", "mpn": row.get("mpn") or ""}
            items.append({"ref": row["ref"], "device": key, "pins": row["pins"]})
            placement[row["ref"]] = {"pcb_anchor_mil": row["xy_mil"], "rotation_deg": row.get("rotation_deg", 0)}
        return {"folder": folder, "devices": devices, "symbols": symbols, "footprints": footprints,
                "instances": items, "placement": placement}
    folder = INPUT / "板载器件库"
    data = read(folder / "manifest.json")
    data["folder"] = folder
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("plan", "library", "schematic", "pcb", "check"))
    parser.add_argument("kind", choices=("modules", "connectors", "onboard", "all"))
    parser.add_argument("--page", help="run only this exact generated schematic page")
    args = parser.parse_args()
    if args.phase != "plan":
        check_project()
    kinds = ("modules", "connectors", "onboard") if args.kind == "all" else (args.kind,)
    manifests = {kind: as_manifest(kind) for kind in kinds}
    titles = {"modules": "可插拔模块", "connectors": "板边接口", "onboard": "母板电路"}
    for kind, manifest in manifests.items():
        if args.phase == "library":
            build_assets(manifest)
        elif args.phase in {"plan", "check", "schematic"}:
            for name, payload in page_plan(manifest, titles[kind]):
                if args.page and args.page != name:
                    continue
                if args.phase == "plan":
                    print(name, [(i["ref"], x, y) for i, _, x, y in payload])
                elif args.phase == "schematic":
                    add_page(name, payload)
                else:
                    doc = schematic_pages()[name]
                    assignments.update(verify_page(doc, [p[0] for p in payload]))
                    write(STATE / "schematic_pins.json", assignments)
        else:
            placement = (read(STATE / "onboard_placement.json") if kind == "onboard"
                         else manifest["placement"])
            add_pcb(placement, manifest["instances"])


if __name__ == "__main__":
    empty = {"symbol": {}, "footprint": {}, "device": {}}
    assets = read(STATE / "assets.json") if (STATE / "assets.json").exists() else empty
    assignments = read(STATE / "schematic_pins.json") if (STATE / "schematic_pins.json").exists() else {}
    main()
