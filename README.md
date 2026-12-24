# STM32 与 RFID 积分式智能移动垃圾桶

基于 STM32F103C8T6 的嵌入式课程设计，包含 RFID 刷卡积分、自动开盖、传感器监测、双电机循迹和 Android 蓝牙控制。仓库提供固件源码、PCB 与机械设计源文件、装配指南和调试记录。

## 从这里开始

| 需要的资料 | 入口 |
| --- | --- |
| C1 100 mm 杜邦版 | [PCB 工程、Gerber、接口针序及 P2S 打印件](hardware/c1-design/c1-100-dupont/README.md) |
| STM32 固件 | [C1 与 A1 的构建、烧录和测试](firmware/a1/README.md) |
| Android 蓝牙控制 | [应用说明与源码](android/README.md) · [APK](android/release/SmartBin_Control.apk) · [校验值](android/release/SHA256SUMS.txt) |
| 装配和验收 | [图解增强版 Word](docs/manual/STM32%E4%B8%8ERFID%E6%99%BA%E8%83%BD%E7%A7%BB%E5%8A%A8%E5%9E%83%E5%9C%BE%E6%A1%B6_%E9%80%90%E6%AD%A5%E7%BB%84%E8%A3%85%E4%B8%8E%E8%B0%83%E8%AF%95%E5%AE%9E%E6%96%BD%E6%89%8B%E5%86%8C_%E5%9B%BE%E8%A7%A3%E5%A2%9E%E5%BC%BA%E7%89%88.docx) · [330 步在线手册](docs/manual/ASSEMBLY.md) · [功能验收清单](docs/ACCEPTANCE.md) |
| 实车调试 | [C1 双电机与三路循迹记录](bench-records/physical/C1-%E7%94%B5%E6%9C%BA%E8%B0%83%E8%AF%95-20261223/C1-%E7%94%B5%E6%9C%BA%E4%B8%8E%E5%BE%AA%E8%BF%B9%E8%B0%83%E8%AF%95%E8%AE%B0%E5%BD%95.md) |

## 硬件版本

| 版本 | 对应设计 |
| --- | --- |
| C1 100 mm | [杜邦接口制板版](hardware/c1-design/c1-100-dupont/README.md)，对应 C1 固件配置 |
| C1 早期方案 | [98 mm 联动版及初版](hardware/c1-design/README.md) |
| B1 125 × 100 mm | [KiCad 工程、BOM、接口表和制造文件](hardware/current-low-cost/pcb-b/README.md) |
| A1 100 × 100 mm | [低成本裸 PCB、BOM、接口表和制造文件](hardware/current-low-cost/pcb-a/README.md)，对应 A1 固件配置 |

装配和烧录前，按 PCB 版本核对针位、线束和固件目标。实车记录覆盖双电机方向、运行中急停以及直线和圆线循迹。站点自动停靠与完整蓝牙遥控验收以对应版本的记录为准。

## 资料目录

| 目录 | 内容 |
| --- | --- |
| [firmware/](firmware/) 和 [android/](android/) | 固件、App 源码、测试和安装说明 |
| [hardware/](hardware/) | PCB、制造文件、机械源文件与打印工程 |
| [docs/](docs/) | 装配手册、接线图、功能规划和验收清单 |
| [outputs/](outputs/) | 独立烧录、接线和补打交付文件 |
| [archive/](archive/) 和 [hardware/archive/](hardware/archive/) | 旧版设计与参考文档 |

独立交付文件请核对名称中的硬件版本和随附校验值。第三方组件及资料见[许可说明](THIRD_PARTY.md)。
