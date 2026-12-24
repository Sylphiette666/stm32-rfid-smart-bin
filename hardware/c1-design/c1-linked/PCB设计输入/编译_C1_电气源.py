"""Build the reproducible C1 electrical design input from the archived B1 baseline.

Motherboard-owned connectors use physical pin numbers. Purchased daughterboards
use named contacts until their matching physical mating faces are verified.
"""

from collections import defaultdict
from copy import deepcopy
import csv
import json
from pathlib import Path


root = Path(__file__).resolve().parent
b1_path = root.parents[1] / "stm32-rfid-smart-bin/hardware/current-low-cost/pcb-b/circuit.json"
b1 = json.loads(b1_path.read_text(encoding="utf-8"))
parts = {item["ref"]: item for item in deepcopy(b1["parts"]) if item["kind"] not in {"connector", "mounting_hole"}}

for ref in ("JP3", "JP4", "JP5", "JP6", "JP7", "JP8", "R13", "R14", "R37", "R51"):
    del parts[ref]
for part in parts.values():
    if part["kind"] == "resistor":
        part["footprint"] = "R_0805"
parts["R5"]["footprint"] = "R_1206"
parts["R5"]["notes"] = "220 Ω LED限流，选额定0.25 W以覆盖意外短接的耗散"
parts["C1"]["notes"] = "靠近 M04 驱动电源 VM，短回流到动力地。"
parts["C2"]["notes"] = "靠近 J5 舵机供电支路，实装核引脚间距和高度。"
parts["C3"]["notes"] = "靠近 M06 音频供电，给逻辑支路提供本地储能。"
parts["C4"]["notes"] = "M04 VM 电源支路的高频去耦。"
parts["C5"]["notes"] = "J5 舵机电源支路的高频去耦。"
parts["C6"]["notes"] = "M06 音频与逻辑供电支路的高频去耦。"


def pin(ref, number, net):
    assert str(number) in parts[ref]["pins"], (ref, number)
    parts[ref]["pins"][str(number)] = net


def add_part(ref, kind, value, pins, part_numbers=None, **metadata):
    assert ref not in parts, ref
    parts[ref] = {"ref": ref, "kind": kind, "value": value, "pins": dict(zip(map(str, range(1, len(pins)+1)), pins)),
                  "pin_names": dict(zip(map(str, range(1, len(pins)+1)), part_numbers or range(1,len(pins)+1))),
                  "dnp": False, **metadata}


def resistor(ref, value, side_a, side_b, dnp=False, note=""):
    add_part(ref, "resistor", value, (side_a, side_b), footprint="R_0805", notes=note)
    parts[ref]["dnp"] = dnp


# Direct 3.3 V DHT11 and buzzer, plus the verified high-active panel buttons.
parts["R29"]["dnp"] = False
parts["R29"]["notes"] = "裸 DHT11 默认单只 4.7k，实物若已有同轨上拉需复核"
for ref in ("R34", "R35"):
    pin(ref, 2, "GND")
    parts[ref]["notes"] = "高有效三针实物按钮的断线默认态"
parts["R36"]["notes"] = "已验证有源蜂鸣器 3.3V，高有效；PB9 复位低"
pin("U1", 8, None)
pin("U1", 9, "GND")
pin("U1", 10, "5V_BUS")
parts["U1"]["notes"] = "通道1/2用于舵机和TRIG；其余 /OE=5V、输入 GND、输出 NC"

add_part("Q4", "mosfet", "AO3400A", ("LED_GATE", "GND", "LED_NEG"), ("G", "S", "D"),
         footprint="SOT-23", evidence="https://www.aosmd.com/sites/default/files/res/datasheets/AO3400A.pdf#page=1")

# Keep the hardware NC1 clamp in the request domain, then receive in the driver
# domain. The three driver-facing signals are no longer driven by the MCU while
# the EXT-powered buffers are fully off. R23 remains on the actual STBY pin.
pin("R19", 1, "3V3_CORE")
pin("R21", 2, "STBY_PRE")
pin("Q2", 3, "STBY_PRE")
parts["R19"]["notes"] = "STBY 前级硬钳与 PB5 同 CORE 域"
parts["R21"]["notes"] = "限制 MCU 被硬钳时的电流"
parts["R23"]["notes"] = "实际驱动模块 STBY 的下拉；与 U9 接收隔离"
add_part("U9", "logic", "SN74LVC1G17DBVR", (None, "STBY_PRE", "GND", "STBY_OUT", "3V3_EXT"),
         ("NC", "A", "GND", "Y", "VCC"), footprint="SOT-23-5", evidence="https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf#page=3")
add_part("U10", "logic", "SN74LVC2G17DBVR", ("PA8", "GND", "PA11", "MOTOR_PWM_B", "3V3_EXT", "MOTOR_PWM_A"),
         ("1A", "GND", "2A", "2Y", "VCC", "1Y"), footprint="SOT-23-6",
         evidence="https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf#page=3")
for ref in ("C16", "C17"):
    add_part(ref, "capacitor", "100nF", ("3V3_EXT", "GND"), footprint="C_0805", notes="紧贴对应缓冲器供电脚")
for n, signal in enumerate(("PA8", "PA11"), start=59):
    resistor(f"R{n}", "10k", signal, "GND", note="上电复位期间保持 PWM 输入低")

# Give each digital buffer an explicit default. Each 5 V sensor's pull-up has
# its own low-leakage diode so external highs cannot feed the rail or other inputs.
inputs = [
    ("IR0_RAW", "3V3_EXT", "10k", "up", "循迹左，5V 台架高态 3.75–3.76V；偏置不向模块输出施加5V"),
    ("IR1_RAW", "3V3_EXT", "10k", "up", "循迹中，低有效；脱落不报检测到线"),
    ("IR2_RAW", "3V3_EXT", "10k", "up", "循迹右，低有效；脱落不报检测到线"),
    ("IR3_RAW", "3V3_EXT", "10k", "up", "靠近低有效；脱落不触发开盖"),
    ("IR4_RAW", "3V3_EXT", "10k", "down", "前避障低有效；默认下拉仅用于确认过的推挽输出，脱落进入停止。开集输出须重判"),
    ("IR5_RAW", "3V3_CORE", "100k", "down", "F3 白线台架默认低。实际输出及极性测清后选唯一偏置"),
    ("DF_BUSY_RAW", None, "100k", "down", "BUSY 经非反相缓冲；取消A1外部20k/100k，脱落默认忙"),
]
for i, (raw, rail, value, default, note) in enumerate(inputs):
    up = f"R{39 + 2*i}"
    down = f"R{52 + i}"
    if rail:
        bias = rail
        if i in (0,1,2,5):
            bias = f"INPUT_BIAS_{i}"
            add_part(f"D{(i+1) if i<3 else 4}", "diode", "BAS70,215", (rail, None, bias), ("A","NC","K"),
                     footprint="SOT-23", evidence="https://assets.nexperia.com/documents/data-sheet/BAS70.pdf#page=1")
            if i == 5:
                parts["D4"]["dnp"] = True
                parts["D4"]["notes"] = "仅当实测表明 F3 需外部上拉时，与 R49 成套装配"
        pin(up, 1, raw)
        pin(up, 2, bias)
        parts[up]["dnp"] = default != "up"
        parts[up]["notes"] = note + "。与 " + down + " 互斥"
    resistor(down, value, raw, "GND", dnp=default != "down", note=note + (f"。与 {up} 互斥" if rail else ""))

ports = []


def port(ref, title, pins, group, notes=""):
    ports.append({"ref": ref, "title": title, "group": group,
                  "pins": dict(zip(map(str, range(1, len(pins)+1)), pins)), "notes": notes})


port("J1", "受保护2S电池输入", ("VBAT_SW","GND"), "动力", "保险丝和总开关在电池侧")
port("J2", "主降压往返", ("VBAT_SW","GND","5V_BUS","GND"), "动力", "选额定电流并防错插的可拆端子")
port("J3", "左轮", ("MOTOR_A1","MOTOR_A2"), "动力")
port("J4", "右轮", ("MOTOR_B1","MOTOR_B2"), "动力")
port("J5", "SG90", ("GND","5V_BUS","SERVO_SIG_5V"), "动力", "以棕/红/橙色功能和实物插头重新核 1 脚")
port("J6", "急停双独立NC", ("VBAT_SW","ESTOP_NC1_RETURN","VBAT_SW","ESTOP_NC2_RETURN"), "独立防错", "接口含2S电池电压，与信号座使用不同规格")
port("J7", "调试串口", ("GND","PA9","PA10"), "调试", "外部端 RX 对板 TX，仅信号和地")
port("J8", "OLED", ("3V3_EXT","GND","I2C_SCL","I2C_SDA"), "面板")
port("J9", "RC522", ("3V3_EXT","GND","PA4","PA5","PA7","PA6","MCP_GPA4"), "面板")
port("J10", "编码器", ("3V3_EXT","GND","PB3","PB4","MCP_GPB4"), "面板")
port("J11", "MODE", ("3V3_EXT","GND","MCP_GPB5"), "面板")
port("J12", "BACK", ("3V3_EXT","GND","MCP_GPB6"), "面板")
port("J13", "喇叭", ("SPK_L6","SPK_L8"), "音频", "按 TF 面朝上、卡口朝下的左列物理 L6、L8 标注。BTL 两端均为驱动输出，不接地")
port("J14", "HC-SR04", ("5V_BUS","GND","US_TRIG_5V","US_ECHO_RAW"), "桶身")
port("J15", "DHT11", ("3V3_EXT","GND","PB11"), "桶身")
port("J16", "光敏", ("3V3_EXT","GND","PB0"), "桶身")
port("J17", "F3发射", ("5V_BUS","GND"), "桶身")
port("J18", "F3接收", ("5V_BUS","GND","IR5_RAW"), "桶身")
port("J19", "闭盖NO", ("PB14","GND"), "桶盖")
port("J20", "照明", ("LED_POS","LED_NEG"), "桶盖")
port("J21", "靠近", ("3V3_EXT","GND","IR3_RAW"), "桶身")
port("J22", "循迹", ("5V_BUS","GND","IR0_RAW","IR1_RAW","IR2_RAW"), "车底")
port("J23", "前避障", ("3V3_EXT","GND","IR4_RAW"), "车底")
port("J24", "碰撞双NC串联", ("PB12","GND"), "车底")

cpu_contacts = {i: d["net"] for i, d in b1["mcu_pin_map"].items()}
cpu_contacts.update({"5V": "5V_BUS", "GND": "GND", "3V3": "3V3_CORE"})
mcp_contacts = {f"GP{bank}{i}": f"MCP_GP{bank}{i}" for bank, count in (("A",7), ("B",7)) for i in range(count)}
mcp_contacts.update({"VDD": "3V3_EXT", "GND": "GND", "SDA": "I2C_SDA", "SCL": "I2C_SCL",
                     "RESET": "MCP_RESET_N", "A0": "GND", "A1": "GND", "A2": "GND"})
modules = {
    "M01": {"name": "STM32 核心板", "logical_contacts": cpu_contacts},
    "M02": {"name": "HW-839 MCP23017", "logical_contacts": mcp_contacts},
    "M03": {"name": "SPI Flash 原模块", "logical_contacts": {"VCC":"3V3_EXT","CS":"PA15","DO":"PA6","GND":"GND","CLK":"PA5","DI":"PA7"}},
    "M04": {"name": "TB6612 模块", "logical_contacts": {"VCC":"3V3_EXT","VM":"5V_BUS","GND":"GND",
             "AIN1":"MCP_GPA0","AIN2":"MCP_GPA1","BIN1":"MCP_GPA2","BIN2":"MCP_GPA3",
             "PWMA":"MOTOR_PWM_A","PWMB":"MOTOR_PWM_B","STBY":"STBY_OUT",
             "AO1":"MOTOR_A1","AO2":"MOTOR_A2","BO1":"MOTOR_B1","BO2":"MOTOR_B2"}},
    "M05": {"name": "3.3 V 外设稳压", "logical_contacts": {"IN":"5V_BUS","GND":"GND","OUT":"3V3_EXT"}},
    "M06": {"name": "DFPlayer Mini", "logical_contacts": {"VCC":"5V_BUS","GND":"GND","RX":"DF_RX","BUSY":"DF_BUSY_RAW","SPK_L6":"SPK_L6","SPK_L8":"SPK_L8"}},
    "M07": {"name": "HC-05", "logical_contacts": {"VCC":"5V_BUS","GND":"GND","RXD":"PA2","TXD":"PA3"}},
    "M08": {"name": "MPU6050", "logical_contacts": {"VCC":"3V3_EXT","GND":"GND","SDA":"I2C_SDA","SCL":"I2C_SCL","AD0":"GND"}},
    "M09": {"name": "有源蜂鸣器", "logical_contacts": {"VCC":"3V3_EXT","GND":"GND","BP":"PB9"}},
}

pad_states = defaultdict(list)
for item in [*parts.values(), *ports]:
    for key, net in item["pins"].items():
        if net is not None:
            pad_states[net].append(f"{item['ref']}.{key}")
for ref, module in modules.items():
    for key, net in module["logical_contacts"].items():
        pad_states[net].append(f"{ref}.{key}")

assert len(ports) == 24 and len(modules) == 9
assert pad_states["3V3_CORE"] != pad_states["3V3_EXT"]
assert all(len(nodes)>=2 for nodes in pad_states.values()), {name: nodes for name,nodes in pad_states.items() if len(nodes)<2}
assert all(ref in parts for ref in ["R1","R2","R6","R7","R21","R22","R23","R29","R30","R31","R32","R34","R35","R36"])

mechanical_origin = (18, 56)
support_centers = [(24,62),(168,62),(24,176),(168,176),(124,104),(88,133)]


def to_mil(x_mm, y_mm):
    return [round(x_mm/.0254, 4), round(y_mm/.0254, 4)]


circuit = {
    "revision":"C1",
    "status":"offline_design_input_not_for_fabrication",
    "source_baseline": b1_path.relative_to(root.parents[1]).as_posix(),
    "board": {"xy_mm":[156,126],"hole_diameter_candidate_mm":3.2,"mechanical_xy_origin":mechanical_origin,
              "motherboard_holes_mechanical_xy":support_centers,"bottom_z":17,"board_thickness_candidate_mm":1.6,
              "easyeda_geometry_input": {
                  "unit": "mil", "y_axis": "up", "origin": "lower-left of motherboard",
                  "outline_vertices": [to_mil(x,y) for x,y in ((0,0),(156,0),(156,126),(0,126),(0,0))],
                  "npth_centers": [to_mil(x-mechanical_origin[0],y-mechanical_origin[1]) for x,y in support_centers],
                  "npth_diameter": round(3.2/.0254, 4), "washer_keepout_diameter": round(7/.0254, 4),
              }},
    "parts": list(parts.values()), "ports": ports, "modules": modules, "nets":dict(sorted(pad_states.items())),
    "physical_pad_mapping": "见 C1_模块几何.json、C1_模块座与逐脚板网.json 及复核目录。逻辑名与物理焊盘编号独立。",
    "electronics_acceptance":[
        "空载检查BAT和5V区隔、CORE/EXT共地且两轴不并联",
        "确认主降压额定电流和回流，电机/舵机启动时抓最低电压及温升",
        "实际5V循迹输入高低与整机车底抗干扰",
        "DFPlayer MP3-TF-16P V3.0 供电目标5.0V，实负载下在模块VCC端确认不超过商品资料的5.2V",
        "实际TB板检查STBY硬上拉、NC1断开钳位、NC2反馈和供电时序，释放后软件不自启",
        "F3白线带/不带遮挡和输出类型复核",
        "由有权限的EDA插件完成原理图和PCB保存回读、网表对账、ERC/DRC及Gerber/钻孔复核",
    ],
}
(root / "C1_电气设计输入.json").write_text(json.dumps(circuit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
with (root / "C1_板边接口针序.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w=csv.writer(f)
    w.writerow(("位号","功能","针号","母板网名","分区","说明"))
    for item in ports:
        for number, net in item["pins"].items():
            w.writerow((item["ref"],item["title"],number,net,item["group"],item["notes"]))
print(f"Checked {len(parts)} onboard parts, {len(ports)} external connectors, {len(modules)} named module interfaces, {len(pad_states)} nets")
