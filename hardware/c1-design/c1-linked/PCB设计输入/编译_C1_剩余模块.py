"""Produce typed EasyEDA inputs for the five C1 module sockets still to place."""

import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "嘉立创剩余模块"
ORIGIN = (18, 56)
PITCH_MM = 2.54
SAMTEC_DRAWING = "https://suddendocs.samtec.com/prints/ssw-1xx-xx-xxx-x-xx-xxx-xx-mkt.pdf"

# Top-side chassis coordinates. For the angled sockets, the row sits
# 8.51 + 1.524 mm behind the mating face (Samtec SSW, drawing Fig. 2).
ANGLED_BODY_MM = 8.51
ANGLED_TAIL_BEHIND_BODY_MM = 1.524
MODULES = {
    "M03": {
        "model": "普中 BY25Q64ES Flash",
        "body_bbox": (67, 141, 90, 160),
        "row_x": 69.3,
        "step_y": -PITCH_MM,
        "pins_first_edge": "+Y (VCC)",
        "mount": "back_vertical",
        "order_evidence": "用户实报 VCC–DI；普中套装图第6项相同。行中心到西侧裸板边 2.3 mm 是据同款图估计；2.54 mm 是配套母座标称。",
        "io": ("Power", "IN", "OUT", "Ground", "IN", "IN"),
    },
    "M05": {
        "model": "1117-3.3V 三针外设稳压板",
        "body_bbox": (111, 142, 124, 151),
        "mouth_x": 124.6,
        "step_y": -PITCH_MM,
        "pins_first_edge": "+Y (VIN)",
        "mount": "back_right_angle",
        "mpn": "SSW-103-03-F-S-RA",
        "mpn_source": "https://www.samtec.com/products/ssw-103-03-f-s-ra",
        "body_support": "按模块实际芯片面向上配作绝缘托垫；母座先与原件断电试插再固定高度。",
        "order_evidence": "实物 reg_front/reg_back 成对核对，芯片面向观察者、针尖朝上时 VIN 在左；转为针尖朝 +X 后 VIN 朝 +Y。配套母座为 2.54 mm。",
        "io": ("Power", "OUT", "Ground"),
    },
    "M07": {
        "model": "HC-05 带载板，POWER 3.6–6V / LEVEL 3.3V",
        "body_bbox": (16, 146, 55, 162),
        "mouth_x": 55.6,
        "step_y": PITCH_MM,
        "pins_first_edge": "-Y (STATE)",
        "mount": "front_right_angle",
        "mpn": "SSW-106-03-F-S-RA",
        "mpn_source": "https://www.samtec.com/products/ssw-106-03-f-s-ra",
        "body_support": "按弯针中心实际高度使用绝缘托垫；带天线的芯片面朝上，天线朝 -X，断电比对 STATE/EN 丝印后插入。",
        "order_evidence": "现有模块台架确认 STATE–RXD–TXD–GND–VCC–EN 和电压印字；用同印字的 ZS-040 正反面图核定前视方向，入座前读取实物 STATE/EN 校验。",
        "order_source": "https://protosupplies.com/product/hc-05-zs-040-bluetooth-module/",
        "antenna_keepout_chassis_mm": (18, 141, 31, 167),
        "io": ("OUT", "IN", "OUT", "Ground", "Power", "IN"),
    },
    "M08": {
        "model": "普中 MPU6050 八针模块",
        "body_bbox": (109, 110, 134, 135),
        "row_x": 111.0,
        "step_y": -PITCH_MM,
        "pins_first_edge": "+Y (VCC)",
        "mount": "back_vertical",
        "order_evidence": "实物照片报告整排 INT–VCC；安装图元件面朝上且 VCC 在排顶。西侧行中心距离板边 2.0 mm 为同款图估计，实物轴标 X 右 Y 上。",
        "io": ("Power", "Ground", "IN", "BI", "BI", "IN", "IN", "OUT"),
    },
    "M09": {
        "model": "普中 3.3V 高有效三针有源蜂鸣模块",
        "body_bbox": (137, 137, 161, 152),
        "row_x": 139.1,
        "step_y": -PITCH_MM,
        "pins_first_edge": "+Y (BP)",
        "mount": "back_vertical",
        "order_evidence": "台架实物依次 BP/GND/VCC，普中套装图第3项排在左，CN23 在排底。行中心到西侧板边 2.1 mm 为同款图估计。",
        "io": ("IN", "Ground", "Power"),
    },
}


def exported_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def mil(mm):
    return round(mm / 0.0254, 4)


def relative(point, anchor):
    return [round(x - base, 5) for x, base in zip(point, anchor)]


def lines_for(box, anchor):
    left, bottom, right, top = box
    corners = [(left, bottom), (right, bottom), (right, top), (left, top), (left, bottom)]
    result = []
    for start, end in zip(corners, corners[1:]):
        x1, y1 = relative(start, anchor)
        x2, y2 = relative(end, anchor)
        result.append({"layer": 3, "startX": mil(x1), "startY": mil(y1),
                       "endX": mil(x2), "endY": mil(y2), "width": 6})
    return result


def typed_symbol(pins, types):
    half_width = 35
    half_height = 10 * (len(pins) + 1)
    result = {"outline": [-half_width, -half_height, half_width, -half_height,
                          half_width, half_height, -half_width, half_height,
                          -half_width, -half_height], "pins": []}
    for index, (pin, electrical_type) in enumerate(zip(pins, types, strict=True)):
        result["pins"].append({"number": pin["number"], "name": pin["name"],
                               "x": -half_width - 20, "y": 10 * (len(pins) - 1 - 2 * index),
                               "rotation": 180, "length": 20, "pinType": electrical_type, "shape": "None"})
    return result


def build_module(ref, spec, recorded, logical):
    body = spec["body_bbox"]
    y_mid = (body[1] + body[3]) / 2
    angled = "mouth_x" in spec
    if angled:
        x_mouth = spec["mouth_x"]
        row_x = x_mouth + ANGLED_BODY_MM + ANGLED_TAIL_BEHIND_BODY_MM
        anchor = (row_x, y_mid)
        half_length = (len(recorded["pads"]) * PITCH_MM + .51) / 2
        housing = (x_mouth, y_mid - half_length, x_mouth + ANGLED_BODY_MM, y_mid + half_length)
        silk_box = (housing[0] - .2, housing[1] - .15, housing[2] + .3, housing[3] + .15)
    else:
        row_x = spec["row_x"]
        anchor = ((body[0] + body[2]) / 2, y_mid)
        housing = None
        silk_box = (body[0] - .5, body[1] - .5, body[2] + .5, body[3] + .5)
    pins = []
    pad_types = spec["io"]
    for index, record in enumerate(recorded["pads"]):
        number = record["position"]
        assert number == f"P{index + 1:02}" and record["intent"] in {"nc", "connect"}, record
        assert logical.get(record["contact"]) == record["net"], (ref, record, logical)
        point = [round(row_x, 5), round(y_mid + (index - (len(recorded["pads"]) - 1) / 2) * spec["step_y"], 5)]
        pins.append({"number": number, "name": record["physical_label"], "net": record["net"],
                     "chassis_mm": point, "local_mm": relative(point, anchor), "intent": record["intent"]})
    typed = []
    for index, pin in enumerate(pins):
        x, y = pin["local_mm"]
        shape = ["RECT", mil(1.85), mil(1.85), 0] if not index else ["ELLIPSE", mil(1.85), mil(1.85)]
        typed.append({"number": pin["number"], "layer": 12, "x": mil(x), "y": mil(y), "rotation": 0,
                      "shape": shape, "hole": ["ROUND", mil(1.1)], "metallization": True})
    footprint = {"pads": typed, "lines": lines_for(silk_box, anchor)}
    symbol = typed_symbol(pins, pad_types)
    assert [item["number"] for item in symbol["pins"]] == [item["number"] for item in footprint["pads"]]
    assert all(math.isclose(b["local_mm"][1] - a["local_mm"][1], spec["step_y"]) for a, b in zip(pins, pins[1:]))
    assert all(body[1] < item["chassis_mm"][1] < body[3] for item in pins)
    assert all((18 < x < 174 and 56 < y < 182) for x, y in (item["chassis_mm"] for item in pins))
    carrier_point = relative(anchor, ORIGIN)
    result = {"model": spec["model"], "designator": ref, "chassis_anchor_mm": [round(p, 5) for p in anchor],
              "pcb_anchor_mm": carrier_point, "pcb_anchor_mil": [mil(p) for p in carrier_point],
              "rotation_deg": 0, "pins": pins, "body_bbox_chassis_mm": body,
              "socket_bbox_chassis_mm": [round(p, 5) for p in housing] if housing else None,
              "module_pin_exit_direction": "+X" if angled else "-Z",
              "socket_mating_face": "-X" if angled else "+Z",
              "pin_pitch_mm": PITCH_MM, "pin_order_from": spec["pins_first_edge"],
              "mount": spec["mount"], "order_evidence": spec["order_evidence"],
              "retained_fit_verification": "实物断电试插核对相位、插入深度、焊后高度和支撑。" if angled else
              "向背面改针，断电导通与首件试插验证。",
              "symbol_spec": f"{ref}_母座.symbol.json", "footprint_spec": f"{ref}_母座.footprint.json"}
    if angled:
        result.update(mpn=spec["mpn"], mpn_source=spec["mpn_source"], manufacturer_drawing=SAMTEC_DRAWING,
                      socket_mouth_x_chassis_mm=spec["mouth_x"], body_support=spec["body_support"])
    if ref == "M07":
        result.update(order_source=spec["order_source"],
                      antenna_keepout_chassis_mm=spec["antenna_keepout_chassis_mm"],
                      antenna_keepout_pcb_mil=[mil(p - ORIGIN[i % 2])
                                               for i, p in enumerate(spec["antenna_keepout_chassis_mm"])],
                      placement_change="保持所选 −X 天线方向和 Y 坐标，模块向车尾移动 3 mm 给卧式母座留出尾部空间。")
    return result, symbol, footprint


def main():
    physical = json.loads((ROOT / "C1_模块座与逐脚板网.json").read_text(encoding="utf-8"))["modules"]
    schematic = json.loads((ROOT / "C1_电气设计输入.json").read_text(encoding="utf-8"))["modules"]
    OUT.mkdir(exist_ok=True)
    results = {}
    for ref, spec in MODULES.items():
        result, symbol, footprint = build_module(ref, spec, physical[ref], schematic[ref]["logical_contacts"])
        results[ref] = result
        exported_json(OUT / result["symbol_spec"], symbol)
        exported_json(OUT / result["footprint_spec"], footprint)
    assert sum(len(part["pins"]) for part in results.values()) == 26
    assert sum(pin["net"] is not None for part in results.values() for pin in part["pins"]) == 21
    exported_json(OUT / "placements.json", {"origin_mm": ORIGIN, "modules": results})
    print("5 symbols, 5 footprints, 26 pads, 21 pins on named nets and 5 explicit NC")


if __name__ == "__main__":
    main()
