"""Package SmartBin C1 100 mm integrated upper platform & mounts into 3 Bambu P2S R3D PETG 3MF plates.

Printer: Bambu Lab P2S, 0.4 mm nozzle, Textured PEI plate (256 x 256 x 256 mm)
Material: R3D PETG @BBL P2S 0.4 nozzle (250 C nozzle, 60 C bed, flow 0.95, max vol speed 12 mm3/s)
Support: Easy-remove auto slim tree support tuned for PETG (tree(auto) + tree_slim)
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[2]
STL_DIR = ROOT / "源设计/零件STL"
CHECK_DIR = ROOT / "装配与核验"
OUT_3MF = ROOT / "P2S打印工程"
BOM = json.loads((CHECK_DIR / "零件与打印方向.json").read_text(encoding="utf-8"))

# Use the verified P2S R3D PETG easy-support template from the workspace
TEMPLATE = (
    REPO_ROOT
    / "hardware/mechanical/print-backup/easy-support-20261104/projects"
    / "P2S_UPPER_INTEGRATED_R3D_PETG_EASYSUPPORT_0.28.3mf"
)
CLI = "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"

CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
ET.register_namespace("", CORE)
ET.register_namespace("p", PROD)
q = lambda tag: f"{{{CORE}}}{tag}"
pp = lambda tag: f"{{{PROD}}}{tag}"
rn = lambda tag: f"{{{REL}}}{tag}"
to_xml = lambda root: ET.tostring(root, encoding="utf-8", xml_declaration=True)


def id_for(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "local.smartbin/c1-upper-petg/" + name))


def trans(x: float, y: float, z: float) -> str:
    return f"1 0 0 0 1 0 0 0 1 {x:.7f} {y:.7f} {z:.7f}"


# Plate layouts: (part_name, lower_left_x, lower_left_y) on 256 x 256 mm P2S bed.
# Generous >= 10 mm separation for clean brim and slim tree support trunks!
LAYOUTS: dict[int, list[tuple[str, float, float]]] = {
    # Plate 1: U01 (240 x 190 x 185 mm) centered flat upright -> X in [8, 248], Y in [33, 223]!
    1: [
        ("U01_Upper_Platform_Bin_Body", 8.0, 33.0),
    ],
    # Plate 2: U02 (117x146), U03 (117x146), U11 (29x142.8), U18 (50x19)
    # Wait: U02 (117) + gap(12) + U03 (117) = 246 -> rotate U02/U03 or arrange cleanly!
    # Look: X=12..129 (U02 117x146 -> Y=12..158), X=12..129? Wait: 117+117=234 -> X: [7, 124] and [133, 250] (9mm gap)
    # Even better: pack U02 at (7, 12) [117x146 -> X 7..124, Y 12..158],
    # U03 at (132, 12) [117x146 -> X 132..249, Y 12..158],
    # U11 (rotated 90 deg -> 142.8x29! Wait: we pack in STL natural orientation; U11 is 29x142.8 -> let's rotate U11 in layout?
    # Better: keep 0 deg in STL or allow optional rot90 in LAYOUTS!)
    # Let's support (name, x, y, rot_z_deg)!
}

LAYOUTS_ROT: dict[int, list[tuple[str, float, float, int]]] = {
    1: [
        ("U01_Upper_Platform_Bin_Body", 8.0, 33.0, 0),
    ],
    2: [
        # U02 rotated 90 deg: 146x117 -> X[8, 154], Y[6, 123]
        ("U02_Front_Console_Housing", 8.0, 6.0, 90),
        # U03 rotated 90 deg: 146x117 -> X[8, 154], Y[134, 251] (11 mm clear gap, U03 has zero supports!)
        ("U03_Front_Control_Panel", 8.0, 134.0, 90),
        # U11 at 0 deg: 29x142.8 -> X[176, 205], Y[16, 158.8] (22 mm right of U02/U03!)
        ("U11_Ultrasonic_Carrier_Beam", 176.0, 16.0, 0),
        # U18 rotated 90 deg: 19x50 -> X[220, 239], Y[16, 66] (15 mm right of U11!)
        ("U18_KCD1_Switch_Box", 220.0, 16.0, 90),
    ],
    3: [
        # Row 1 (Y=18..65):
        ("U16_Light_Sensor_Back", 16.0, 18.0, 0),       # 46x27 -> X[16,62], Y[18,45]
        ("U17_Light_Sensor_Frame", 74.0, 18.0, 0),      # 46x27 -> X[74,120], Y[18,45]
        ("U15_DHT11_Vent_Cover", 132.0, 18.0, 0),       # 36x24 -> X[132,168], Y[18,42]
        ("U19_KCD1_Insert_Plate", 180.0, 18.0, 0),      # 36.4x14.4 -> X[180,216.4], Y[18,32.4]
        # Row 2 (Y=60..108):
        ("U13_F3_Beam_Mount", 16.0, 60.0, 0),           # 36x27 -> X[16,52], Y[60,87]
        ("U13_F3_Beam_Mount", 64.0, 60.0, 0),           # 36x27 -> X[64,100], Y[60,87]
        ("U14_F3_Back_Cap", 112.0, 60.0, 0),            # 33x10 -> X[112,145], Y[60,70]
        ("U14_F3_Back_Cap", 112.0, 80.0, 0),            # 33x10 -> X[112,145], Y[80,90]
        ("U10_Lid_Switch_Bracket", 160.0, 60.0, 0),     # 26x36 -> X[160,186], Y[60,96]
        ("U08_Approach_IR_Carrier", 200.0, 60.0, 0),    # 15x42 -> X[200,215], Y[60,102]
        # Row 3 (Y=116..165):
        ("U05_Encoder_Pin_Shroud", 16.0, 116.0, 0),     # 36x13 -> X[16,52], Y[116,129]
        ("U06_Button_Cradle", 64.0, 116.0, 0),          # 20.7x28 -> X[64,84.7], Y[116,144]
        ("U06_Button_Cradle", 97.0, 116.0, 0),          # 20.7x28 -> X[97,117.7], Y[116,144]
        ("U07_RFID_Clamp_Bar", 130.0, 116.0, 0),        # 32x8.8 -> X[130,162], Y[116,124.8]
        ("U07_RFID_Clamp_Bar", 130.0, 136.0, 0),        # 32x8.8 -> X[130,162], Y[136,144.8]
        ("U09_LED_Retention_Cap", 176.0, 116.0, 0),     # 11x32 -> X[176,187], Y[116,148]
        ("U08B_Approach_IR_Clamp", 200.0, 116.0, 0),    # 7x32 -> X[200,207], Y[116,148]
        # Row 4 (Y=166..210):
        ("U04_OLED_Back_Clip", 16.0, 166.0, 0),         # 10.3x28 -> X[16,26.3], Y[166,194]
        ("U12_Ultrasonic_Clamp", 40.0, 166.0, 0),       # 22x7.2 -> X[40,62], Y[166,173.2]
        ("U12_Ultrasonic_Clamp", 40.0, 184.0, 0),       # 22x7.2 -> X[40,62], Y[184,191.2]
        ("U20_Adjust_Shim_1mm", 80.0, 168.0, 0),        # 6.8x6.8
        ("U20_Adjust_Shim_1mm", 98.0, 168.0, 0),
        ("U20_Adjust_Shim_1mm", 116.0, 168.0, 0),
        ("U20_Adjust_Shim_1mm", 134.0, 168.0, 0),
    ],
}

PLATE_NAMES = {
    1: "01_上平台与桶壁一体主体_C1_100_P2S_R3D_PETG_树形支撑",
    2: "02_前操作台与超声横梁_C1_100_P2S_R3D_PETG_树形支撑",
    3: "03_模块夹具与传感器座_C1_100_P2S_R3D_PETG_树形支撑",
}

PLATE_PROFILES = {
    # Plate 1: 0.20 mm structural R3D PETG, 3 walls (Arachne), 15% Gyroid, PETG easy-remove tree support
    1: {
        "layer_height": "0.20",
        "initial_layer_print_height": "0.20",
        "wall_loops": "3",
        "top_shell_layers": "5",
        "bottom_shell_layers": "5",
        "sparse_infill_density": "15%",
        "brim_width": "6",
        "support_top_z_distance": "0.34",
        "support_bottom_z_distance": "0.34",
        "support_interface_spacing": "1.0",
        "support_object_xy_distance": "0.50",
        "outer_wall_speed": 65,
        "inner_wall_speed": 120,
        "top_surface_speed": 55,
    },
    # Plate 2: 0.16 mm precision R3D PETG, 4 walls, 20% Gyroid, PETG easy-remove tree support
    2: {
        "layer_height": "0.16",
        "initial_layer_print_height": "0.20",
        "wall_loops": "4",
        "top_shell_layers": "6",
        "bottom_shell_layers": "6",
        "sparse_infill_density": "20%",
        "brim_width": "4",
        "support_top_z_distance": "0.28",
        "support_bottom_z_distance": "0.28",
        "support_interface_spacing": "1.0",
        "support_object_xy_distance": "0.50",
        "outer_wall_speed": 55,
        "inner_wall_speed": 100,
        "top_surface_speed": 45,
    },
    # Plate 3: 0.12 mm high-precision R3D PETG for small mounts/clamps, 4 walls, 30% Gyroid
    3: {
        "layer_height": "0.12",
        "initial_layer_print_height": "0.20",
        "wall_loops": "4",
        "top_shell_layers": "8",
        "bottom_shell_layers": "8",
        "sparse_infill_density": "30%",
        "brim_width": "3",
        "support_top_z_distance": "0.24",
        "support_bottom_z_distance": "0.24",
        "support_interface_spacing": "0.9",
        "support_object_xy_distance": "0.45",
        "outer_wall_speed": 45,
        "inner_wall_speed": 85,
        "top_surface_speed": 35,
    },
}


def configure_petg_tree(prefs: dict, plate: int) -> None:
    p = PLATE_PROFILES[plate]
    prefs.update({
        "print_settings_id": f"SmartBin C1 Upper {p['layer_height']}mm R3D PETG TreeSupport P2S Plate {plate}",
        "layer_height": p["layer_height"],
        "initial_layer_print_height": p["initial_layer_print_height"],
        "wall_generator": "arachne",
        "wall_loops": p["wall_loops"],
        "top_shell_layers": p["top_shell_layers"],
        "bottom_shell_layers": p["bottom_shell_layers"],
        "sparse_infill_density": p["sparse_infill_density"],
        "sparse_infill_pattern": "gyroid",
        "brim_type": "outer_only",
        "brim_width": p["brim_width"],
        "brim_object_gap": "0.10",
        # R3D PETG + easy-remove slim tree support (slightly larger Z/XY clearance for PETG self-adhesion)
        "enable_support": "1",
        "support_type": "tree(auto)",
        "support_style": "tree_slim",
        "support_on_build_plate_only": "0",
        "support_threshold_angle": "35",
        "support_top_z_distance": p["support_top_z_distance"],
        "support_bottom_z_distance": p["support_bottom_z_distance"],
        "support_interface_top_layers": "1",
        "support_interface_bottom_layers": "1",
        "support_interface_spacing": p["support_interface_spacing"],
        "support_object_xy_distance": p["support_object_xy_distance"],
        "print_sequence": "by layer",
    })
    speeds = {
        "initial_layer_speed": 25,
        "initial_layer_infill_speed": 35,
        "outer_wall_speed": p["outer_wall_speed"],
        "inner_wall_speed": p["inner_wall_speed"],
        "top_surface_speed": p["top_surface_speed"],
        "gap_infill_speed": 65,
        "sparse_infill_speed": 120,
        "internal_solid_infill_speed": 100,
        "bridge_speed": 30,
        "support_speed": 85,
        "support_interface_speed": 45,
        "outer_wall_acceleration": 1200 if plate == 1 else 1000,
        "top_surface_acceleration": 1000,
    }
    for key, val in speeds.items():
        if key in prefs:
            prefs[key] = [str(val)] * len(prefs[key]) if isinstance(prefs[key], list) else str(val)


def load_oriented_mesh(name: str, rot_z: int) -> trimesh.Trimesh:
    m = trimesh.load_mesh(STL_DIR / f"{name}.stl", process=True)
    if rot_z:
        m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot_z), [0, 0, 1]))
    m.apply_translation(-m.bounds[0])
    return m


def validate_layout(plate: int) -> None:
    expected = {k: v["数量"] for k, v in BOM.items() if v["盘"] == plate}
    layout = LAYOUTS_ROT[plate]
    counts = {k: sum(n == k for n, _, _, _ in layout) for k in set(p[0] for p in layout)}
    assert expected == counts, f"Plate {plate} BOM mismatch: expected={expected}, got={counts}"
    boxes = []
    min_gap = 7.0 if plate == 2 else 9.0
    for name, x, y, rot_z in layout:
        m = load_oriented_mesh(name, rot_z)
        w, d, h = m.extents
        margin = 5.0 if plate == 2 else 6.0
        assert x >= margin and y >= margin and x + w <= 256.0 - margin and y + d <= 256.0 - margin and h <= 250.0, (
            f"Plate {plate} {name} out of margin: x={x}, y={y}, ext={[w, d, h]}"
        )
        for other, x0, y0, w0, d0 in boxes:
            sep = (x >= x0 + w0 + min_gap) or (x + w + min_gap <= x0) or (y >= y0 + d0 + min_gap) or (y + d + min_gap <= y0)
            assert sep, f"Plate {plate} gap violation: {name} vs {other}"
        boxes.append((name, x, y, w, d))


def make_seed(plate: int, work: Path) -> Path:
    seed = work / f"C1_Upper_P{plate}.3mf"
    with ZipFile(TEMPLATE) as old, ZipFile(seed, "w", ZIP_DEFLATED) as new:
        new.writestr("[Content_Types].xml", old.read("[Content_Types].xml"))
        rootrels = ET.fromstring(old.read("_rels/.rels"))
        for n in list(rootrels):
            if not n.get("Target", "").endswith("3dmodel.model"):
                rootrels.remove(n)
        new.writestr("_rels/.rels", to_xml(rootrels).replace(b"ns0:", b"").replace(b":ns0=", b"="))

        model = ET.fromstring(old.read("3D/3dmodel.model"))
        model.set("xmlns:BambuStudio", "http://schemas.bambulab.com/package/2021")
        for nm in ("Title", "ProfileTitle"):
            el = model.find(f"{q('metadata')}[@name='{nm}']")
            if el is not None:
                el.text = f"SmartBin C1 100mm Upper R3D PETG Plate {plate}"
        resources = model.find(q("resources"))
        resources.clear()
        build = model.find(q("build"))
        build.clear()
        build.set(pp("UUID"), id_for(f"plate{plate}"))
        rels = ET.Element(rn("Relationships"))

        settings = ET.fromstring(old.read("Metadata/model_settings.config"))
        proto = deepcopy(settings.find("object"))
        for obj_el in list(settings.findall("object")):
            settings.remove(obj_el)
        plate_node = settings.find("plate")
        plate_node.find("metadata[@key='plater_name']").set("value", f"C1_Upper_PETG_Plate_{plate}")
        for n in list(plate_node.findall("model_instance")):
            plate_node.remove(n)

        prefs = json.loads(old.read("Metadata/project_settings.config"))
        configure_petg_tree(prefs, plate)
        new.writestr("Metadata/project_settings.config", json.dumps(prefs, ensure_ascii=False))

        for i, (name, x, y, rot_z) in enumerate(LAYOUTS_ROT[plate], 1):
            oid, cid = 2 * i, 2 * i - 1
            path = f"3D/Objects/object_{i}.model"
            m = load_oriented_mesh(name, rot_z)
            ctr = m.extents / 2.0
            pts = m.vertices - ctr
            obj = ET.SubElement(
                resources,
                q("object"),
                {"id": str(oid), pp("UUID"): id_for(f"{plate}/{i}/object"), "type": "model", "name": name},
            )
            comps = ET.SubElement(obj, q("components"))
            ET.SubElement(
                comps,
                q("component"),
                {pp("path"): "/" + path, "objectid": str(cid), pp("UUID"): id_for(f"{plate}/{i}/component"), "transform": trans(0, 0, 0)},
            )
            ET.SubElement(
                build,
                q("item"),
                {"objectid": str(oid), pp("UUID"): id_for(f"{plate}/{i}/item"), "transform": trans(x + ctr[0], y + ctr[1], ctr[2]), "printable": "1"},
            )
            ET.SubElement(
                rels,
                rn("Relationship"),
                {"Target": "/" + path, "Id": f"rel-{i}", "Type": "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"},
            )
            namexml = name.replace("&", "&amp;")
            out = [
                f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{CORE}" xmlns:p="{PROD}">'
                f'<resources><object id="{cid}" name="{namexml}" type="model"><mesh><vertices>'
            ]
            out.extend(f'<vertex x="{v[0]:.6f}" y="{v[1]:.6f}" z="{v[2]:.6f}"/>' for v in pts)
            out.append("</vertices><triangles>")
            out.extend(f'<triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}"/>' for f in m.faces)
            out.append("</triangles></mesh></object></resources><build/></model>")
            new.writestr(path, "".join(out))

            opt = deepcopy(proto)
            opt.set("id", str(oid))
            pt = opt.find("part")
            pt.set("id", str(cid))
            pt.set("uuid", id_for(f"{plate}/{i}/part"))
            for node in (opt, pt):
                node.find("metadata[@key='name']").set("value", name)
            for key, val in {
                "source_file": f"{name}.stl",
                "source_offset_x": str(ctr[0]),
                "source_offset_y": str(ctr[1]),
                "source_offset_z": str(ctr[2]),
            }.items():
                el = pt.find(f"metadata[@key='{key}']")
                if el is not None:
                    el.set("value", val)
            fc = opt.find("metadata[@face_count]")
            if fc is not None:
                fc.set("face_count", str(len(m.faces)))
            ms = pt.find("mesh_stat")
            if ms is not None:
                ms.set("face_count", str(len(m.faces)))
            settings.insert(i - 1, opt)

            inst = ET.SubElement(plate_node, "model_instance")
            for key, val in [("object_id", oid), ("instance_id", 0), ("identify_id", oid)]:
                ET.SubElement(inst, "metadata", {"key": key, "value": str(val)})

        new.writestr("3D/3dmodel.model", to_xml(model))
        new.writestr("3D/_rels/3dmodel.model.rels", to_xml(rels).replace(b"ns0:", b"").replace(b":ns0=", b"="))
        new.writestr("Metadata/model_settings.config", to_xml(settings))
    return seed


def analyze_gcode(gcode_text: str) -> dict:
    """Verify every extrusion move (G1/G2/G3) stays inside 256 x 256 x 256 mm P2S bed!"""
    cur_x = cur_y = cur_z = 0.0
    min_x = min_y = min_z = 1e9
    max_x = max_y = max_z = -1e9
    layers = 0
    extrusion_moves = 0
    support_moves = 0
    cur_type = ""
    pat = re.compile(r"([XYZEIJ])(-?(?:\d+\.?\d*|\.\d+))")
    for line in gcode_text.splitlines():
        if line.startswith("; CHANGE_LAYER") or line.startswith(";LAYER_CHANGE"):
            layers += 1
            continue
        if line.startswith("; Z_HEIGHT:"):
            cur_z = float(line.split(":", 1)[1].strip())
            continue
        if line.startswith("; FEATURE:"):
            cur_type = line[10:].strip()
            continue
        if line.startswith(";TYPE:"):
            cur_type = line[6:].strip()
            continue
        if not (line.startswith("G0 ") or line.startswith("G1 ") or line.startswith("G2 ") or line.startswith("G3 ")):
            continue
        vals = {k: float(v) for k, v in pat.findall(line)}
        nx = vals.get("X", cur_x)
        ny = vals.get("Y", cur_y)
        nz = vals.get("Z", cur_z)
        if "E" in vals and vals["E"] > 0 and ("X" in vals or "Y" in vals):
            if cur_type not in ("Custom", ""):
                extrusion_moves += 1
                if "Support" in cur_type:
                    support_moves += 1
                min_x, max_x = min(min_x, nx, cur_x), max(max_x, nx, cur_x)
                min_y, max_y = min(min_y, ny, cur_y), max(max_y, ny, cur_y)
                min_z, max_z = min(min_z, nz), max(max_z, nz)
        cur_x, cur_y, cur_z = nx, ny, nz
    assert extrusion_moves > 100, "No extrusion moves parsed!"
    assert 0.0 <= min_x and max_x <= 256.0, f"G-code X out of 256 mm bed: [{min_x}, {max_x}]"
    assert 0.0 <= min_y and max_y <= 256.0, f"G-code Y out of 256 mm bed: [{min_y}, {max_y}]"
    assert 0.0 <= min_z and max_z <= 256.0, f"G-code Z out of 256 mm bed: [{min_z}, {max_z}]"
    return {
        "层数": layers,
        "模型与支撑挤出段数": extrusion_moves,
        "支撑挤出段数": support_moves,
        "支撑段占比_pct": round(100.0 * support_moves / max(1, extrusion_moves), 2),
        "刀路极值_mm": {
            "X": [round(min_x, 3), round(max_x, 3)],
            "Y": [round(min_y, 3), round(max_y, 3)],
            "Z": [round(min_z, 3), round(max_z, 3)],
        },
        "在256x256x256床面内": True,
    }


def slice_plate(plate: int) -> dict:
    validate_layout(plate)
    work = Path(tempfile.mkdtemp(prefix=f"smartbin-c1-upper-p{plate}-"))
    seed = make_seed(plate, work)
    args = [
        CLI,
        "--datadir", str(work / "data"),
        "--arrange", "0",
        "--orient", "0",
        "--slice", "0",
        "--export-3mf", "sliced.3mf",
        "--outputdir", str(work),
        "--debug", "2",
        str(seed),
    ]
    with (work / "slice.log").open("w") as f:
        r = subprocess.run(args, cwd=work, stdout=f, stderr=subprocess.STDOUT)
    report = json.loads((work / "result.json").read_text()) if (work / "result.json").exists() else {}
    if r.returncode or not report.get("sliced_plates"):
        tail = (work / "slice.log").read_text()[-4000:] if (work / "slice.log").exists() else ""
        raise RuntimeError(f"Plate {plate} slice failed rc={r.returncode} report={report}\n{tail}")

    facts = report["sliced_plates"][0]
    assert len(facts["objects"]) == len(LAYOUTS_ROT[plate]), (plate, len(facts["objects"]), len(LAYOUTS_ROT[plate]))

    sliced_3mf = work / "sliced.3mf"
    with ZipFile(sliced_3mf) as z:
        assert z.testzip() is None
        gcode_bytes = z.read("Metadata/plate_1.gcode")
        assert len(gcode_bytes) > 1000
        pref = json.loads(z.read("Metadata/project_settings.config"))
        assert pref["printer_model"] == "Bambu Lab P2S"
        assert pref["nozzle_diameter"] == ["0.4"]
        assert pref["filament_type"] == ["PETG"]
        assert pref["filament_settings_id"] == ["R3D PETG @BBL P2S 0.4 nozzle"]
        assert pref["enable_support"] == "1"
        assert pref["support_type"] == "tree(auto)"
        assert float(pref["layer_height"]) == float(PLATE_PROFILES[plate]["layer_height"])
        gcode_stats = analyze_gcode(gcode_bytes.decode("utf-8", errors="ignore"))

    OUT_3MF.mkdir(parents=True, exist_ok=True)
    dest = OUT_3MF / f"{PLATE_NAMES[plate]}.3mf"
    shutil.copy2(sliced_3mf, dest)

    pred_s = float(facts.get("total_predication") or facts.get("prediction") or 0.0)
    used_g = sum(float(fl.get("total_used_g", 0.0)) for fl in facts.get("filaments", []))
    ft = facts.get("feature_type_times", {})
    sup_s = float(ft.get("Support", 0.0)) + float(ft.get("Support interface", 0.0)) + float(ft.get("Support transition", 0.0))
    summary = {
        "文件": dest.name,
        "打印机": "Bambu Lab P2S (0.4 mm 喷嘴 / 纹理 PEI)",
        "耗材": pref["filament_settings_id"][0],
        "层高_mm": float(pref["layer_height"]),
        "支撑类型": f"{pref['support_type']} / {pref['support_style']}",
        "对象数": len(facts["objects"]),
        "切片估算时间_s": round(pred_s, 1),
        "切片估算时间": f"{int(pred_s//3600)}小时{int((pred_s%3600)//60)}分",
        "支撑耗时_min": round(sup_s / 60.0, 1),
        "总耗材_g": round(used_g, 2),
        "警告": facts.get("warning_message", ""),
        "刀路检查": gcode_stats,
        "切片详情": facts,
        "已实打": False,
    }
    (CHECK_DIR / f"切片_{plate}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(
        f"  [SLICED] Plate {plate}: {summary['切片估算时间']} | {summary['总耗材_g']} g PETG | "
        f"layers={gcode_stats['层数']} | support={gcode_stats['支撑段占比_pct']}% | "
        f"bounds={gcode_stats['刀路极值_mm']} | warn={summary['警告']!r}",
        flush=True,
    )
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plates", nargs="*", type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    targets = args.plates or [1, 2, 3]
    print(f"Slicing plates {targets} on Bambu Studio CLI (P2S / R3D PETG / Tree Support)...", flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(slice_plate, targets))
    total_s = sum(r["切片估算时间_s"] for r in results)
    total_g = sum(r["总耗材_g"] for r in results)
    overall = {
        "耗材": "R3D PETG @BBL P2S 0.4 nozzle (喷嘴250℃ / 纹理PEI床60℃ / 流量0.95 / 上限12mm³/s)",
        "各盘汇总": [
            {
                "盘号": i,
                "文件": r["文件"],
                "对象数": r["对象数"],
                "层高_mm": r["层高_mm"],
                "估算时间": r["切片估算时间"],
                "总耗材_g": r["总耗材_g"],
                "支撑段占比_pct": r["刀路检查"]["支撑段占比_pct"],
                "刀路极值_mm": r["刀路检查"]["刀路极值_mm"],
            }
            for i, r in zip(targets, results)
        ],
        "三盘合计时间": f"{int(total_s//3600)}小时{int((total_s%3600)//60)}分",
        "三盘合计耗材_g": round(total_g, 2),
        "实物已打印": False,
    }
    (CHECK_DIR / "逐盘刀路校验.json").write_text(json.dumps(overall, ensure_ascii=False, indent=2) + "\n")
    print("\nTOTAL:", json.dumps(overall["三盘合计时间"], ensure_ascii=False), f"{overall['三盘合计耗材_g']} g PETG", flush=True)


if __name__ == "__main__":
    main()
