#!/usr/bin/env python3
"""C1 SG90 内齿舵臂。读取 plates.json 和本次导出的 STL，独立离线切片。

在项目根用 .sg90-onepiece-cad-20261201/venv/bin/python -B 调用。
默认所有盘 PETG。可选 --plate 1 --plate 3，或 --plate 01_试配 --material PLA。
复用项目打印目录下的源设计/pack_p2s.py，只取空工程设置和封装函数。
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import trimesh
from scipy.signal import find_peaks, peak_widths

HERE = Path(__file__).resolve().parents[1]
PRINT = HERE.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(PRINT / "源设计"))
import pack_p2s as pack

REPO = PRINT.parents[1] / "stm32-rfid-smart-bin"
PRESETS = REPO / "hardware/mechanical/print-backup/easy-support-20261104/projects"
SAMPLES = (2.4, 3.2, 4.0)
CONFIGURE_BASE = pack.configure_quality
N = 1440
ANGLES = np.arange(N) * (math.tau / N)
RAYS = np.column_stack((np.cos(ANGLES), np.sin(ANGLES)))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def basename(s):
    check(isinstance(s, str) and s not in ("", ".", "..") and Path(s).name == s,
          f"名称应为单个文件名 {s!r}")
    return s


def arrange(names, directory):
    """每行同高，保留清单顺序。坐标为左下角，轴心按 STL 原始包络还原。"""
    check(1 <= len(names) <= 8, "每盘限 1 到 8 件")
    parts = []
    for name in names:
        src = directory / (basename(name) + ".stl")
        m = trimesh.load_mesh(src, process=True)
        check(m.is_volume and m.body_count == 1 and abs(m.bounds[0, 2]) < .002,
              f"{name} 必须是单一封闭实体且最低点为 Z0")
        parts.append(dict(name=name, mesh=m, sha256=hashlib.sha256(src.read_bytes()).hexdigest()))
    w, h = np.max([p["mesh"].extents[:2] for p in parts], axis=0)
    gap = 11.
    choices = []
    for cols in range(1, len(names) + 1):
        rows = math.ceil(len(names) / cols)
        a, b = cols * (w + gap) - gap, rows * (h + gap) - gap
        if max(a, b) < 230:
            choices.append((max(a, b), rows, cols, b))
    check(choices, "当前布局放不下，请拆盘")
    _, rows, cols, b = min(choices)
    for i, p in enumerate(parts):
        row, col = divmod(i, cols)
        count = min(cols, len(parts)-row*cols)
        ctr = np.array([128 + (col - (count-1)/2)*(w+gap),
                        128 + b/2 - h/2 - row*(h+gap)])
        m = p["mesh"]
        p["corner"] = ctr - m.extents[:2]/2
        p["axis"] = p["corner"] - m.bounds[0, :2]
    return parts


def build_seed(work, material, title, parts, directory):
    def quality(prefs, plate):
        CONFIGURE_BASE(prefs, plate)
        prefs.update({
            "print_settings_id": f"C1 SG90 0.10mm {material} P2S",
            "enable_support": "0", "wall_generator": "arachne", "wall_loops": "5",
            "brim_type": "outer_only", "brim_width": "3", "brim_object_gap": "0.10",
            "initial_layer_print_height": "0.20", "outer_wall_line_width": "0.36",
            "inner_wall_line_width": "0.40", "resolution": "0.003",
            "enable_arc_fitting": "0", "xy_contour_compensation": "0",
            "xy_hole_compensation": "0", "seam_gap": "8%",
            "top_shell_layers": "6", "bottom_shell_layers": "6", "sparse_infill_density": "55%", "sparse_infill_pattern": "gyroid",
        })
        for k, v in {
            "initial_layer_speed": 18, "outer_wall_speed": 27, "inner_wall_speed": 70,
            "top_surface_speed": 37, "small_perimeter_threshold": 8,
            "small_perimeter_speed": "75%", "outer_wall_acceleration": 450,
            "gap_infill_speed": 25, "internal_solid_infill_speed": 75,
        }.items():
            prefs[k] = [str(v)]*len(prefs[k]) if isinstance(prefs[k], list) else str(v)
    code = "R3D_PETG" if material == "PETG" else "PLA"
    pack.TEMPLATE = PRESETS / f"P2S_UPPER_INTEGRATED_{code}_EASYSUPPORT_0.28.3mf"
    pack.MESH = directory
    pack.layer_heights[3] = "0.10"
    pack.revision_names[3] = f"C1 SG90 {material} {title}"
    pack.configure_quality = quality
    counts = Counter(p["name"] for p in parts)
    pack.BOM = {p["name"]: {"数量": counts[p["name"]], "盘": 3,
                            "打印方向包络_mm": p["mesh"].extents.tolist()} for p in parts}
    pack.layouts[3] = [(p["name"], *p["corner"]) for p in parts]
    pack.validate_layout(3)
    seed = pack.make_seed(3, work)
    # 3 是模板内部的无支撑配置序号。本项目每份只含一个盘。
    cleaned = work / "SG90.3mf"
    with ZipFile(seed) as src, ZipFile(cleaned, 'w', 8) as out:
        for entry in src.namelist():
            block = src.read(entry)
            if entry == "3D/3dmodel.model":
                block = block.replace(b" / Plate 3</", b"</")
            elif entry == "Metadata/model_settings.config":
                block = block.replace((pack.revision_names[3]+" 3").encode(),pack.revision_names[3].encode())
            out.writestr(entry, block)
    return cleaned


def slice_local(work, seed):
    # 独立配置、缓存、临时目录，命令行只生成本地文件。
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "LC_CTYPE") if k in os.environ}
    env.update(HOME=str(work), CFFIXED_USER_HOME=str(work), TMPDIR=str(work)+"/",
               XDG_CACHE_HOME=str(work/"cache"), XDG_CONFIG_HOME=str(work/"config"))
    args = ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)",
            pack.CLI, "--datadir", str(work/"data"), "--arrange", "0", "--orient", "0",
            "--slice", "0", "--export-3mf", "sliced.3mf", "--outputdir", str(work),
            "--debug", "2", str(seed)]
    proc = subprocess.run(args, cwd=work, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240)
    report = work / "result.json"
    if proc.returncode or not report.exists():
        raise RuntimeError(f"Bambu Studio 离线切片失败，返回码 {proc.returncode}。"
                           + proc.stdout.decode(errors="replace")[-900:])
    res = json.loads(report.read_text(encoding="utf-8"))
    check(len(res.get("sliced_plates", [])) == 1, "切片器未返回单盘结果")
    return work / "sliced.3mf", res["sliced_plates"][0]


def toolpaths(gcode):
    """只取 M83 正挤出。擦拭、空移和回抽仍须更新当前位置。"""
    moves = {z: [] for z in SAMPLES}
    widths = {z: [] for z in SAMPLES}
    width = .36
    feature = ""
    z = x = y = None
    layers = []
    relative = False
    fields = re.compile(r"([XYE])(-?(?:\d+\.?\d*|\.\d+))")
    for line in gcode.splitlines():
        if line.startswith("; Z_HEIGHT:"):
            z = round(float(line.split(":")[1]), 4)
            layers.append(z)
            # 连续打印同类刀路时，FEATURE 与 LINE_WIDTH 都可跨层沿用。
        elif line.startswith("; LINE_WIDTH:"):
            width = float(line.split(":")[1])
        elif line.startswith("; FEATURE:"):
            feature = line.split(":")[1].strip()
            check(not feature.startswith("Support"), "刀路包含支撑")
        elif line.startswith(("M83", "M82")):
            relative = line.startswith("M83")
        elif line.startswith(("G1 ", "G0 ", "G2 ", "G3 ")):
            v = dict((k, float(a)) for k, a in fields.findall(line.partition(";")[0]))
            nx, ny = v.get("X", x), v.get("Y", y)
            if z in moves and feature == "Outer wall" and v.get("E", 0) > 0 and ("X" in v or "Y" in v):
                check(relative and line.startswith("G1 ") and None not in (x, y, nx, ny),
                      "不支持的挤出模式、缺失坐标或弧线")
                moves[z].append(((x, y), (nx, ny)))
                widths[z].append(width)
            x, y = nx, ny
    check(layers and abs(layers[0]-.2)<.001 and np.allclose(np.diff(layers), .1, atol=.001),
          "切片层高和配置不一致")
    check(all(moves.values()), "未找到所需高度的 Outer wall")
    return layers, {z: (np.asarray(m), np.asarray(widths[z])) for z, m in moves.items()}


def profile(segments, limit):
    """用从轴心发出的射线与实际线段求交，取第一处交点。仅补齐短接缝。"""
    r = np.full(N, np.inf)
    nearby = (np.linalg.norm(segments, axis=2).min(axis=1) < limit)
    segs = segments[nearby]
    for i in range(0, len(segs), 128):
        s = segs[i:i+128]
        x, y = s[:, 0].T
        dx, dy = (s[:, 1]-s[:, 0]).T
        u, v = RAYS[:, :1], RAYS[:, 1:]
        det = u * dy - v * dx
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (x*dy-y*dx)/det
            f = (x*v-y*u)/det
        valid = (f >= -1e-7) & (f <= 1+1e-7) & (t > 0) & (t < limit)
        r = np.minimum(r, np.where(valid, t, np.inf).min(axis=1))
    ok = np.flatnonzero(np.isfinite(r))
    coverage = len(ok)/N
    if coverage < .98:
        return None, coverage
    return np.interp(np.arange(N), ok, r[ok], period=N), coverage


def peaks(r):
    # 环形信号复制三次，避开零度接缝。过滤低于 25 μm 的细分弦和舍入波纹。
    ii, stat = find_peaks(np.tile(r, 3), distance=N//40, prominence=.025, wlen=N//10+1)
    valid = (ii >= N) & (ii < 2*N)
    # 平顶齿的两个角点可能等高，用半突出度处的中心估计齿槽相位。
    _, _, left, right = peak_widths(np.tile(r, 3), ii, rel_height=.5, wlen=N//10+1)
    idx = ((left[valid] + right[valid])/2 - N) % N
    prom = stat["prominences"][valid]
    return idx, {
        "峰数": len(idx), "最小半径_mm": round(float(r.min()), 4),
        "最大半径_mm": round(float(r.max()), 4), "径向峰谷差_mm": round(float(np.ptp(r)), 4),
        "峰突出度中位数_mm": round(float(np.median(prom)), 4) if len(idx) else 0.,
    }


def inspect_hole(part, moves):
    reports = []
    for z, (paths, widths) in moves.items():
        # 第 z 层的几何截面在 z - 一半层高，避开恰落在平面上的三角形。
        section = trimesh.intersections.mesh_plane(part["mesh"], [0,0,1], [0,0,z-.05])
        design, coverage = profile(section[:, :, :2], 4.)
        check(design is not None and coverage > .999, f"{part['name']} Z={z} 轴心处缺少闭合内孔")
        target, dm = peaks(design)
        local = paths - part["axis"]
        # 只考虑靠近原点的轮廓，排除臂外缘和球头孔。颈部一圈宽线同时接触孔壁和外圆。
        limit = design.max()+.60
        mask = np.linalg.norm(local, axis=2).max(axis=1) < limit
        near = local[mask]
        path, coverage = profile(near, limit)
        a, b = near[:, 0], near[:, 1]
        da = np.arctan2(a[:,0]*b[:,1]-a[:,1]*b[:,0], (a*b).sum(axis=1))
        turns = float(np.abs(da).sum()/math.tau)
        w = widths[mask]
        kind = "孔壁独立轮廓"
        if z >= 3.7:
            kind = "薄颈单圈变宽线，兼作孔壁与外圆" if .96 <= turns <= 1.04 else "薄颈多道或不完整轮廓"
        result = {"Z_mm": z, "STL截面": dm, "刀路角覆盖率": round(coverage, 5),
                  "孔区Outer_wall圈数": round(turns, 4), "孔区刀路": kind,
                  "孔区指令线宽范围_mm": [round(float(v),5) for v in (w.min(), w.max())] if len(w) else []}
        reports.append(result)
        if path is None:
            result.update({"判定": "刀路覆盖不足，无法确认齿数", "匹配齿数": None})
            continue
        actual, am = peaks(path)
        # 相位误差不超过 1/4 齿距，每个实际峰只能匹配一个设计齿槽。
        matched = 0
        if len(target) and len(actual):
            diff = np.abs(target[:, None] - actual[None, :])
            distance = np.minimum(diff, N-diff)
            limit = N/(4*len(target))
            chosen = distance.argmin(axis=1)
            matched = len(set(chosen[distance.min(axis=1) <= limit]))
        ratio = (am["峰突出度中位数_mm"]/dm["峰突出度中位数_mm"]
                 if dm["峰突出度中位数_mm"] else None)
        result.update({"Outer_wall中心线": am, "匹配齿数": matched,
                       "峰突出度比": None if ratio is None else round(ratio, 3)})
        if not len(target):
            verdict = "STL未检测到显著齿形"
        elif matched == len(target) == len(actual):
            verdict = "峰数与相位吻合" if ratio >= .5 else "峰数吻合，起伏衰减明显"
        elif matched == 0:
            verdict = "未检测到对应齿形"
        else:
            verdict = "部分峰未匹配或出现额外峰"
        result["判定"] = verdict
    return {"名称": part["name"], "轴心XY_mm": part["axis"].round(5).tolist(),
            "STL_SHA256": part["sha256"], "逐层": reports}


def verify(archive, facts, parts, mat):
    check(len(facts["objects"]) == len(parts), "切片物件数不符")
    check(not facts.get("warning_message"), f"切片警告 {facts.get('warning_message')}")
    with ZipFile(archive) as z:
        check(z.testzip() is None, "3MF 校验失败")
        check([p for p in z.namelist() if p.endswith(".gcode")] == ["Metadata/plate_1.gcode"],
              "仅允许单盘刀路")
        blob = z.read("Metadata/plate_1.gcode")
        check(hashlib.md5(blob).hexdigest() == z.read("Metadata/plate_1.gcode.md5").decode().strip().lower(),
              "3MF 内刀路摘要不一致")
        prefs = json.loads(z.read("Metadata/project_settings.config"))
        check(prefs["printer_model"] == "Bambu Lab P2S" and prefs["nozzle_diameter"] == ["0.4"]
              and prefs["curr_bed_type"] == "Textured PEI Plate"
              and prefs["filament_type"] == [mat] and prefs["enable_support"] == "0"
              and prefs["wall_generator"] == "arachne" and prefs["enable_arc_fitting"] == "0"
              and float(prefs["resolution"]) <= .004 and float(prefs["outer_wall_line_width"]) == .36,
              "切片回读参数不符")
        model = ET.fromstring(z.read("3D/3dmodel.model"))
        objs = model.find(pack.q("resources")).findall(pack.q("object"))
        builds = list(model.find(pack.q("build")))
        check(len(builds) == len(parts) == len(objs), "3MF 存在缺件或多余物件")
        for item, p, fact in zip(builds, parts, facts["objects"]):
            mesh = p["mesh"]
            t = np.array(item.attrib["transform"].split(), float).reshape(4, 3)
            expected = np.r_[p["corner"], 0.] + mesh.extents/2
            check(np.allclose(t[:3], np.eye(3), atol=1e-5) and np.allclose(t[3], expected, atol=.002),
                  "物件被缩放、转向或位移")
            bbox = fact["bbox"]
            actual = [bbox[k] for k in ("x", "y", "z", "width", "depth", "height")]
            check(fact["name"] == p["name"] and fact["triangle_count"] == len(mesh.faces)
                  and np.allclose(actual, np.r_[p["corner"], 0., mesh.extents], atol=.002),
                  f"{p['name']} 输出包络或三角面数不符")
    gcode = blob.decode("utf-8", errors="replace")
    layers, moves = toolpaths(gcode)
    check(abs(max(layers)-max(p["mesh"].extents[2] for p in parts)) < .08, "最高层异常")
    keys = ("printer_model", "nozzle_diameter", "curr_bed_type", "filament_settings_id",
            "nozzle_temperature", "textured_plate_temp", "layer_height", "initial_layer_print_height",
            "wall_generator", "wall_loops", "outer_wall_line_width", "outer_wall_speed",
            "small_perimeter_speed", "enable_arc_fitting", "resolution", "enable_support")
    return {"切片器": gcode.splitlines()[1].lstrip("; "), "参数": {k:prefs[k] for k in keys},
            "层数": len(layers), "对象数": len(parts), "估时_s": facts["total_predication"],
            "估计用料_g": round(sum(float(f.get("total_used_g", 0)) for f in facts["filaments"]), 3),
            "警告": facts.get("warning_message", ""), "实物验证": False,
            "核验方法": "每0.25°测量一次STL和外墙正挤出线段的第一交点。缺失角度≤2%时插值。"
                      "峰突出度≥0.025 mm且间距≥9°，半突出度中心按设计峰±1/4齿距匹配。"
                      "刀路中心线不含料线宽度、挤出形变和收缩，不能用作实物孔径或强度证明。",
            "内齿刀路": [inspect_hole(p, moves) for p in parts],
            "3MF_SHA256": hashlib.sha256(archive.read_bytes()).hexdigest()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plate", action="append", help="从 1 起的盘号或完整盘名，可重复")
    ap.add_argument("--material", type=str.upper, choices=["PETG", "PLA"], default="PETG")
    ap.add_argument("--root", type=Path, default=HERE, help="含零件STL和装配与核验的目录")
    args = ap.parse_args()
    root = args.root.resolve()
    checks, geometry, output = root/"装配与核验", root/"零件STL", root/"P2S打印工程"
    manifest = json.loads((checks/"plates.json").read_text(encoding="utf-8"))
    names = [basename(j["name"]) for j in manifest]
    check(names and len(set(names)) == len(names), "盘名重复或清单为空")
    wanted = set()
    for key in args.plate or names:
        if key in names:
            wanted.add(key)
        elif key.isdecimal() and 1 <= int(key) <= len(names):
            wanted.add(names[int(key)-1])
        else:
            ap.error("清单中没有该盘 " + key)
    output.mkdir(parents=True, exist_ok=True)
    for job in manifest:
        title = job["name"]
        if title not in wanted:
            continue
        mat = args.material
        dest = output / f"{title}_P2S_{mat}.3mf"
        parts = arrange(job["items"], geometry)
        with tempfile.TemporaryDirectory(prefix="c1-sg90-") as d:
            work = Path(d).resolve()
            seed = build_seed(work, mat, title, parts, geometry)
            sliced, facts = slice_local(work, seed)
            report = verify(sliced, facts, parts, mat)
            report["文件"] = dest.name
            shutil.copyfile(sliced, dest)
            (checks / f"切片_{title}_{mat}.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        print(dest.name, report["估时_s"], "s", report["估计用料_g"], "g", flush=True)
        for item in report["内齿刀路"]:
            print(" ", item["名称"], [(d["匹配齿数"], d["STL截面"]["峰数"], d["判定"]) for d in item["逐层"]], flush=True)


if __name__ == "__main__":
    main()

