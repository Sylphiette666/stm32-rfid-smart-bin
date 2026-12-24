"""Compile the updated C1 module pad map and offline EasyEDA geometry inputs."""

from collections import Counter
import csv
import json
import math
from pathlib import Path


root = Path(__file__).resolve().parent
review = root.parent / "复核"
report_path = review / "九块模块针序与封装复核.json"
report = json.loads(report_path.read_text(encoding="utf-8"))
geometry = json.loads((root / "C1_模块几何.json").read_text(encoding="utf-8"))
circuit = json.loads((root / "C1_电气设计输入.json").read_text(encoding="utf-8"))
library = root / "嘉立创封装候选"
library.mkdir(exist_ok=True)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def mm(values):
    return [round(number, 5) for number in values]


def mil(value):
    return round(value / .0254, 4)


def silk_outline(body):
    a, b = (dimension / 2 + .9 for dimension in body)
    points = [(-a,-b),(a,-b),(a,b),(-a,b),(-a,-b)]
    return [{"layer":3,"startX":mil(x1),"startY":mil(y1),"endX":mil(x2),"endY":mil(y2),"width":6}
            for (x1,y1),(x2,y2) in zip(points,points[1:])]


def easyeda_pad(pad, first, slot_mm=None):
    x, y = pad["footprint_xy_mm"]
    shape = ["RECT", mil(1.85), mil(1.85), 0] if first else ["ELLIPSE", mil(1.85), mil(1.85)]
    # The builder passes this argument to the SDK create method, whose
    # documented write inputs are in mil. Some versions store drill tuples
    # differently, so verify the host's output dimensions via Excellon.
    hole = ["ROUND", mil(1.1)]
    rotation = 0
    if slot_mm:
        slot_width, slot_length = slot_mm
        shape = ["OVAL", mil(slot_length + .5), mil(slot_width + .75)]
        hole = ["SLOT", mil(slot_width), mil(slot_length)]
        rotation = 90
    return {"number":pad["position"],"layer":12,"x":mil(x),"y":mil(y),"rotation":rotation,
            "shape":shape,"hole":hole,"metallization":True}


# Record conflicting speaker claims explicitly. PCB net names use stable
# physical positions, independent of the seller's printed SPK numbers.
df_rows = report["modules"]["M06"]["rows"]
df_left = next(row["pads"] for row in df_rows if row["row"] == "L")
for position in (6, 8):
    contact = f"SPK_L{position}"
    row = df_left[position-1]
    assert row["position"] == f"L{position:02}"
    row.update({"c1_logical_contact":contact,"c1_net":contact,
                "pin_order_evidence":"台架已验证物理L6、L8成对驱动，来源中的SPK1/2名称互换，按排位编号"})

report["cross_spacing_readme"] = (
    "保留旧照片、实物针序来源。新资料中的名义封装及未决项见 dimension_update；设计值与实物试插分开。"
)
for module, notes in geometry["modules"].items():
    report["modules"][module]["dimension_update"] = notes
for module, comparison in geometry["cross_variant"].items():
    report["modules"][module]["archive_variant_comparison"] = comparison
for module, hardware in geometry["confirmed_hardware"].items():
    resolved = report["modules"][module]
    resolved["product"] = hardware["variant"]
    resolved["confirmed_hardware"] = hardware
    for row in resolved["rows"]:
        names = hardware["printed_rows"][row["row"]]
        assert len(names) == len(row["pads"])
        for pad, label in zip(row["pads"], names):
            net = circuit["modules"][module]["logical_contacts"][label]
            prior = pad["c1_net"] or pad["unverified_candidate_net"]
            assert prior is None or net == prior, (module, pad["position"], prior, net)
            pad.update(printed_label=label, c1_logical_contact=label, c1_net=net,
                       unverified_candidate_net=None, pin_order_evidence="用户实物正面照片，逐脚丝印")
    resolved["pin_order_confidence"] = "用户实物照片确认两排全部16个针位"
    resolved["remaining_checks"] = [
        "改向排针焊接前，断电使用实物试插两条独立母座，核对实配跨排距、壳体和焊尾。",
        "确认动力母座单触点额定值、合计启动/堵转电流和 STBY 上电/急停状态。"
    ]
report["sources"]["C1_geometry_update"] = {"path":"SmartBin_C1_联动设计/PCB设计输入/C1_模块几何.json",
                                            "type":"新商品截图、归档尺寸图与版型差异的核对"}
report["minimum_evidence_to_close"] = [
    "蓝色 TB6612 的16脚针序已确认。用实物试插转向后的两条母座，并验收动力接点的额定电流与实物启动电流。",
    "按实际母座对 STM32、MCP 三排试插。DFPlayer 实物夹持两条独立母座评估跨排方案；校核实际短针截面、槽旋转方向及触点额定电流。",
    "侧插母座须验证弯针的插入高度与接触面的左右镜向。核定 SWD、TF 抽取与侧插维护空间。"
]

anchor_x, anchor_y = geometry["carrier_origin_on_chassis"]
physical = {}
rows_out = []
for ref, module in report["modules"].items():
    spec = geometry["modules"].get(ref)
    contacts = circuit["modules"][ref]["logical_contacts"]
    effective = {
        "module": module["name"], "view": module["reference_view"],
        "geometry_status": "candidate_pre_layout" if spec else "previous_envelope_no_new_native_footprint",
        "pads": [],
    }
    if ref in geometry["confirmed_hardware"]:
        effective["confirmed_hardware"] = geometry["confirmed_hardware"][ref]
    if spec:
        x, y = spec["anchor_on_chassis"]
        effective["anchor_on_chassis_mm"] = [x,y]
        effective["carrier_anchor_mm"] = mm([x-anchor_x,y-anchor_y])
        effective["drawing_body_mm"] = spec["drawing_body"]
        effective["carrier_body_envelope_mm"] = mm([body + 2 * extra for body,extra in
                                                   zip(spec["drawing_body"],spec["envelope_margin_per_side"])])
        effective["placement"] = spec["placement"]
        assert set(spec["rows_local"]) == {row["row"] for row in module["rows"]}
    for row in module["rows"]:
        if spec:
            px, py, dx, dy = spec["rows_local"][row["row"]]
            assert math.isclose(math.hypot(dx,dy), spec["array_pitch"])
        for index,pad in enumerate(row["pads"]):
            contact = pad["c1_logical_contact"]
            status = "unresolved" if pad["unverified_candidate_net"] else ("connect" if pad["c1_net"] else "nc")
            if status == "connect":
                assert contacts.get(contact) == pad["c1_net"], (ref,pad)
            entry = {"position":pad["position"],"physical_label":pad["printed_label"],
                     "contact":contact,"net":pad["c1_net"],"intent":status}
            if status == "unresolved":
                entry["candidate_net"] = pad["unverified_candidate_net"]
            if spec:
                local = mm([px + dx * index,py + dy * index])
                entry["footprint_xy_mm"] = local
                entry["on_chassis_xy_mm"] = mm([x + local[0],y + local[1]])
                assert abs(local[0]) <= spec["drawing_body"][0]/2
                assert abs(local[1]) <= spec["drawing_body"][1]/2
            effective["pads"].append(entry)
            rows_out.append((ref,module["name"],module["reference_view"],pad["position"],pad["printed_label"],
                             contact,pad["c1_net"],pad["unverified_candidate_net"],pad["use"],pad["pin_order_evidence"],
                             "待验证",*(entry.get("on_chassis_xy_mm",("", "")))))
    physical[ref] = effective
    if spec:
        xy = [entry["footprint_xy_mm"] for entry in effective["pads"]]
        assert len({tuple(point) for point in xy}) == len(xy)
        slotted_row = spec.get("adjustable_row")
        if slotted_row:
            slot_width, slot_length = spec["socket_slot_mm"]
            assert slot_width >= .5 and slot_length >= 2 * slot_width
            square_tail_diagonal = .64 * math.sqrt(2)
            max_row_shift = max(abs(gap - spec["row_gaps"][0]) for gap in spec["possible_row_gaps"])
            # Keep the full pin diagonal inside the slot's straight section even
            # with the assumed square tail and a −0.08 mm dimensional allowance.
            assert square_tail_diagonal < slot_width - .08
            assert 2 * max_row_shift + square_tail_diagonal < slot_length - .08 - slot_width
        native = {"pads": [
            easyeda_pad(pad, index == 0,
                        spec["socket_slot_mm"] if slotted_row and pad["position"].startswith(slotted_row) else None)
            for index, pad in enumerate(effective["pads"])
        ], "lines":silk_outline(spec["drawing_body"])}
        assert sum(pad["hole"][0] == "SLOT" for pad in native["pads"]) == (8 if slotted_row else 0)
        write_json(library/f"{ref}_母座.footprint.json",native)

assert len(rows_out) == 128
intents = Counter(pad["intent"] for module in physical.values() for pad in module["pads"])
assert intents["unresolved"] == 0
assert len(list(library.glob("*.footprint.json"))) == len(geometry["modules"]) == 4
assert sum(len(physical[m]["pads"]) for m in geometry["modules"]) == 102
write_json(report_path,report)
with (review / "九块模块逐针表.csv").open("w",encoding="utf-8-sig",newline="") as f:
    writer = csv.writer(f)
    writer.writerow(("模块号","模块","观察方向","物理排位","引脚名","C1逻辑接点","C1网络",
                     "仅供核对的候选网络","用途","针序证据等级","封装实物试插","机体X_mm","机体Y_mm"))
    writer.writerows(rows_out)
write_json(root/"C1_模块座与逐脚板网.json",{
    "revision":geometry["revision"],"status":"offline_only",
    "counts":dict(intents),
    "contract":{"positions":"X向右、Y向上。建库传入的坐标、外形及孔元组尺寸使用mil。当前V4.1.117宿主的原始孔元组也是mil，已用临时Excellon输出对账。其他宿主需要实测换算。",
                "verify_before_live_write":"选母座后校验孔径、行程、方向、钻孔格式、实际库封装；不得按未决位置接网。"},
    "modules":physical
})
print(f"Prepared 4 footprints and 102 geometry positions; checked 128 pads, {intents['unresolved']} unresolved physical assignments")
