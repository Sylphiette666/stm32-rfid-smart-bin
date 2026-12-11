"""Package SmartBin C1 100 mm Redesigned Lid & Connectors (D01-D07) into BOTH PLA & R3D PETG 1-plate P2S 3MFs.

Printer: Bambu Lab P2S, 0.4 mm nozzle, Textured PEI plate (256 x 256 x 256 mm)
Outputs:
  P2S打印工程/PLA版/01_一体桶盖与合页连杆全套_C1_100_P2S_PLA_树形支撑.3mf
  P2S打印工程/PETG版/01_一体桶盖与合页连杆全套_C1_100_P2S_R3D_PETG_树形支撑.3mf
"""
from __future__ import annotations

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
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "local.smartbin/c1-lid-linkage/" + key))


def trans(x: float, y: float, z: float) -> str:
    return f"1 0 0 0 1 0 0 0 1 {x:.7f} {y:.7f} {z:.7f}"


# All 7 unique parts / 10 printed pieces fit on ONE single 256 x 256 mm P2S plate (>= 12 mm gap everywhere!)
LAYOUT: list[tuple[str, float, float, int]] = [
    ("D01_Integrated_Smart_Lid", 12.0, 14.0, 0),      # 180.0 x 157.0 -> X[12, 192], Y[14, 171]
    ("D02_Wall_Hinge_Mount", 210.0, 16.0, 0),         # 19.9 x 23.0 -> X[210, 229.9], Y[16, 39]
    ("D02_Wall_Hinge_Mount", 210.0, 54.0, 0),         # 19.9 x 23.0 -> X[210, 229.9], Y[54, 77]
    ("D05_Switch_Striker", 210.0, 92.0, 0),           # 11.0 x 8.2 -> X[210, 221], Y[92, 100.2]
    ("D03_Hinge_Pin", 210.0, 114.0, 0),               # 5.7 x 25.15 -> X[210, 215.7], Y[114, 139.2]
    ("D03_Hinge_Pin", 228.0, 114.0, 0),               # 5.7 x 25.15 -> X[228, 233.7], Y[114, 139.2]
    ("D04_Pin_Retainer_Clip", 210.0, 154.0, 0),       # 6.0 x 6.4 -> X[210, 216], Y[154, 160.4]
    ("D04_Pin_Retainer_Clip", 228.0, 154.0, 0),       # 6.0 x 6.4 -> X[228, 234], Y[154, 160.4]
    ("D06_Link_Pushrod_41mm", 20.0, 190.0, 0),        # 47.4 x 6.4 -> X[20, 67.4], Y[190, 196.4]
    ("D07_SG90_Horn_Adapter", 94.0, 190.0, 0),        # 23.7 x 9.0 -> X[94, 117.7], Y[190, 199.0]
]

MATERIALS = {
    "PLA": {
        "subdir": "PLA版",
        "template": TEMPLATES_DIR / "P2S_UPPER_INTEGRATED_PLA_EASYSUPPORT_0.28.3mf",
        "filament_type": "PLA",
        "filament_id": "Generic PLA @BBL P2S",
        "desc": "Generic PLA @BBL P2S (喷嘴220℃ / 纹理PEI床55℃ / 0.12mm精打 / 细树支撑)",
        "name": "01_一体桶盖与合页连杆全套_C1_100_P2S_PLA_树形支撑",
        "support_top_z_distance": "0.18",
        "support_bottom_z_distance": "0.18",
        "support_interface_spacing": "0.8",
        "support_object_xy_distance": "0.40",
        "outer_wall_speed": 65,
        "inner_wall_speed": 110,
        "top_surface_speed": 55,
    },
    "PETG": {
        "subdir": "PETG版",
        "template": TEMPLATES_DIR / "P2S_UPPER_INTEGRATED_R3D_PETG_EASYSUPPORT_0.28.3mf",
        "filament_type": "PETG",
        "filament_id": "R3D PETG @BBL P2S 0.4 nozzle",
        "desc": "R3D PETG @BBL P2S 0.4 nozzle (喷嘴250℃ / 纹理PEI床60℃ / 0.12mm精打 / 细树支撑)",
        "name": "01_一体桶盖与合页连杆全套_C1_100_P2S_R3D_PETG_树形支撑",
        "support_top_z_distance": "0.24",
        "support_bottom_z_distance": "0.24",
        "support_interface_spacing": "0.9",
        "support_object_xy_distance": "0.45",
        "outer_wall_speed": 48,
        "inner_wall_speed": 90,
        "top_surface_speed": 40,
    },
}


def load_oriented_mesh(name: str, rot_z: int) -> trimesh.Trimesh:
    m = trimesh.load_mesh(STL_DIR / f"{name}.stl", process=True)
    if rot_z:
        m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot_z), [0, 0, 1]))
    m.apply_translation(-m.bounds[0])
    return m


def validate_layout() -> None:
    expected = {k: v["数量"] for k, v in BOM.items()}
    counts = {k: sum(n == k for n, _, _, _ in LAYOUT) for k in set(p[0] for p in LAYOUT)}
    assert expected == counts, f"BOM mismatch: expected={expected}, got={counts}"
    boxes = []
    for name, x, y, rot_z in LAYOUT:
        m = load_oriented_mesh(name, rot_z)
        w, d, h = m.extents
        assert x >= 10.0 and y >= 10.0 and x + w <= 246.0 and y + d <= 246.0 and h <= 200.0, (name, x, y, [w, d, h])
        for other, x0, y0, w0, d0 in boxes:
            sep = (x >= x0 + w0 + 10.0) or (x + w + 10.0 <= x0) or (y >= y0 + d0 + 10.0) or (y + d + 10.0 <= y0)
            assert sep, f"Gap violation: {name} vs {other}"
        boxes.append((name, x, y, w, d))


def configure_prefs(prefs: dict, mat: str) -> None:
    c = MATERIALS[mat]
    prefs.update({
        "print_settings_id": f"SmartBin C1 Lid&Linkage 0.12mm {mat} TreeSupport P2S",
        "layer_height": "0.12",
        "initial_layer_print_height": "0.20",
        "wall_generator": "arachne",
        "wall_loops": "3",
        "top_shell_layers": "6",
        "bottom_shell_layers": "6",
        "sparse_infill_density": "20%",
        "sparse_infill_pattern": "gyroid",
        "brim_type": "outer_only",
        "brim_width": "3",
        "brim_object_gap": "0.10",
        "enable_support": "1",
        "support_type": "tree(auto)",
        "support_style": "tree_slim",
        "support_on_build_plate_only": "1",
        "support_threshold_angle": "35",
        "support_top_z_distance": c["support_top_z_distance"],
        "support_bottom_z_distance": c["support_bottom_z_distance"],
        "support_interface_top_layers": "1",
        "support_interface_bottom_layers": "1",
        "support_interface_spacing": c["support_interface_spacing"],
        "support_object_xy_distance": c["support_object_xy_distance"],
        "print_sequence": "by layer",
    })
    speeds = {
        "initial_layer_speed": 28 if mat == "PLA" else 22,
        "initial_layer_infill_speed": 40 if mat == "PLA" else 32,
        "outer_wall_speed": c["outer_wall_speed"],
        "inner_wall_speed": c["inner_wall_speed"],
        "top_surface_speed": c["top_surface_speed"],
        "gap_infill_speed": 70 if mat == "PLA" else 55,
        "sparse_infill_speed": 120 if mat == "PLA" else 95,
        "internal_solid_infill_speed": 100 if mat == "PLA" else 85,
        "bridge_speed": 30,
        "support_speed": 85 if mat == "PLA" else 70,
        "support_interface_speed": 45,
        "outer_wall_acceleration": 1200 if mat == "PLA" else 900,
        "top_surface_acceleration": 1000 if mat == "PLA" else 800,
    }
    for key, val in speeds.items():
        if key in prefs:
            prefs[key] = [str(val)] * len(prefs[key]) if isinstance(prefs[key], list) else str(val)


def make_seed(mat: str, work: Path) -> Path:
    cfg = MATERIALS[mat]
    seed = work / f"C1_Lid_{mat}.3mf"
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
                el.text = f"SmartBin C1 100mm Lid & Connectors {mat}"
        resources = model.find(q("resources"))
        resources.clear()
        build = model.find(q("build"))
        build.clear()
        build.set(pp("UUID"), id_for(f"{mat}/plate1"))
        rels = ET.Element(rn("Relationships"))

        settings = ET.fromstring(old.read("Metadata/model_settings.config"))
        proto = deepcopy(settings.find("object"))
        for obj_el in list(settings.findall("object")):
            settings.remove(obj_el)
        plate_node = settings.find("plate")
        plate_node.find("metadata[@key='plater_name']").set("value", f"C1_Lid_Linkage_{mat}")
        for n in list(plate_node.findall("model_instance")):
            plate_node.remove(n)

        prefs = json.loads(old.read("Metadata/project_settings.config"))
        configure_prefs(prefs, mat)
        new.writestr("Metadata/project_settings.config", json.dumps(prefs, ensure_ascii=False))

        for i, (name, x, y, rot_z) in enumerate(LAYOUT, 1):
            oid, cid = 2 * i, 2 * i - 1
            path = f"3D/Objects/object_{i}.model"
            m = load_oriented_mesh(name, rot_z)
            ctr = m.extents / 2.0
            pts = m.vertices - ctr
            obj = ET.SubElement(
                resources,
                q("object"),
                {"id": str(oid), pp("UUID"): id_for(f"{mat}/{i}/object"), "type": "model", "name": name},
            )
            comps = ET.SubElement(obj, q("components"))
            ET.SubElement(
                comps,
                q("component"),
                {pp("path"): "/" + path, "objectid": str(cid), pp("UUID"): id_for(f"{mat}/{i}/component"), "transform": trans(0, 0, 0)},
            )
            ET.SubElement(
                build,
                q("item"),
                {"objectid": str(oid), pp("UUID"): id_for(f"{mat}/{i}/item"), "transform": trans(x + ctr[0], y + ctr[1], ctr[2]), "printable": "1"},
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
            pt.set("uuid", id_for(f"{mat}/{i}/part"))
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
    layers = extrusion_moves = support_moves = 0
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
    assert extrusion_moves > 100
    assert 0.0 <= min_x and max_x <= 256.0
    assert 0.0 <= min_y and max_y <= 256.0
    assert 0.0 <= min_z and max_z <= 256.0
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


def slice_mat(mat: str) -> tuple[str, dict]:
    cfg = MATERIALS[mat]
    validate_layout()
    work = Path(tempfile.mkdtemp(prefix=f"smartbin-c1-lid-{mat.lower()}-"))
    seed = make_seed(mat, work)
    args = [
        CLI, "--datadir", str(work / "data"),
        "--arrange", "0", "--orient", "0", "--slice", "0",
        "--export-3mf", "sliced.3mf", "--outputdir", str(work), "--debug", "2", str(seed),
    ]
    with (work / "slice.log").open("w") as f:
        r = subprocess.run(args, cwd=work, stdout=f, stderr=subprocess.STDOUT)
    report = json.loads((work / "result.json").read_text()) if (work / "result.json").exists() else {}
    if r.returncode or not report.get("sliced_plates"):
        tail = (work / "slice.log").read_text()[-3000:] if (work / "slice.log").exists() else ""
        raise RuntimeError(f"[{mat}] Lid slice failed rc={r.returncode} report={report}\n{tail}")
    facts = report["sliced_plates"][0]
    assert len(facts["objects"]) == len(LAYOUT)

    sliced_3mf = work / "sliced.3mf"
    with ZipFile(sliced_3mf) as z:
        assert z.testzip() is None
        gcode_bytes = z.read("Metadata/plate_1.gcode")
        pref = json.loads(z.read("Metadata/project_settings.config"))
        assert pref["printer_model"] == "Bambu Lab P2S"
        assert pref["filament_type"] == [cfg["filament_type"]]
        assert pref["filament_settings_id"] == [cfg["filament_id"]]
        assert pref["enable_support"] == "1" and pref["support_type"] == "tree(auto)"
        gcode_stats = analyze_gcode(gcode_bytes.decode("utf-8", errors="ignore"))

    dest_dir = OUT_3MF / cfg["subdir"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{cfg['name']}.3mf"
    shutil.copy2(sliced_3mf, dest)

    pred_s = float(facts.get("total_predication") or facts.get("prediction") or 0.0)
    used_g = sum(float(fl.get("total_used_g", 0.0)) for fl in facts.get("filaments", []))
    summary = {
        "材质": mat,
        "文件": f"{cfg['subdir']}/{dest.name}",
        "打印机": "Bambu Lab P2S (0.4 mm / 纹理 PEI)",
        "耗材": pref["filament_settings_id"][0],
        "层高_mm": float(pref["layer_height"]),
        "支撑类型": f"{pref['support_type']} / {pref['support_style']}",
        "对象数": len(facts["objects"]),
        "切片估算时间_s": round(pred_s, 1),
        "切片估算时间": f"{int(pred_s//3600)}小时{int((pred_s%3600)//60)}分",
        "总耗材_g": round(used_g, 2),
        "警告": facts.get("warning_message", ""),
        "刀路检查": gcode_stats,
        "已实打": False,
    }
    (CHECK_DIR / f"切片_{mat}_1.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(
        f"  [SLICED] [{mat:4s}] 1-Plate Lid&Linkage: {summary['切片估算时间']} | {summary['总耗材_g']} g | "
        f"layers={gcode_stats['层数']} | support={gcode_stats['支撑段占比_pct']}% | "
        f"bounds={gcode_stats['刀路极值_mm']} | warn={summary['警告']!r}",
        flush=True,
    )
    return mat, summary


def main():
    print("Slicing PLA & R3D PETG 1-plate Lid & Connectors on Bambu Studio CLI...", flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(slice_mat, ["PLA", "PETG"]))
    (CHECK_DIR / "逐盘刀路校验.json").write_text(
        json.dumps(
            {
                "打印机": "Bambu Lab P2S (0.4 mm / 纹理 PEI 256×256×256 mm)",
                "说明": "全套 7 种 10 件（D01一体桶盖 + D02~D07合页/销轴/卡簧/触片/连杆/舵盘夹）单盘一打全出",
                "版本汇总": results,
                "实物已打印": False,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
