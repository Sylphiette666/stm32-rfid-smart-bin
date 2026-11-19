"""Retessellate the original STEP parts and prepare the fine slicing process."""
import argparse
import importlib.util
import json
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
LINEAR_TOLERANCE = .004
ANGULAR_TOLERANCE = .035
PROCESS_OVERRIDES = {
    "name": "SmartBin hinge PETG 008",
    "layer_height": "0.08",
    "initial_layer_print_height": "0.16",
    "resolution": "0.005",
    "top_shell_layers": "12",
    "bottom_shell_layers": "12",
    "enable_arc_fitting": "1",
    "outer_wall_speed": "18",
    "inner_wall_speed": "32",
    "top_surface_speed": "18",
    "initial_layer_speed": "15",
    "small_perimeter_threshold": "30",
    "small_perimeter_speed": "65%",
    "outer_wall_acceleration": "500",
    "top_surface_acceleration": "500",
    "default_acceleration": "1000",
    "support_interface_spacing": "0.35",
    "support_interface_speed": "30",
}


def prepare(work, baseline_process):
    work.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("hinge", BASE / "build.py")
    hinge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hinge)
    measurements = {}
    for step in sorted(BASE.glob("H0*.step")):
        name = step.stem
        part = cq.importers.importStep(str(step)).val()
        old = trimesh.load_mesh(BASE / (name + ".stl"))
        new_path = work / (name + ".stl")
        cq.exporters.export(hinge.oriented(part, name), str(new_path),
                            tolerance=LINEAR_TOLERANCE, angularTolerance=ANGULAR_TOLERANCE)
        new = trimesh.load_mesh(new_path)
        assert new.is_watertight and new.is_winding_consistent and len(new.split()) == 1, name
        assert np.allclose(new.extents, old.extents, rtol=0, atol=.015), name
        assert abs(new.volume - part.Volume()) / part.Volume() < .002, name
        assert len(new.faces) > len(old.faces), name
        measurements[name] = {"triangles_012": len(old.faces), "triangles_008": len(new.faces),
                              "extent_mm": new.extents.round(4).tolist(),
                              "max_extent_delta_mm": round(float(np.max(np.abs(new.extents-old.extents))), 6)}
    assert len(measurements) == 4
    (work / "mesh-check.json").write_text(json.dumps(measurements, indent=2) + "\n")
    process = json.loads(baseline_process.read_text(encoding="utf-8-sig"))
    process.update(PROCESS_OVERRIDES)
    (work / "process.json").write_text(json.dumps(process, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("baseline_process", type=Path, help="Process JSON used to slice the 0.12 mm trial")
    args = parser.parse_args()
    prepare(args.work, args.baseline_process)
