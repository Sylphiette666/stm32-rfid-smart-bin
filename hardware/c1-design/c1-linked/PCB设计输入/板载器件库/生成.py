"""Build typed EasyEDA library inputs from the C1 circuit and verified land patterns."""

import json
import math
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT = HERE.parent / "C1_电气设计输入.json"
WORKSPACE = HERE.parents[2]
B1 = Path("SmartBin_B1_PCB_设计与打板资料_20261103/SmartBin_B1/kicad/footprints")
V21 = Path("Hardware/SmartBin_KiCad_Release/delivery/KiCad10工程/footprints")

TI125 = "https://www.ti.com/lit/ds/symlink/sn74ahct125.pdf"
TI1G17 = "https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf"
TI2G17 = "https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf"
ONSEMI3904 = "https://www.onsemi.com/pdf/datasheet/2n3904-d.pdf"
AOS3400 = "https://www.aosmd.com/sites/default/files/res/datasheets/AO3400A.pdf"
NEXPERIA70 = "https://assets.nexperia.com/documents/data-sheet/BAS70.pdf"
PANASONIC_HP = "https://industrial.panasonic.com/cdbs/www-data/pdf/RDN0000/ast-ind-171281.pdf#page=20"
KICAD_R1206 = "https://gitlab.com/kicad/libraries/kicad-footprints/-/raw/9.0.0/Resistor_SMD.pretty/R_1206_3216Metric.kicad_mod"


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def mil(mm):
    return round(mm / 0.0254, 4)


def parse_kicad(text):
    stack = [[]]
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[^\s()"]+|[()]', text):
        if token == "(":
            child = []
            stack[-1].append(child)
            stack.append(child)
        elif token == ")":
            stack.pop()
        else:
            stack[-1].append(json.loads(token) if token.startswith('"') else token)
    assert len(stack) == 1 and len(stack[0]) == 1
    return stack[0][0]


def field(obj, key):
    return next(child[1:] for child in obj if isinstance(child, list) and child[0] == key)


def polyline(points, width, origin):
    x0, y0 = origin
    return [
        {"layer": 3, "startX": mil(x1 - x0), "startY": mil(y0 - y1),
         "endX": mil(x2 - x0), "endY": mil(y0 - y2), "width": mil(width)}
        for (x1, y1), (x2, y2) in zip(points, points[1:])
    ]


def arc_points(start, mid, end):
    ax, ay = start
    bx, by = mid
    cx, cy = end
    area2 = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ua, ub, uc = (x*x + y*y for x, y in (start, mid, end))
    ox = (ua*(by-cy) + ub*(cy-ay) + uc*(ay-by)) / area2
    oy = (ua*(cx-bx) + ub*(ax-cx) + uc*(bx-ax)) / area2
    a, b, c = (math.atan2(y - oy, x - ox) % math.tau for x, y in (start, mid, end))
    sweep = (c - a) % math.tau
    if (b - a) % math.tau > sweep:
        sweep -= math.tau
    radius = math.hypot(ax - ox, ay - oy)
    steps = max(5, int(abs(sweep) / (math.pi / 16)) + 1)
    return [(ox + radius * math.cos(a + sweep * i / steps),
             oy + radius * math.sin(a + sweep * i / steps)) for i in range(steps + 1)]


def draw_points(item):
    def at(tag):
        return tuple(map(float, field(item, tag)))
    if item[0] == "fp_line":
        return [at("start"), at("end")]
    if item[0] == "fp_rect":
        (x0, y0), (x1, y1) = at("start"), at("end")
        return [(x0,y0), (x1,y0), (x1,y1), (x0,y1), (x0,y0)]
    if item[0] == "fp_arc":
        return arc_points(at("start"), at("mid"), at("end"))
    assert item[0] == "fp_circle", item
    x, y = at("center")
    r = math.dist(at("center"), at("end"))
    return [(x + r*math.cos(i*math.tau/40), y + r*math.sin(i*math.tau/40))
            for i in range(41)]


def make_pad(number, x, y, w, h, shape, drill=None, rotation=0):
    pad = {"number": str(number), "layer": 12 if drill else 1, "x": mil(x), "y": mil(y),
           "shape": [shape, mil(w), mil(h)], "rotation": rotation}
    if shape == "RECT":
        pad["shape"].append(0)
    if drill:
        pad.update(hole=["ROUND", mil(drill)], metallization=True)
    return pad


FOOTPRINT_SOURCES = {
    "R0805": B1 / "Resistor_SMD.pretty/R_0805_2012Metric.kicad_mod",
    "C0805": B1 / "Capacitor_SMD.pretty/C_0805_2012Metric.kicad_mod",
    "C_DISC_P5": B1 / "Capacitor_THT.pretty/C_Disc_D5.0mm_W2.5mm_P5.00mm.kicad_mod",
    "CP_D12H_P5": B1 / "Capacitor_THT.pretty/CP_Radial_D12.5mm_P5.00mm.kicad_mod",
    "DIP14_SOCKET_P762": B1 / "Package_DIP.pretty/DIP-14_W7.62mm_Socket.kicad_mod",
    "TO92_WIDE_P254": B1 / "Package_TO_SOT_THT.pretty/TO-92_Inline_Wide.kicad_mod",
    "JP_1X2_P254": B1 / "Connector_PinHeader_2.54mm.pretty/PinHeader_1x02_P2.54mm_Vertical.kicad_mod",
    "SOT23_3": V21 / "Package_TO_SOT_SMD.pretty/SOT-23.kicad_mod",
}


def copy_footprint(path):
    items = parse_kicad((WORKSPACE / path).read_text(encoding="utf-8"))
    source_pads = [i for i in items if isinstance(i, list) and i[0] == "pad"]
    xs, ys = zip(*[tuple(map(float, field(p, "at")[:2])) for p in source_pads])
    ox, oy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    pads = []
    for entry in source_pads:
        _, number, technology, shape, *_ = entry
        assert technology in ("thru_hole", "smd")
        x, y, *rotation = map(float, field(entry, "at"))
        w, h = map(float, field(entry, "size"))
        drill = float(field(entry, "drill")[0]) if technology == "thru_hole" else None
        mapped = {"rect": "RECT", "roundrect": "RECT", "circle": "ELLIPSE", "oval": "OVAL"}[shape]
        pads.append(make_pad(number, x - ox, oy - y, w, h, mapped, drill, -(rotation or [0])[0]))
    lines, courtyard = [], []
    for item in items:
        if not isinstance(item, list) or item[0] not in {"fp_line", "fp_rect", "fp_circle", "fp_arc"}:
            continue
        layer = field(item, "layer")[0]
        if layer == "F.CrtYd":
            courtyard.extend((x-ox, oy-y) for x, y in draw_points(item))
        if layer == "F.SilkS":
            width = float(field(field(item, "stroke"), "width")[0])
            lines.extend(polyline(draw_points(item), max(width, 0.15), (ox, oy)))
    envelope = [min(i[0] for i in courtyard), min(i[1] for i in courtyard),
                max(i[0] for i in courtyard), max(i[1] for i in courtyard)]
    return {"pads": pads, "lines": lines}, envelope


def databook_sot23(pin_count):
    # TI DBV0005A / DBV0006A land patterns. Viewed from above, pin 1 is upper-left.
    sequence = [(1, -1.3, .95), (2, -1.3, 0), (3, -1.3, -.95), (4, 1.3, -.95)]
    if pin_count == 6:
        sequence.extend([(5, 1.3, 0), (6, 1.3, .95)])
    else:
        sequence.append((5, 1.3, .95))
    pads = [make_pad(n, x, y, 1.10, 0.60, "RECT") for n, x, y in sequence]
    lines = []
    for y in [-1.65, 1.65]:
        lines.extend(polyline([(-.50,y), (.50,y)], .15, (0,0)))
    lines.extend(polyline([(-1.85,-1.65), (-1.18,-1.65)], .15, (0,0)))
    return {"pads": pads, "lines": lines}, [-2.1,-1.8,2.1,1.8]


def resistor1206():
    pads = [make_pad(1, -1.4625, 0, 1.125, 1.75, "RECT"),
            make_pad(2, 1.4625, 0, 1.125, 1.75, "RECT")]
    lines = sum((polyline([(-.7,y),(.7,y)], .15, (0,0)) for y in [-.96,.96]), [])
    return {"pads": pads, "lines": lines}, [-2.28,-1.13,2.28,1.13]


def polarized_capacitor_silk():
    # Retain the B1 enclosure diameter and a readable positive terminal marker.
    # Replacing the legacy hatched fill removes hundreds of overlaid silk strokes.
    radius = 6.37
    outline = [(radius * math.cos(i * math.tau / 32), radius * math.sin(i * math.tau / 32))
               for i in range(33)]
    lines = polyline(outline, .15, (0,0))
    for segment in [[(-6.23,-4.1),(-5.57,-4.1)], [(-5.9,-4.43),(-5.9,-3.77)]]:
        lines.extend(polyline(segment, .15, (0,0)))
    return lines


def symbol(left, right, half_width):
    pitch = 20
    span = (max(len(left), len(right)) - 1) * pitch
    half_height = int(math.ceil((span/2 + 10)/5)*5)
    result = {"outline": [-half_width,half_height,half_width,half_height,
                          half_width,-half_height,-half_width,-half_height,-half_width,half_height], "pins": []}
    for identities, x, rotation in ((left, -half_width-20, 180), (right, half_width+20, 0)):
        highest = (len(identities)-1)*pitch/2
        for index, (number, name, pin_type) in enumerate(identities):
            result["pins"].append({"number": str(number), "name":name, "pinType":pin_type,
                                   "x":x, "y":highest-index*pitch, "length":20,
                                   "rotation":rotation, "shape":"None"})
    return result


P = "Passive"
I = "IN"
O = "OUT"
G = "Ground"
V = "Power"
N = "Undefined"
SYMBOLS = {
    "RESISTOR": symbol([(1,"1",P)], [(2,"2",P)], 20),
    "CAPACITOR": symbol([(1,"1",P)], [(2,"2",P)], 20),
    "CAPACITOR_POLAR": symbol([(1,"+",P)], [(2,"-",P)], 20),
    "JUMPER_2": symbol([(1,"1",P)], [(2,"2",P)], 20),
    "2N3904": symbol([(2,"B",I)], [(3,"C",P),(1,"E",P)], 25),
    "AO3400A": symbol([(1,"G",I)], [(3,"D",P),(2,"S",P)], 25),
    "BAS70": symbol([(1,"A",P),(2,"NC",N)], [(3,"K",P)], 25),
    "SN74LVC1G17": symbol([(2,"A",I),(5,"VCC",V),(3,"GND",G)], [(4,"Y",O),(1,"NC",N)], 35),
    "SN74LVC2G17": symbol([(1,"1A",I),(3,"2A",I),(5,"VCC",V),(2,"GND",G)], [(6,"1Y",O),(4,"2Y",O)], 35),
    "SN74AHCT125": symbol([(1,"1OE_N",I),(2,"1A",I),(4,"2OE_N",I),(5,"2A",I),(10,"3OE_N",I),
                            (9,"3A",I),(13,"4OE_N",I),(12,"4A",I)],
                           [(3,"1Y",O),(6,"2Y",O),(8,"3Y",O),(11,"4Y",O),(14,"VCC",V),(7,"GND",G)], 55),
}

ACTIVE = {
    "SN74AHCT125N": ("SN74AHCT125", "DIP14_SOCKET_P762", "Texas Instruments", TI125),
    "SN74LVC1G17DBVR": ("SN74LVC1G17", "TI_DBV5", "Texas Instruments", TI1G17),
    "SN74LVC2G17DBVR": ("SN74LVC2G17", "TI_DBV6", "Texas Instruments", TI2G17),
    "2N3904": ("2N3904", "TO92_WIDE_P254", "onsemi", ONSEMI3904),
    "AO3400A": ("AO3400A", "SOT23_3", "Alpha & Omega Semiconductor", AOS3400),
    "BAS70,215": ("BAS70", "SOT23_3", "Nexperia", NEXPERIA70),
}

EXPLICIT_GROUPS = {
    "Q4": "led",
    "U9": "estop", "C16": "estop",
    "U10": "motor", "C17": "motor", "R59": "motor", "R60": "motor",
}


def assignment(part):
    value = part["value"]
    kind = part["kind"]
    if value in ACTIVE:
        sym, fp, manufacturer, datasheet = ACTIVE[value]
        mpn = "2N3904BU" if value == "2N3904" else value
        return sym, fp, mpn, manufacturer, datasheet, {}
    if kind == "resistor":
        fp = {"R_0805": "R0805", "R_1206": "R1206"}[part["footprint"]]
        # A common 1% grade across equal values is interchangeable with the C1 5%-or-better entries.
        props = {"Tolerance": "1%", "Power Rating": "0.25W min"}
        return "RESISTOR", fp, None, None, PANASONIC_HP if fp == "R0805" else None, props
    if kind == "electrolytic":
        return "CAPACITOR_POLAR", "CP_D12H_P5", None, None, None, {"Voltage Rating": "16V min"}
    if kind == "capacitor":
        fp = "C_DISC_P5" if ":C_Disc_" in part["footprint"] else "C0805"
        props = {"Voltage Rating": "25V min", "Dielectric": "X7R or equal"}
        return "CAPACITOR", fp, None, None, None, props
    assert kind == "jumper"
    return "JUMPER_2", "JP_1X2_P254", None, None, None, {"Pitch": "2.54mm"}


def main():
    circuit = json.loads(INPUT.read_text(encoding="utf-8"))
    native_footprints, courtyards = {}, {}
    for key, source in FOOTPRINT_SOURCES.items():
        native_footprints[key], courtyards[key] = copy_footprint(source)
    native_footprints["CP_D12H_P5"]["lines"] = polarized_capacitor_silk()
    for key, geometry in {"TI_DBV5": databook_sot23(5), "TI_DBV6": databook_sot23(6),
                          "R1206": resistor1206()}.items():
        native_footprints[key], courtyards[key] = geometry
    footprint_files, symbol_files = {}, {}
    for key, obj in native_footprints.items():
        footprint_files[key] = key + ".footprint.json"
        write(HERE / footprint_files[key], obj)
    for key, obj in SYMBOLS.items():
        symbol_files[key] = key + ".symbol.json"
        write(HERE / symbol_files[key], obj)
    devices, instances = {}, []
    for p in circuit["parts"]:
        sym, fp, mpn, manufacturer, datasheet, props = assignment(p)
        key = re.sub(r"[^a-zA-Z0-9_]+", "_", f"{fp}_{p['value']}").strip("_")
        prefix = re.match(r"[A-Z]+", p["ref"])[0]
        record = {"name": f"C1_{key}", "symbol": sym, "footprint": fp,
                  "ref_prefix": prefix, "value": p["value"], "mpn": mpn,
                  "manufacturer": manufacturer, "datasheet": datasheet,
                  "properties": {"Value": p["value"], **props}}
        assert key not in devices or devices[key] == record, (key, p["ref"])
        devices[key] = record
        s_pins = {pin["number"] for pin in SYMBOLS[sym]["pins"]}
        f_pins = {pad["number"] for pad in native_footprints[fp]["pads"]}
        assert s_pins == f_pins == set(p["pins"]), p["ref"]
        for pin, net in p["pins"].items():
            if net is not None:
                assert f"{p['ref']}.{pin}" in circuit["nets"][net], (p["ref"], pin, net)
        group = p.get("group") or EXPLICIT_GROUPS.get(p["ref"]) or "input_buffers"
        instances.append({"ref":p["ref"],"device":key,"pins":p["pins"],"pin_names":p["pin_names"],
                          "dnp":p["dnp"],"group":group,"value":p["value"],
                          "original_ref":p.get("original_ref"),"source_footprint":p["footprint"],
                          "notes":p.get("notes"),"courtyard_mm":courtyards[fp]})
    assert len({p["ref"] for p in instances}) == len(instances) == 93
    write(HERE / "manifest.json", {
        "symbols": symbol_files,
        "footprints": footprint_files,
        "devices": devices,
        "instances": instances,
        "courtyards_mm": courtyards,
        "footprint_sources": {**{key: str(path) for key,path in FOOTPRINT_SOURCES.items()},
                              "TI_DBV5": TI1G17 + "#page=24", "TI_DBV6": TI2G17 + "#page=36",
                              "R1206": KICAD_R1206},
        "geometry_contract": "CAD mil for PCB and raw for schematic. All PCB origins are at the centre of the land pattern; Y points up.",
    })
    print(f"{len(instances)} parts, {len(devices)} devices, {len(native_footprints)} footprints, {len(SYMBOLS)} symbols")
    print("DNP:", ",".join(p["ref"] for p in instances if p["dnp"]))
    print("Instances by footprint:", dict(Counter(devices[p["device"]]["footprint"] for p in instances)))


if __name__ == "__main__":
    main()
