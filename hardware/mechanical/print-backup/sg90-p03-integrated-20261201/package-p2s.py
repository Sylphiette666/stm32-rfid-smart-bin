"""Rebuild a native P2S project using the delivered project's embedded preset."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PRODUCTION = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
ET.register_namespace("", CORE)
ET.register_namespace("p", PRODUCTION)
MODEL_PATH = "3D/3dmodel.model"
PREFS_PATH = "Metadata/project_settings.config"
PLATE_PATH = "Metadata/model_settings.config"
CLI = Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "P2S_P03_SG90_INTEGRATED_PLA_012.3mf"
PETG_PROJECT = ROOT / "P2S_P03_SG90_INTEGRATED_PETG_012.3mf"
PETG_PRESET = "Generic PETG @BBL P2S"


def core(tag):
    return f"{{{CORE}}}{tag}"


def xml(root):
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def read_mesh(stl):
    data = stl.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    if count == 0 or len(data) != 84 + count * 50:
        raise ValueError("Expected a nonempty binary STL")
    vertex_ids = {}
    faces = []
    for facet in struct.iter_unpack("<12fH", data[84:]):
        corners = tuple(tuple(facet[i:i+3]) for i in (3, 6, 9))
        ids = tuple(vertex_ids.setdefault(corner, len(vertex_ids)) for corner in corners)
        if len(set(ids)) != 3:
            raise ValueError("STL contains a degenerate triangle")
        faces.append(ids)
    points = list(vertex_ids)
    low = tuple(min(p[axis] for p in points) for axis in range(3))
    high = tuple(max(p[axis] for p in points) for axis in range(3))
    return points, faces, low, high


def transform(x, y, z):
    return f"1 0 0 0 1 0 0 0 1 {x:.7f} {y:.7f} {z:.7f}"


def xml_pref(element, key, value):
    element.find(f"metadata[@key='{key}']").set("value", value)


def make_seed(template, stl, points, faces, low, high, support, seed, material):
    """Replace the printing part while retaining the validated native preset."""
    with ZipFile(template) as source:
        prefs = json.loads(source.read(PREFS_PATH))
        prefs["enable_support"] = "1" if support else "0"
        if material == "PETG":
            prefs["print_settings_id"] = "SmartBin SG90 PETG quality 0.12"
        if support:
            prefs["support_on_build_plate_only"] = "1" if support == "tree-bed" else "0"
        model = ET.fromstring(source.read(MODEL_PATH))
        model.set("xmlns:BambuStudio", "http://schemas.bambulab.com/package/2021")
        resources = model.find(core("resources"))
        build = model.find(core("build"))
        for parent in (resources, build):
            for obj in list(parent)[1:]:
                parent.remove(obj)
        component = resources.find(f".//{core('component')}")
        component_path = component.get(f"{{{PRODUCTION}}}path").lstrip("/")
        component.set("transform", transform(0, 0, 0))
        center_x = (low[0] + high[0]) / 2
        center_y = (low[1] + high[1]) / 2
        build[0].set("transform", transform(128-center_x, 128-center_y, -low[2]))

        piece = ET.fromstring(source.read(component_path))
        piece.set("xmlns:BambuStudio", "http://schemas.bambulab.com/package/2021")
        mesh = piece.find(f".//{core('mesh')}")
        mesh.clear()
        vertices = ET.SubElement(mesh, core("vertices"))
        for point in points:
            ET.SubElement(vertices, core("vertex"), dict(zip("xyz", (str(v) for v in point))))
        triangles = ET.SubElement(mesh, core("triangles"))
        for face in faces:
            keys = ("v1", "v2", "v3")
            ET.SubElement(triangles, core("triangle"), dict(zip(keys, (str(i) for i in face))))

        plate_data = ET.fromstring(source.read(PLATE_PATH))
        obj = plate_data.find("object")
        plate = plate_data.find("plate")
        for other in plate_data.findall("object")[1:]:
            plate_data.remove(other)
        for other in plate.findall("model_instance")[1:]:
            plate.remove(other)
        for attr in obj.findall("metadata"):
            if "face_count" in attr.attrib:
                attr.set("face_count", str(len(faces)))
        part = obj.find("part")
        for node in (obj, part):
            xml_pref(node, "name", stl.name)
        xml_pref(part, "source_file", stl.name)
        xml_pref(part, "matrix", "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1")
        for axis in "xyz":
            xml_pref(part, f"source_offset_{axis}", "0")
        part.find("mesh_stat").set("face_count", str(len(faces)))

        replaced = {
            PREFS_PATH: json.dumps(prefs, ensure_ascii=False),
            PLATE_PATH: xml(plate_data),
            MODEL_PATH: xml(model),
            component_path: xml(piece),
        }
        with ZipFile(seed, "w", ZIP_DEFLATED) as archive:
            for name in source.namelist():
                archive.writestr(name, replaced[name] if name in replaced else source.read(name))


def load_filament_profile(directory, name):
    profile = json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
    parent = profile.pop("inherits", None)
    result = load_filament_profile(directory, parent) if parent else {}
    for included in profile.pop("include", []):
        result.update(load_filament_profile(directory, included))
    result.update(profile)
    return result


def run(cli, work, model, output, slice_model=False, filament=None):
    args = [str(cli), "--datadir", str(work / "data"), "--arrange", "0", "--orient", "0"]
    if filament is not None:
        args += ["--load-filaments", str(filament)]
    if slice_model:
        args += ["--slice", "0"]
    args += ["--export-3mf", output, "--outputdir", str(work), "--debug", "2", str(model)]
    completed = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if completed.returncode:
        raise RuntimeError(completed.stdout)
    result = json.loads((work / "result.json").read_text(encoding="utf-8"))
    if result["return_code"]:
        raise RuntimeError(result["error_string"])
    return result, completed.stdout


def refresh_thumbnails(cli, work, native):
    """Use the actual new mesh for saved previews instead of the two-piece template."""
    for camera in (0, 1):
        cmd = [
            str(cli), "--datadir", str(work / "data"), "--export-png", "0",
            "--camera-view", str(camera), "--outputdir", str(work), "--debug", "2", str(native),
        ]
        finished = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if finished.returncode:
            raise RuntimeError(finished.stdout)
    iso = work / "plate_1_0.png"
    top = work / "plate_1_1.png"
    small = work / "cover-128.png"
    subprocess.run(
        ["/usr/bin/sips", "-z", "128", "128", str(iso), "--out", str(small)],
        check=True, stdout=subprocess.DEVNULL,
    )
    previews = {
        "Metadata/plate_1.png": iso.read_bytes(),
        "Metadata/plate_1_small.png": small.read_bytes(),
        "Metadata/plate_no_light_1.png": iso.read_bytes(),
        "Metadata/top_1.png": top.read_bytes(),
    }
    updated = work / "with-preview.3mf"
    with ZipFile(native) as source, ZipFile(updated, "w", ZIP_DEFLATED) as archive:
        data = ET.fromstring(source.read(PLATE_PATH))
        xml_pref(data.find("plate"), "pick_file", "")
        for name in source.namelist():
            if name != "Metadata/pick_1.png":
                payload = previews[name] if name in previews else source.read(name)
                archive.writestr(name, xml(data) if name == PLATE_PATH else payload)
    updated.replace(native)


def package(stl, output, template, cli, support, material):
    points, faces, low, high = read_mesh(stl)
    extents = tuple(b-a for a, b in zip(low, high))
    if any(not math.isfinite(n) or n <= 0 for n in extents):
        raise ValueError(f"Invalid STL bounds {extents}")
    if extents[0] > 250 or extents[1] > 250 or extents[2] > 256:
        raise ValueError(f"STL plus 3-mm brim must fit the 256-mm P2S bed: {extents}")

    with TemporaryDirectory(prefix="sg90-p2s-") as temporary:
        work = Path(temporary)
        seed = work / "seed.3mf"
        native = work / output.name
        make_seed(template, stl, points, faces, low, high, support, seed, material)
        filament = None
        if material == "PETG":
            directory = cli.parent.parent / "Resources/profiles/BBL/filament"
            preset = load_filament_profile(directory, PETG_PRESET)
            filament = work / f"{PETG_PRESET}.json"
            filament.write_text(json.dumps(preset, ensure_ascii=False), encoding="utf-8")
        _, export_log = run(cli, work, seed, native.name, filament=filament)
        refresh_thumbnails(cli, work, native)
        with ZipFile(native) as project:
            if project.testzip() or any(name.endswith(".gcode") for name in project.namelist()):
                raise ValueError("Expected an intact, unsliced native 3MF")
            prefs = json.loads(project.read(PREFS_PATH))
        expected = {
            "printer_model": "Bambu Lab P2S",
            "nozzle_diameter": ["0.4"],
            "filament_type": [material],
            "layer_height": "0.12",
            "wall_loops": "5",
            "enable_support": "1" if support else "0",
        }
        if any(prefs[key] != value for key, value in expected.items()):
            raise ValueError(f"Native project preset mismatch: {[prefs[key] for key in expected]}")
        if material == "PETG" and any(
            prefs[key][0] != preset[key][0]
            for key in ("nozzle_temperature", "textured_plate_temp", "filament_flow_ratio",
                        "filament_density", "filament_max_volumetric_speed")
        ):
            raise ValueError("Native PETG profile does not match the resolved stock filament preset")

        result, slice_log = run(cli, work, native, "qa-only.3mf", slice_model=True)
        plate, = result["sliced_plates"]
        obj, = plate["objects"]
        if plate["warning_message"]:
            raise ValueError(plate["warning_message"])
        native_bbox = obj["bbox"]
        for key, expected_extent in zip(("width", "depth", "height"), extents):
            if not math.isclose(native_bbox[key], expected_extent, abs_tol=.02):
                raise ValueError(f"3MF bounding box does not match STL: {native_bbox}")
        if not math.isclose(native_bbox["z"], 0, abs_tol=.02) or obj["triangle_count"] != len(faces):
            raise ValueError(f"3MF build-plane position or triangle count changed: {obj}")
        for key, axis in (("x", 0), ("y", 1)):
            center = native_bbox[key] + extents[axis] / 2
            if not math.isclose(center, 128, abs_tol=.02):
                raise ValueError(f"3MF did not remain centered on the plate: {native_bbox}")
        support_seconds = {
            name: round(seconds, 2)
            for name, seconds in plate["feature_type_times"].items()
            if "support" in name.lower()
        }
        if bool(support_seconds) != bool(support):
            raise ValueError(f"Unexpected support toolpaths: {support_seconds}")
        with ZipFile(work / "qa-only.3mf") as sliced:
            with sliced.open("Metadata/plate_1.gcode") as gcode:
                layers = next(
                    int(line.split(b":", 1)[1]) for line in gcode
                    if line.startswith(b"; total layer number:")
                )

        version = re.search(r"Current BambuStudio Version ([\d.]+)", export_log)
        report = {
            "project": output.name,
            "slicer_version": version.group(1) if version else None,
            "printer": prefs["printer_model"],
            "nozzle_mm": float(prefs["nozzle_diameter"][0]),
            "filament": prefs["filament_settings_id"],
            "layer_height_mm": float(prefs["layer_height"]),
            "wall_loops": int(prefs["wall_loops"]),
            "infill": prefs["sparse_infill_density"],
            "bed": prefs["curr_bed_type"],
            "nozzle_temperature_c": int(prefs["nozzle_temperature"][0]),
            "textured_plate_temperature_c": int(prefs["textured_plate_temp"][0]),
            "max_volumetric_speed_mm3_s": float(prefs["filament_max_volumetric_speed"][0]),
            "brim_width_mm": float(prefs["brim_width"]),
            "support_mode": support,
            "support_feature_seconds": support_seconds,
            "objects": [obj],
            "estimated_seconds": round(plate["total_predication"]),
            "estimated_grams": round(sum(f["total_used_g"] for f in plate["filaments"]), 2),
            "total_layers": layers,
            "bridge_seconds": round(plate["feature_type_times"].get("Bridge", 0), 2),
            "slice_warning": plate["warning_message"],
            "stock_end_gcode_parser_notice": "Invalid T command (T65535)" in slice_log,
            "verified_by": "native 3MF project reload and CLI reslice",
            "project_sha256": hashlib.sha256(native.read_bytes()).hexdigest(),
            "source_stl_sha256": hashlib.sha256(stl.read_bytes()).hexdigest(),
            "physical_print_tested": False,
            "printer_job_sent": False,
        }
        shutil.copy2(native, output)
        report_text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        output.with_suffix(".slice-check.json").write_text(report_text, encoding="utf-8")
        print(report_text, end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stl", type=Path, help="binary STL oriented for printing")
    parser.add_argument("--material", choices=("PLA", "PETG"), default="PLA")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--template", type=Path, default=PROJECT,
                        help="native P2S 3MF containing the verified preset")
    parser.add_argument("--cli", type=Path, default=CLI)
    parser.add_argument(
        "--support",
        choices=("tree-bed", "tree-all"),
        help="enable tree support from the plate or from both plate and model",
    )
    args = parser.parse_args()
    default_output = PETG_PROJECT if args.material == "PETG" else PROJECT
    output = args.output or default_output
    package(args.stl.resolve(), output.resolve(), args.template.resolve(), args.cli, args.support,
            args.material)


if __name__ == "__main__":
    main()
