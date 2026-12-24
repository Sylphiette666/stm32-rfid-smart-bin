"""Package SmartBin C1 100 mm Monolithic Upper Body + Cover & Clamps into BOTH PLA & R3D PETG P2S 3MF sets.

Printer: Bambu Lab P2S, 0.4 mm nozzle, Textured PEI plate (256 x 256 x 256 mm)
Outputs:
  P2S打印工程/PLA版/   (2 plates, Generic PLA @BBL P2S, 220 C / 55 C, easy-remove slim tree support)
  P2S打印工程/PETG版/  (2 plates, R3D PETG @BBL P2S 0.4 nozzle, 250 C / 60 C, PETG-tuned slim tree support)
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

import trimesh

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[2]
STL_DIR = ROOT / "源设计/零件STL"
CHECK_DIR = ROOT / "装配与核验"
OUT_3MF = ROOT / "P2S打印工程"
BOM = json.loads((CHECK_DIR / "零件与打印方向.json").read_text(encoding="utf-8"))

TEMPLATES_DIR = REPO_ROOT / "hardware/mechanical/print-backup/easy-support-20261104/projects"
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


def id_for(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "local.smartbin/c1-upper-mono/" + key))


def trans(x: float, y: float, z: float) -> str:
    return f"1 0 0 0 1 0 0 0 1 {x:.7f} {y:.7f} {z:.7f}"


# 2-plate layouts on 256 x 256 mm P2S bed: (part_name, lower_left_x, lower_left_y, rot_z_deg)
LAYOUTS_ROT: dict[int, list[tuple[str, float, float, int]]] = {
    # Plate 1: Monolithic U01 (253.5 x 197.0 x 193.5 mm)
    # Bed Z=0 footprint is STL X=[9.0, 249.0] -> at x=1.5, bed Z=0 is X_bed=[10.5, 250.5],
    # leaving 10.5 mm on -X for SG90 tree support trunks & 5.5 mm on +X for 3 mm brim!
    1: [
        ("U01_Upper_Monolithic_Body", 1.5, 29.0, 0),
    ],
    # Plate 2: U02 Front Control Cover + ALL 13 removable clamps/caps/inserts (14 unique / 21 pieces, >= 10 mm gap!)
    2: [
        # U02 Cover rotated 90 deg -> 146.0 x 112.5 mm -> X[10, 156], Y[12, 124.5]
        ("U02_Front_Control_Cover", 10.0, 12.0, 90),
        # Right column beside U02 (X=170..246, Y=12..124)
        ("U09_Lid_Switch_Bracket", 170.0, 12.0, 0),      # 26 x 36 -> X[170, 196], Y[12, 48]
        ("U12_DHT11_Vent_Cover", 208.0, 12.0, 0),        # 36 x 24 -> X[208, 244], Y[12, 36]
        ("U04_Encoder_Pin_Shroud", 208.0, 48.0, 0),      # 36 x 13 -> X[208, 244], Y[48, 61]
        ("U14_KCD1_Insert_Plate", 208.0, 72.0, 0),       # 36.4 x 14.4 -> X[208, 244.4], Y[72, 86.4]
        ("U08_LED_Retention_Cap", 170.0, 60.0, 0),       # 11 x 32 -> X[170, 181], Y[60, 92]
        ("U07_Approach_IR_Clamp", 170.0, 102.0, 90),     # 34 x 7 -> X[170, 204], Y[102, 109]
        ("U11_F3_Back_Cap", 214.0, 102.0, 0),            # 33 x 10 -> X[214, 247], Y[102, 112]
        # Upper Row A above U02 (Y=140..170)
        ("U13_Light_Sensor_Frame", 12.0, 140.0, 0),      # 46 x 27 -> X[12, 58], Y[140, 167]
        ("U05_Button_Cradle", 70.0, 140.0, 0),           # 20.7 x 28 -> X[70, 90.7], Y[140, 168]
        ("U05_Button_Cradle", 103.0, 140.0, 0),          # 20.7 x 28 -> X[103, 123.7], Y[140, 168]
        ("U06_RFID_Clamp_Bar", 136.0, 140.0, 0),         # 32 x 8.8 -> X[136, 168], Y[140, 148.8]
        ("U06_RFID_Clamp_Bar", 136.0, 160.0, 0),         # 32 x 8.8 -> X[136, 168], Y[160, 168.8]
        ("U11_F3_Back_Cap", 180.0, 140.0, 0),            # 33 x 10 -> X[180, 213], Y[140, 150]
        ("U10_Ultrasonic_Clamp", 180.0, 162.0, 0),       # 22 x 7.2 -> X[180, 202], Y[162, 169.2]
        ("U10_Ultrasonic_Clamp", 214.0, 162.0, 0),       # 22 x 7.2 -> X[214, 236], Y[162, 169.2]
        # Upper Row B (Y=186..218): 4x 1mm M2.5 adjustment shims + U03 OLED back clip
        ("U15_Adjust_Shim_1mm", 20.0, 186.0, 0),
        ("U15_Adjust_Shim_1mm", 40.0, 186.0, 0),
        ("U15_Adjust_Shim_1mm", 60.0, 186.0, 0),
        ("U15_Adjust_Shim_1mm", 80.0, 186.0, 0),
        ("U03_OLED_Back_Clip", 104.0, 186.0, 0),         # 10.3 x 28 -> X[104, 114.3], Y[186, 214]
    ],
}

MATERIALS = {
    "PLA": {
        "subdir": "PLA版",
        "template": TEMPLATES_DIR / "P2S_UPPER_INTEGRATED_PLA_EASYSUPPORT_0.28.3mf",
        "filament_type": "PLA",
        "filament_id": "Generic PLA @BBL P2S",
        "desc": "Generic PLA @BBL P2S (喷嘴220℃ / 纹理PEI床55℃ / 易拆细树支撑)",
        "file_tag": "PLA",
        "plates": {
            1: {
                "name": "01_全一体上平台桶壁主壳体_C1_100_P2S_PLA_树形支撑",
                "layer_height": "0.20",
                "initial_layer_print_height": "0.20",
                "wall_loops": "3",
                "top_shell_layers": "5",
                "bottom_shell_layers": "5",
                "sparse_infill_density": "15%",
                "brim_width": "3",
                "support_top_z_distance": "0.24",
                "support_bottom_z_distance": "0.24",
                "support_interface_spacing": "0.8",
                "support_object_xy_distance": "0.40",
                "outer_wall_speed": 90,
                "inner_wall_speed": 160,
                "top_surface_speed": 80,
                "sparse_infill_speed": 160,
                "internal_solid_infill_speed": 140,
                "bridge_speed": 35,
                "support_speed": 110,
                "support_interface_speed": 60,
                "outer_wall_acceleration": 1800,
                "top_surface_acceleration": 1400,
            },
            2: {
                "name": "02_操作台前盖与模块夹具_C1_100_P2S_PLA_树形支撑",
                "layer_height": "0.16",
                "initial_layer_print_height": "0.20",
                "wall_loops": "4",
                "top_shell_layers": "6",
                "bottom_shell_layers": "6",
                "sparse_infill_density": "25%",
                "brim_width": "3",
                "support_top_z_distance": "0.20",
                "support_bottom_z_distance": "0.20",
                "support_interface_spacing": "0.8",
                "support_object_xy_distance": "0.40",
                "outer_wall_speed": 75,
                "inner_wall_speed": 130,
                "top_surface_speed": 65,
                "sparse_infill_speed": 140,
                "internal_solid_infill_speed": 120,
                "bridge_speed": 35,
                "support_speed": 95,
                "support_interface_speed": 50,
                "outer_wall_acceleration": 1400,
                "top_surface_acceleration": 1200,
            },
        },
    },
    "PETG": {
        "subdir": "PETG版",
        "template": TEMPLATES_DIR / "P2S_UPPER_INTEGRATED_R3D_PETG_EASYSUPPORT_0.28.3mf",
        "filament_type": "PETG",
        "filament_id": "R3D PETG @BBL P2S 0.4 nozzle",
        "desc": "R3D PETG @BBL P2S 0.4 nozzle (喷嘴250℃ / 纹理PEI床60℃ / 流量0.95 / 易拆细树支撑)",
        "file_tag": "R3D_PETG",
        "plates": {
            1: {
                "name": "01_全一体上平台桶壁主壳体_C1_100_P2S_R3D_PETG_树形支撑",
                "layer_height": "0.20",
                "initial_layer_print_height": "0.20",
                "wall_loops": "3",
                "top_shell_layers": "5",
                "bottom_shell_layers": "5",
                "sparse_infill_density": "15%",
                "brim_width": "3",
                "support_top_z_distance": "0.34",
                "support_bottom_z_distance": "0.34",
                "support_interface_spacing": "1.0",
                "support_object_xy_distance": "0.50",
                "outer_wall_speed": 65,
                "inner_wall_speed": 120,
                "top_surface_speed": 55,
                "sparse_infill_speed": 120,
                "internal_solid_infill_speed": 100,
                "bridge_speed": 30,
                "support_speed": 85,
                "support_interface_speed": 45,
                "outer_wall_acceleration": 1200,
                "top_surface_acceleration": 1000,
            },
            2: {
                "name": "02_操作台前盖与模块夹具_C1_100_P2S_R3D_PETG_树形支撑",
                "layer_height": "0.16",
                "initial_layer_print_height": "0.20",
                "wall_loops": "4",
                "top_shell_layers": "6",
                "bottom_shell_layers": "6",
                "sparse_infill_density": "25%",
                "brim_width": "3",
                "support_top_z_distance": "0.28",
                "support_bottom_z_distance": "0.28",
                "support_interface_spacing": "1.0",
                "support_object_xy_distance": "0.50",
                "outer_wall_speed": 55,
                "inner_wall_speed": 100,
                "top_surface_speed": 45,
                "sparse_infill_speed": 110,
                "internal_solid_infill_speed": 95,
                "bridge_speed": 30,
                "support_speed": 80,
                "support_interface_speed": 45,
                "outer_wall_acceleration": 1000,
                "top_surface_acceleration": 1000,
            },
        },
    },
}


def configure_prefs(prefs: dict, mat: str, plate: int) -> None:
    p = MATERIALS[mat]["plates"][plate]
    prefs.update({
        "print_settings_id": f"SmartBin C1 Upper Mono {p['layer_height']}mm {mat} TreeSupport P2S Plate {plate}",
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
        "initial_layer_speed": 30 if mat == "PLA" else 25,
        "initial_layer_infill_speed": 45 if mat == "PLA" else 35,
        "outer_wall_speed": p["outer_wall_speed"],
        "inner_wall_speed": p["inner_wall_speed"],
        "top_surface_speed": p["top_surface_speed"],
        "gap_infill_speed": 80 if mat == "PLA" else 65,
        "sparse_infill_speed": p["sparse_infill_speed"],
        "internal_solid_infill_speed": p["internal_solid_infill_speed"],
        "bridge_speed": p["bridge_speed"],
        "support_speed": p["support_speed"],
        "support_interface_speed": p["support_interface_speed"],
        "outer_wall_acceleration": p["outer_wall_acceleration"],
        "top_surface_acceleration": p["top_surface_acceleration"],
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
    min_gap = 9.0
    for name, x, y, rot_z in layout:
        m = load_oriented_mesh(name, rot_z)
        w, d, h = m.extents
        mx = 0.8 if plate == 1 else 8.0
        my = 8.0
        assert x >= mx and y >= my and x + w <= 256.0 - mx and y + d <= 256.0 - my and h <= 250.0, (
            f"Plate {plate} {name} out of margin: x={x}, y={y}, ext={[w, d, h]}"
        )
        for other, x0, y0, w0, d0 in boxes:
            sep = (x >= x0 + w0 + min_gap) or (x + w + min_gap <= x0) or (y >= y0 + d0 + min_gap) or (y + d + min_gap <= y0)
            assert sep, f"Plate {plate} gap violation: {name} vs {other}"
        boxes.append((name, x, y, w, d))


def make_seed(mat: str, plate: int, work: Path) -> Path:
    cfg = MATERIALS[mat]
    seed = work / f"C1_Upper_{mat}_P{plate}.3mf"
    with ZipFile(cfg["template"]) as old, ZipFile(seed, "w", ZIP_DEFLATED) as new:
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
                el.text = f"SmartBin C1 100mm Upper Mono {mat} Plate {plate}"
        resources = model.find(q("resources"))
        resources.clear()
        build = model.find(q("build"))
        build.clear()
        build.set(pp("UUID"), id_for(f"{mat}/plate{plate}"))
        rels = ET.Element(rn("Relationships"))

        settings = ET.fromstring(old.read("Metadata/model_settings.config"))
        proto = deepcopy(settings.find("object"))
        for obj_el in list(settings.findall("object")):
            settings.remove(obj_el)
        plate_node = settings.find("plate")
        plate_node.find("metadata[@key='plater_name']").set("value", f"C1_Upper_{mat}_Plate_{plate}")
        for n in list(plate_node.findall("model_instance")):
            plate_node.remove(n)

        prefs = json.loads(old.read("Metadata/project_settings.config"))
        configure_prefs(prefs, mat, plate)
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
                {"id": str(oid), pp("UUID"): id_for(f"{mat}/{plate}/{i}/object"), "type": "model", "name": name},
            )
            comps = ET.SubElement(obj, q("components"))
            ET.SubElement(
                comps,
                q("component"),
                {pp("path"): "/" + path, "objectid": str(cid), pp("UUID"): id_for(f"{mat}/{plate}/{i}/component"), "transform": trans(0, 0, 0)},
            )
            ET.SubElement(
                build,
                q("item"),
                {"objectid": str(oid), pp("UUID"): id_for(f"{mat}/{plate}/{i}/item"), "transform": trans(x + ctr[0], y + ctr[1], ctr[2]), "printable": "1"},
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
            pt.set("uuid", id_for(f"{mat}/{plate}/{i}/part"))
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


def slice_one(job: tuple[str, int]) -> tuple[str, int, dict]:
    mat, plate = job
    cfg = MATERIALS[mat]
    pcfg = cfg["plates"][plate]
    validate_layout(plate)
    work = Path(tempfile.mkdtemp(prefix=f"smartbin-c1-mono-{mat.lower()}-p{plate}-"))
    seed = make_seed(mat, plate, work)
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
        raise RuntimeError(f"[{mat}] Plate {plate} slice failed rc={r.returncode} report={report}\n{tail}")

    facts = report["sliced_plates"][0]
    assert len(facts["objects"]) == len(LAYOUTS_ROT[plate]), (mat, plate, len(facts["objects"]), len(LAYOUTS_ROT[plate]))

    sliced_3mf = work / "sliced.3mf"
    with ZipFile(sliced_3mf) as z:
        assert z.testzip() is None
        gcode_bytes = z.read("Metadata/plate_1.gcode")
        assert len(gcode_bytes) > 1000
        pref = json.loads(z.read("Metadata/project_settings.config"))
        assert pref["printer_model"] == "Bambu Lab P2S"
        assert pref["nozzle_diameter"] == ["0.4"]
        assert pref["filament_type"] == [cfg["filament_type"]]
        assert pref["filament_settings_id"] == [cfg["filament_id"]]
        assert pref["enable_support"] == "1"
        assert pref["support_type"] == "tree(auto)"
        assert float(pref["layer_height"]) == float(pcfg["layer_height"])
        gcode_stats = analyze_gcode(gcode_bytes.decode("utf-8", errors="ignore"))

    dest_dir = OUT_3MF / cfg["subdir"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{pcfg['name']}.3mf"
    shutil.copy2(sliced_3mf, dest)

    pred_s = float(facts.get("total_predication") or facts.get("prediction") or 0.0)
    used_g = sum(float(fl.get("total_used_g", 0.0)) for fl in facts.get("filaments", []))
    ft = facts.get("feature_type_times", {})
    sup_s = float(ft.get("Support", 0.0)) + float(ft.get("Support interface", 0.0)) + float(ft.get("Support transition", 0.0))
    summary = {
        "材质": mat,
        "文件": f"{cfg['subdir']}/{dest.name}",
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
    (CHECK_DIR / f"切片_{mat}_{plate}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(
        f"  [SLICED] [{mat:4s}] Plate {plate}: {summary['切片估算时间']} | {summary['总耗材_g']} g | "
        f"layers={gcode_stats['层数']} | support={gcode_stats['支撑段占比_pct']}% | "
        f"bounds={gcode_stats['刀路极值_mm']} | warn={summary['警告']!r}",
        flush=True,
    )
    return mat, plate, summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--materials", nargs="*", choices=("PLA", "PETG"), default=["PLA", "PETG"])
    parser.add_argument("--plates", nargs="*", type=int, choices=(1, 2), default=[1, 2])
    args = parser.parse_args()

    # Clean stale legacy top-level 3mf & old single-material slice JSONs when running full build
    if set(args.materials) == {"PLA", "PETG"} and set(args.plates) == {1, 2}:
        for stale in OUT_3MF.glob("*.3mf"):
            stale.unlink()
        for stale in CHECK_DIR.glob("切片_[0-9].json"):
            stale.unlink()

    jobs = [(m, p) for m in args.materials for p in args.plates]
    print(f"Slicing {len(jobs)} plates on Bambu Studio CLI (P2S / PLA + R3D PETG / Tree Support)...", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(slice_one, jobs))

    overall: dict = {"打印机": "Bambu Lab P2S (0.4 mm 喷嘴 / 纹理 PEI 256×256×256 mm)", "版本汇总": {}, "实物已打印": False}
    for mat in args.materials:
        mat_res = sorted([(p, r) for m, p, r in results if m == mat], key=lambda x: x[0])
        total_s = sum(r["切片估算时间_s"] for _, r in mat_res)
        total_g = sum(r["总耗材_g"] for _, r in mat_res)
        overall["版本汇总"][mat] = {
            "耗材配置": MATERIALS[mat]["desc"],
            "两盘合计时间": f"{int(total_s//3600)}小时{int((total_s%3600)//60)}分",
            "两盘合计耗材_g": round(total_g, 2),
            "各盘汇总": [
                {
                    "盘号": p,
                    "文件": r["文件"],
                    "对象数": r["对象数"],
                    "层高_mm": r["层高_mm"],
                    "估算时间": r["切片估算时间"],
                    "总耗材_g": r["总耗材_g"],
                    "支撑段占比_pct": r["刀路检查"]["支撑段占比_pct"],
                    "刀路极值_mm": r["刀路检查"]["刀路极值_mm"],
                    "警告": r["警告"],
                }
                for p, r in mat_res
            ],
        }
        print(
            f"\n[{mat}] 2-PLATE TOTAL: {overall['版本汇总'][mat]['两盘合计时间']} | "
            f"{overall['版本汇总'][mat]['两盘合计耗材_g']} g",
            flush=True,
        )
    (CHECK_DIR / "逐盘刀路校验.json").write_text(json.dumps(overall, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
