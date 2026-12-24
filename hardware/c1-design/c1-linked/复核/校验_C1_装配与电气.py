"""Regenerate the digital assembly and electrical verification report for C1."""

from itertools import combinations
import hashlib
import json
from math import hypot, isclose
from pathlib import Path
import re
import sys


folder = Path(__file__).resolve().parent
approved_view = Path(sys.argv[1])
source = folder.parent / "PCB设计输入" / "C1_电气设计输入.json"
geometry_source = source.with_name("C1_模块几何.json")
pad_map_source = source.with_name("C1_模块座与逐脚板网.json")
layout_text = approved_view.read_text(encoding="utf-8")
layout = json.loads(re.search(r'<script id="sb-layout-datums" type="application/json">\s*(.*?)\s*</script>', layout_text, re.S)[1])
circuit = json.loads(source.read_text(encoding="utf-8"))
by_ref = {part["ref"]: part for part in circuit["parts"]}
ports = {port["ref"]: port for port in circuit["ports"]}
modules = circuit["modules"]
geometry = json.loads(geometry_source.read_text(encoding="utf-8"))
pad_map = json.loads(pad_map_source.read_text(encoding="utf-8"))["modules"]

for spec in geometry["modules"].values():
    body = layout["modules"][spec["assembly_layout_key"]]
    x, y = spec["anchor_on_chassis"]
    a, b = (size + 2 * margin for size, margin in
            zip(spec["drawing_body"], spec["envelope_margin_per_side"]))
    assert isclose(body["x"] + body["a"] / 2, x)
    assert isclose(body["y"] + body["b"] / 2, y)
    body.update(x=x-a/2, y=y-b/2, a=a, b=b)


def footprint(box):
    return box["x"], box["y"], box["x"] + box["a"], box["y"] + box["b"]


def overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def distance(a, b):
    return hypot(max(a[0]-b[2], b[0]-a[2], 0), max(a[1]-b[3], b[1]-a[3], 0))


def in_board(item):
    a, b = footprint(item), footprint(layout["pcb"])
    return b[0] <= a[0] <= a[2] <= b[2] and b[1] <= a[1] <= a[3] <= b[3]


def nets(ref):
    return tuple(by_ref[ref]["pins"][str(n)] for n in range(1, len(by_ref[ref]["pins"]) + 1))


def need(ref, expected, value=None, dnp=None):
    assert nets(ref) == expected, (ref, nets(ref), expected)
    if value is not None:
        assert by_ref[ref]["value"] == value, ref
    if dnp is not None:
        assert by_ref[ref]["dnp"] is dnp, ref


# Check the critical branches independently of the compiler that emitted them.
need("R1", ("VBAT_SW", "BAT_ADC_DIV"), "33k")
need("R2", ("BAT_ADC_DIV", "GND"), "10k")
need("R25", ("US_ECHO_RAW", "PB1"), "12k")
need("R26", ("PB1", "GND"), "20k")
need("R29", ("PB11", "3V3_EXT"), "4.7k", False)
need("R30", ("PB10", "DF_RX"), "1k", False)
need("R34", ("MCP_GPB5", "GND"), "10k", False)
need("R35", ("MCP_GPB6", "GND"), "10k", False)
need("R36", ("PB9", "GND"), "10k", False)
need("R19", ("3V3_CORE", "KILL_BASE"), "4.7k")
need("R21", ("PB5", "STBY_PRE"), "1k")
need("R22", ("PB5", "GND"), "10k")
need("R23", ("STBY_OUT", "GND"), "10k")
need("U9", (None, "STBY_PRE", "GND", "STBY_OUT", "3V3_EXT"))
need("U10", ("PA8", "GND", "PA11", "MOTOR_PWM_B", "3V3_EXT", "MOTOR_PWM_A"))
need("R59", ("PA8", "GND"), "10k", False)
need("R60", ("PA11", "GND"), "10k", False)
need("C16", ("3V3_EXT", "GND"), "100nF")
need("C17", ("3V3_EXT", "GND"), "100nF")
for channel in range(3):
    need(f"D{channel+1}", ("3V3_EXT", None, f"INPUT_BIAS_{channel}"))
    need(f"R{39+2*channel}", (f"IR{channel}_RAW", f"INPUT_BIAS_{channel}"), "10k", False)
    need(f"R{52+channel}", (f"IR{channel}_RAW", "GND"), "10k", True)
need("D4", ("3V3_CORE", None, "INPUT_BIAS_5"))
assert by_ref["D4"]["dnp"]
need("R49", ("IR5_RAW", "INPUT_BIAS_5"), "10k", True)
need("R57", ("IR5_RAW", "GND"), "100k", False)
need("R58", ("DF_BUSY_RAW", "GND"), "100k", False)
need("Q4", ("LED_GATE", "GND", "LED_NEG"))
assert {"R13", "R14", "R37", "R51"}.isdisjoint(by_ref)
assert len(modules) == 9 and len(ports) == 24
assert all(len(members) >= 2 for members in circuit["nets"].values())
assert set(circuit["nets"]["3V3_CORE"]).isdisjoint(circuit["nets"]["3V3_EXT"])
assert tuple(ports["J6"]["pins"].values()) == ("VBAT_SW", "ESTOP_NC1_RETURN", "VBAT_SW", "ESTOP_NC2_RETURN")
assert tuple(ports["J13"]["pins"].values()) == ("SPK_L6", "SPK_L8")
assert circuit["board"]["motherboard_holes_mechanical_xy"] == layout["pcb_supports"]
assert circuit["board"]["mechanical_xy_origin"] == [layout["pcb"]["x"], layout["pcb"]["y"]]
assert circuit["board"]["mechanical_xy_origin"] == geometry["carrier_origin_on_chassis"]
assert circuit["board"]["xy_mm"] == [layout["pcb"]["a"], layout["pcb"]["b"]]
assert circuit["board"]["bottom_z"] == layout["pcb"]["z"]

groups = {**layout["modules"], **layout["connector_envelopes"]}
for name,item in groups.items():
    assert in_board(item), name
for (a, first), (b, second) in combinations(groups.items(), 2):
    assert not overlap(footprint(first), footprint(second)), (a, b)
for x, y in layout["pcb_supports"]:
    washer_radius = 3.5
    washer_box = (x-washer_radius, y-washer_radius, x+washer_radius, y+washer_radius)
    assert all(not overlap(washer_box, footprint(part)) for part in groups.values()), (x,y)

min_boss_to_pad = float("inf")
for ref, spec in geometry["modules"].items():
    candidate = source.parent / "嘉立创封装候选" / f"{ref}_母座.footprint.json"
    native_pads = json.loads(candidate.read_text(encoding="utf-8"))["pads"]
    pads_by_number = {pad["position"]: pad for pad in pad_map[ref]["pads"]}
    assert len(native_pads) == len(pads_by_number)
    for pad in native_pads:
        mapped = pads_by_number[pad["number"]]
        assert all(isclose(input_mil * .0254, position, abs_tol=1e-5) for input_mil, position in
                   zip((pad["x"], pad["y"]), mapped["footprint_xy_mm"]))
        slotted = pad["number"].startswith(spec.get("adjustable_row", "-"))
        hole_type, *mil_values = pad["hole"]
        assert hole_type == ("SLOT" if slotted else "ROUND")
        expected = spec["socket_slot_mm"] if slotted else [1.1]
        assert len(mil_values) == len(expected)
        assert all(isclose(input_mil * .0254, size, abs_tol=1e-5)
                   for input_mil, size in zip(mil_values, expected))
        assert pad["rotation"] == (90 if slotted else 0)
        assert pad["metallization"] and pad["layer"] == 12
        px, py = mapped["on_chassis_xy_mm"]
        # Circumscribe the copper pad and the top of each Ø9.2 mm printed
        # support to conservatively allow for pad or solder protrusion.
        pad_radius = hypot(*pad["shape"][1:3]) * .0254 / 2
        min_boss_to_pad = min(min_boss_to_pad, *(hypot(px-x, py-y) - 4.6 - pad_radius
                                               for x,y in layout["pcb_supports"]))
assert min_boss_to_pad > 0

stm32_body = layout["modules"]["STM32"]
stm32_shell = stm32_body | {"a": stm32_body["a"] + geometry["modules"]["M01"]["positive_x_shell_reserve"]}
assert in_board(stm32_shell)
assert all(not overlap(footprint(stm32_shell), footprint(other))
           for name, other in groups.items() if name != "STM32")
m01_to_debug = distance(footprint(stm32_body), footprint(groups["调试"]))
assert isclose(m01_to_debug, 2.83)

# Use the full DFPlayer width conservatively instead of assuming the TF
# opening is centered. The swept corridor runs from the module to the PCB edge.
dfplayer_body = layout["modules"]["DFPlayer"]
dfplayer_access = (layout["pcb"]["x"], dfplayer_body["y"],
                   dfplayer_body["x"], dfplayer_body["y"] + dfplayer_body["b"])
assert all(not overlap(dfplayer_access, footprint(other))
           for name, other in groups.items() if name != "DFPlayer")
for x, y in layout["pcb_supports"]:
    assert not overlap(dfplayer_access, (x-3.5, y-3.5, x+3.5, y+3.5))

upper_z = layout["upper_underside_z"]
highest_module = max(item["z"] + item["h"] for item in layout["modules"].values())
mechanical_stroke = 9  # Largest recorded protruding pin length. Real socket engagement must be measured.
nominal_room = round(upper_z - highest_module, 3)
nominal_room_after_stroke = round(nominal_room - mechanical_stroke, 3)
assert nominal_room_after_stroke > 0
echo_nominal = 5 * 20 / (12 + 20)
echo_max = 5.15 * (20 * 1.01) / ((12 * .99) + (20 * 1.01))
adc_nominal = 8.4 * 10 / (33 + 10)
base_min = (3.3 * .95 - .95) / (4700 * 1.05) - .95 / (100000 * .95)
sink_max = (3.3 * 1.05 - .3) / (1000 * .95)
assert echo_max < 3.25 and adc_nominal < 2 and sink_max / base_min < 10
result = {
    "status": "offline_review",
    "approved_layout_sha256": hashlib.sha256(approved_view.read_bytes()).hexdigest(),
    "electrical_input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "geometry_input_sha256": hashlib.sha256(geometry_source.read_bytes()).hexdigest(),
    "pad_map_sha256": hashlib.sha256(pad_map_source.read_bytes()).hexdigest(),
    "verified": {
        "module_bodies_in_board_and_pairwise_clear": len(layout["modules"]),
        "connectors_in_board_and_pairwise_clear": len(layout["connector_envelopes"]),
        "support_centers_clear_from_envelopes": len(layout["pcb_supports"]),
        "mounting_washer_diameter_checked_mm": 7,
        "updated_module_envelopes": list(geometry["modules"]),
        "nearest_updated_socket_pad_to_printed_boss_mm_conservative": round(min_boss_to_pad, 2),
        "stm32_shell_envelope_front_x_mm": round(footprint(stm32_shell)[2], 2),
        "stm32_body_to_debug_housing_gap_mm": round(m01_to_debug, 2),
        "dfplayer_static_clear_sweep_to_board_edge_mm": round(dfplayer_access[2] - dfplayer_access[0], 2),
        "electrical_net_count": len(circuit["nets"]),
        "nominal_height": {"highest_module_z_mm": highest_module, "upper_underside_z_mm": upper_z,
                           "static_clearance_mm": nominal_room, "study_extraction_stroke_mm": mechanical_stroke,
                           "clearance_remaining_after_stroke_mm": nominal_room_after_stroke},
        "electrical_resistor_and_protection_invariants": "passed",
        "electrical_calculation_only": {"echo_5v_nominal_v": echo_nominal, "echo_5p15v_1percent_max_v": round(echo_max, 3),
                                        "battery_adc_8p4v_nominal_v": round(adc_nominal, 3),
                                        "q2_base_min_corner_ma": round(base_min * 1000, 3),
                                        "q2_sink_assumed_corner_ma": round(sink_max * 1000, 3),
                                        "q2_forced_beta_corner": round(sink_max / base_min, 2)},
    },
    "not_covered": ["as-built pin positions, slot process and fit", "actual connector housings and cable bend radii",
                    "local upper-platform projections and assembly tooling", "as-built insertion or vibration testing",
                    "EasyEDA schematic and PCB content, routing, ERC/DRC, Gerber"],
}
(folder / "C1_数字复核.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps(result["verified"], ensure_ascii=False, indent=2))
