# A1 固件：台架读卡及FLASH识别已验证，整机验收待完成

适用：2026-10-12 A1 PCB、STM32F103C8T6、外置 MCP23017。喇叭版启动标识 `A1-0.1.0-SPK`。

**C1 100 mm 杜邦版**在本目录执行 `python3 tools/test_host.py --c1` 和 `python3 tools/build_gcc.py --c1`，生成 `build/gcc-c1/SmartBin_C1.hex`。启动版本为 `C1-0.1.0-SPK`。默认 GCC 构建仍对应 A1。两种主板的外接接口和 MCP23017 输入上拉配置有差异。

**当前使用 DFPlayer 喇叭替代蜂鸣器。** 新固件在 `build/gcc/SmartBin_A1.hex`，配套 TF 卡目录为 `assets/mp3/`。旧版 `release/` 中的 HEX 不含这项更新。详见[安装与试听](SPEAKER.md)。

这份工程已实现账户、积分持久化、刷卡投放、盖板、运动、菜单、串口和传感器流程，提供可编译工程及烧录文件。编译和主机测试不等于实物33项验收通过。传感器极性、模块型号、供电、机构脉宽及速度必须按实物确认。

## macOS / Apple Silicon 开发入口（2026-11-12）

现已新增 **STM32CubeIDE + GNU Arm** 构建，保留原 Keil 工程和发布文件。
Mac 请按 [Mac 迁移与操作说明](MACOS_MIGRATION.md) 导入本目录的 `.project`，使用 `GCC` 配置。
GCC 输出在 `build/gcc/`，与原 `release/` 和 `build/keil/` 分开；无需 CubeMX 生成代码，也不改为 HAL。
下文 Keil 操作仍适用于 Windows，不能当作 Mac 的安装要求。

## 原 Windows 开发入口：Keil

本项目使用 **Keil µVision + Arm Compiler 6** 完成编辑、编译、下载和源码调试。STM32CubeMX、STM32CubeIDE、STM32CubeProgrammer 都不是当前工程的必装软件；早期手册中的 ST 工具路线不再作为本固件的操作入口。继续使用现有下载器，首次按实际型号选择 ST-LINK 或 J-Link 并安装相应驱动。

| 工具 | 本项目用途 |
|---|---|
| Keil µVision、Arm Compiler 6、STM32F1xx_DFP | 必需的软件开发环境，已有可用安装可直接复用 |
| 下载器驱动、USB串口驱动及串口终端 | 连接实物、执行 STATUS/RAW 和保存测量记录 |
| VS Code | 可选，用于编辑源码；也可在终端调用下方已有构建脚本，无需另建一套工程 |
| CubeMX / CubeIDE / CubeProgrammer | 当前流程不依赖，无需为本项目安装 |

VS Code 本身不包含 STM32 编译器和下载调试器。Arm 也提供 [Keil Studio for VS Code](https://mdk-packs.github.io/vscode-cmsis-solution-docs/installation.html)，但它采用 CMSIS solution 工程工作流；本次交付的是 µVision `.uvprojx` 工程，未配置 VS Code 原生断点调试。为了直接复用已经验证的工程，本项目的下载和调试入口统一使用 Keil。

## 打开与编译

1. 用已有 Keil 打开 `MDK/SmartBin_A1.uvprojx`。
2. 选择 **SmartBin_A1**，执行 **Rebuild**。实测环境：MDK 5.43、Arm Compiler 6.24、STM32F1xx_DFP 2.4.1。
3. HEX 位于 `build/keil/SmartBin_A1.hex`；AXF 可用于源码调试。
4. `release/` 提供命令行优化构建的 HEX、BIN、AXF、校验值和验证记录。HEX 已包含地址；BIN 起始地址为 `0x08000000`。
5. 调试器按实物选择 ST-LINK 或 J-Link、SWD；不要把核心 USB 接入已连接的整机。

保留整个固件目录结构，不要只复制 `.uvprojx`：工程仍引用 `firmware/legacy/SmartBin_F103/CMSIS/Device/` 中的设备头文件。若编译器或器件包未找到，在 Options for Target / Pack Installer 中选择已安装的兼容版本，再重新编译。

Keil的C/C++ Misc Controls已显式设置`-Oz`体积优化。2026-10-30加入博雅FLASH及高有效按键支持后重新编译为0错误、0警告，Code+RO+RW为29416字节，低于32KB；许可仍以本机正常激活的编译器为准。优化可能使部分局部变量不可观察、单步顺序与源代码不同；需要细查某个模块时可调整优化后重编译，并重新检查程序大小。

## Keil 下载与源码调试

本工程不附带与个人下载器绑定的 `.uvoptx`，首次连接按以下顺序设置。编译通过不代表已经连接或烧录实物。

1. 先按 [实验室清单](LAB_CHECKLIST.md) 完成供电检查。接线时断电，电机和舵机功率支路断开；SWDIO 接 PA13、SWCLK 接 PA14、GND 共地，有 NRST 则接 NRST。目标板按 A1 方案供电，下载器的参考电压与供电输出按实际型号区分。
2. 打开 **Options for Target → Debug**，选择实际的 **ST-Link Debugger** 或 **J-LINK / J-TRACE Cortex**；进入 Settings，选 **SWD**，初始时钟选择约 400 kHz 或更低的可用档位。
3. 在 **Utilities** 中选 **Use Debug Driver**。在 **Flash Download** 中确认适用于 STM32F103C8 的中容量算法 `STM32F10x Med-density Flash`（文件 `STM32F10x_128.FLM`）；实际工程链接范围仍为 `0x08000000` 起的 64KB。算法文件名中的128不代表可把C8工程按128KB使用。保留 Program 和 Verify。
4. 执行 **Rebuild**，确认无错误，再选 **Flash → Download**。使用当前工程生成的映像；由工程地址配置决定下载位置，无需另开 CubeProgrammer。
5. 先保持 DISARMED，用串口终端 115200、8N1 发送 `STATUS` 和 `RAW`，核对启动状态和输入。单独核心板未接齐外设时可能报告模块故障，不应通过使能执行器绕过。
6. 选 **Debug → Start/Stop Debug Session**，在 `main` 或目标模块设置断点，使用 Run、Step、Watch 观察。**设置断点前保持 DISARM 并断开动力支路**：CPU暂停时定时器可能继续输出，不能把暂停当作执行器停止。执行器联调以运行中的串口记录为主。
7. 下载后退出调试，重新上电检查程序能独立运行，再继续管理员初始化和各模块标定。连接失败先查供电、共地、SWD接线和驱动；必要时连接NRST并尝试 under reset，不先修改 Option Bytes。

该流程对应 [Arm 官方 ST-LINK 与 µVision 使用说明](https://www.keil.com/appnotes/files/apnt_286_v1.7.pdf)。本机已验证编译；实物连接、烧录和断点仍待用户持有硬件时验证。

## 可选命令行构建

也可以用 Python 3 执行：

```powershell
python tools/build.py --compiler D:\Keil5\ARM\ARMCLANG\bin
python tools/build_keil.py --keil D:\Keil5\UV4\UV4.exe
python tools/test.py
```

最后一条需要 Windows MSVC C 编译工具；本机路径写在脚本中，可按实际安装调整。脚本不下载或烧录任何设备。

**与旧手册的软件路线区别：**本次直接复用现有 ST 设备头文件和启动文件，使用 CMSIS 寄存器方式及 Keil 工程，没有生成 CubeMX `.ioc`，没有混用 HAL 和标准外设库。I²C 使用 PB6/PB7 开漏软件时序、每次时钟拉伸限时100 µs，常规事务拆成小块；不是硬件 I²C1 HAL 实现。应用层与硬件层分开，后续可移植，但不要把本工程当作 CubeMX 自动生成工程覆盖。

## 实验室首次调试

详细顺序见 [LAB_CHECKLIST.md](LAB_CHECKLIST.md)。两次实验室安排仍适用：第一次集中做断电检查、电源调节、逻辑模块电平核对；第二次做执行器标定和整机带载。硬件变更后复查对应部分。

上电始终 **DISARMED**：电机PWM=0、PB5低、舵机无脉冲。串口诊断可以使用，业务动作还需初始化账本、标定、解除故障并明确使能。

电脑串口：115200、8N1、无流控，命令大写，以换行结束。HC-05默认9600；持续运动时每100 ms发送完整 `MOVE` 命令，300 ms未收到有效运动命令会锁停。

```text
STATUS
RAW
HELP
```

`STATUS` 含故障位、供电、模块状态、存储状态、积分序号、桶满状态和主循环最大间隔。`RAW` 用于记录每个传感器触发/不触发时的原始电平。没有取得有效数据时，不应将显示的初值当实测。

## 首次管理员与权限

全新且全空白的外部FLASH显示 `STORE=1`。停车、同时按 MODE+BACK 三秒，初始化空账本；等待 `STORE=2`，刷管理员卡，再长按MODE或发送 `CONFIRM`。初始化采用事务写入；并非每次开机清空。

已有账本：在查询模式刷管理员卡，授权60秒；按键操作及管理请求续期。注册新卡需 `REGISTER` → 刷新卡 → `CONFIRM`。挂失、注销、恢复也需管理员和确认。

修改已有账户角色使用本地串口`ROLE <用户编号> USER`或`ROLE <用户编号> ADMIN`，要求有效管理员授权，再由`CONFIRM`或蓝色MODE长按提交。角色变更保留编号、UID、账户状态、积分、次数；禁止撤掉最后一位有效管理员。持久化采用新增`TX_ROLE=8`事务，角色在记录字节51，旧事务1～7的含义保持不变；写入type8后不应退回不能解析该事务的旧固件。主机测试覆盖权限拒绝、确认前不生效、重放、数据保留及角色写入中断。

2026-10-31通过真实蓝色钥匙扣管理员授权完成白卡降为普通用户，收到`OK COMMITTED`并导出复核：用户1白卡为普通用户，用户2蓝色钥匙扣为管理员，均有效，积分及次数仍为0；事务`SEQ=18/type=8`。后台OLED/MCP/MPU/RFID在线，执行器仍未使能；此结果不代表投放机构或整机验收通过。

2026-10-31用户要求刷卡信息也尽量占满OLED，刷卡页改为专用像素排版：顶部`USER <编号>`或`ADMIN <编号>`高21像素，积分、次数两行各高14像素，三行均自适应排入124像素宽度，底部保留账户状态或授权/错误提示。数字增加时按整行宽度压缩，保留完整内容；主机测试从真实OLED页/数据输出检查到`COUNT 4294967295`末位5仍完整可见，并检查返回日常页时无大字残留。刷卡页6秒返回、待确认保留、双开机页、账户角色和数据处理规则保持原逻辑。

随后按用户“所有显示都占满全屏”的要求，全部常规界面统一使用`display_panel`大字布局，取代上述刷卡页的专用排版。每个可见页面1～4行，按行数自动分配全屏高度，并在126像素宽度内完整呈现最多21个字符。5～8行内容均分为两页，避免最后一页只剩一行；日常参数、刷卡附加信息、排行及环境信息每3秒轮播，长消息每2秒翻页。菜单、登记及确认界面最多4行，目标、倒计时、`BLUE HOLD 1S`和`RED CANCEL`始终同屏；确认与授权的原时间限制不变。记录改为每屏一条，旋钮切换最近10条记录。字形共用原字库，保留负号、小数点、百分号、冒号和斜杠；像素测试覆盖完整21字符末位、分页及清屏。双开机大字页和账户数据不受此界面改动影响。

丢失管理员卡：本机 MODE+BACK 三秒后，在60秒内发送 `ADMIN_RECOVER` → 刷恢复卡 → `CONFIRM`。可恢复已有账户为管理员，也可在有空槽时创建新管理员；不清空普通用户积分。此为课设本机恢复入口，不是抗物理攻击的身份系统。UID识别也不提供防复制保证。

最后一位有效管理员不能被挂失或注销。64个历史账户槽位不回收，以保留用户ID与历史一致性；满容量时拒绝新增。

## 常用命令

| 命令 | 条件/含义 |
|---|---|
| `STATUS` / `CFG` / `RAW` | 查询核心状态、全部持久化配置/交互标志（含管理员剩余秒数、待确认状态、音量、照明模式、循迹进度、传感器关闭掩码 `SOFF`）及全部传感器原始电平 |
| `SENSOR 0..9 0\|1` | 运行时主动关闭(`0`)/开启(`1`)单个传感器（0=超声波, 1=F3对射, 2=DHT11, 3=光敏自动控灯, 4=靠近红外, 5=碰撞横杠, 6=前方避障, 7=MPU6050倾角, 8=RC522刷卡, 9=三路循迹）；重启自动恢复安全默认，急停 PB13 始终强制启用 |
| `VOLUME 0..100` | 直接持久化调节语音音量（0～100），免管理员授权，与本机旋钮音量菜单一致 |
| `USERS` / `EXPORT` | `USERS` 快速导出全部已注册账户（供排行榜与账户页秒刷）；`EXPORT` 导出全部账户与已提交日志 CSV（PC/蓝牙均支持） |
| `STOP` / `DISARM` | 停车锁存；DISARM另撤销执行器使能并关闭舵机脉冲 |
| `CLEAR` | 原因恢复后人工清锁；不会自动重新运动 |
| `ARM CONFIRM` | 仅电脑串口；电气检查完成后允许执行器测试；也可在本机菜单 ARM OUTPUTS 长按确认 |
| `BEEP 1` / `BEEP 2` | 喇叭版电脑串口单声或双声试听。保持未使能、空闲、有音量，两次命令间等上一声结束 |
| `MODE DEPOSIT` / `MODE QUERY` | 刷卡投放或只查询 |
| `MODE MANUAL` | 遥控模式，进入时不自动运动 |
| `MOVE F 25` / `MOVE B 25` / `MOVE L 20` / `MOVE R 20` | 前、后、左转、右转；不超过标定PWM上限，必须持续发送 |
| `LINE START 1` / `LINE START 2` | 从人工确认起点开始循迹，计到指定标记停车 |
| `MODE CONVENIENCE` | 独立靠近传感器开盖，不计积分 |
| `MODE MAINTENANCE` → `OPEN` | 管理员清桶模式，允许满桶时开盖；实际拆装前仍需断电 |
| `CLOSE` | 光束畅通、停止输入恢复后显式关盖；开盖/卡阻故障先检查，再CLEAR |
| `QUERY 2` | 查询用户2，不开盖、不改积分 |
| `REGISTER` → 刷卡 → `CONFIRM` | 管理员注册普通用户 |
| `SELECT 2` → `LOST 2` / `DELETE 2` / `RESTORE 2` → `CONFIRM` | 管理员管理账户；串口操作直接使用ID，SELECT用于菜单选择 |
| `REDEEM 5` / `REDEEM 10` → `CONFIRM` | 先在查询模式刷对应用户卡；余额足够才提交；重复确认不会重复扣分 |
| `EXPORT` | 仅电脑串口，导出账户和已提交日志；保存串口文本为CSV；日志为物理槽顺序，可按seq排序 |
| `CANCEL` / `STOP` | 取消待确认操作或导出；STOP同时停车 |
| `SERVO 1500`，之后每次增减不超过20 | 仅电脑串口、已ARM、拆连杆后的舵机标定；上电首次仅接受1500 µs |
| `SET CLOSE 1400` → `CONFIRM` | 管理员/本机设置窗口保存闭盖脉宽；数字只是格式例子 |
| `SET OPEN 1700` → `CONFIRM` | 保存实测开盖脉宽；不要直接套用示例值 |
| `SET FULL 65` / `SET CLEAR 85` → `CONFIRM` | 实测判满/清满距离，单位mm；默认值仅初始候选 |
| `SET PWM 25` → `CONFIRM` | 实测限速后的最大占空比；代码限制1～40%，不是速度闭环 |
| `SET ADC_SCALE 1000` → `CONFIRM` | 电池电压比例系数，千分比，800～1200；据万用表读数计算 |
| `SET ROLL_ZERO 0` / `SET PITCH_ZERO 0` → `CONFIRM` | 安装姿态偏置，单位0.1度；以平放读数标定 |
| `SET LIGHT_ON 2700` / `SET LIGHT_OFF 2000` → `CONFIRM` | 明暗阈值，按实际ADC极性设置 |
| `SET CALIBRATED 1` → `CONFIRM` | 确认电气输入、舵机、倾角、速度、桶满等已实测；该标志不是自动校准 |
| `SET MUTE 1` / `SET MUTE 0` → `CONFIRM` | 持久化静音/解除静音 |
| `CARD_READ` / `CARD_WRITE` | 管理员，专用MIFARE Classic 1K测试卡、默认Key A为六个FF；只访问块4 |

CARD_WRITE会把块4原数据输出为 `CARD_ORIGINAL`，写入SBIN测试数据并回读；先保存串口日志。块0及尾块7无写入入口。卡片实验与本地积分账本独立。

蓝牙（USART2 / HC-05，9600 bps）现已开放完整协议，涵盖状态/配置/传感器读取、模式切换、遥控与循迹、开关盖、照明、音量与提示音、用户查询/列表/CSV导出、解锁/锁定、参数标定、测试卡读写以及刷卡/投放/告警消息实时推送。原有所有安全联锁保持不变：上电默认 DISARMED；急停/碰撞/倾角/障碍/低电/300 ms 运动超时均强制停机；管理类与参数写入仍须先在本机刷有效管理员卡（60 s 授权）并在 30 s 内二次 `CONFIRM` 确认；兑换仍须匹配当前刷卡用户；两路 RX 溢出或非法字符立即锁停。配套 Android 蓝牙控制工程位于仓库 `android/`。

## 本机菜单

MODE短按切换菜单，MODE长按800 ms确认；旋钮转动选择、按下确认；BACK立即停并取消待确认操作。选择挂失/注销菜单时，旋钮选择用户ID。最近记录旋钮切换两页各5条；排行榜显示有效普通用户前5名，同分按ID升序。

提供投放、查询、遥控、1/2站循迹、便捷开盖、记录、排行、账户管理、兑换、维护、卡片实验、清锁、关盖、静音、ARM、DISARM和环境页。ARM每次重启后需重新确认，不持久保存。

## 需要根据实物修改的编译配置

编辑 `include/config.h` 后重新编译：

- 核心晶振要求8 MHz，系统72 MHz；更换晶振必须修改 `platform.c` 时钟配置，不能只改显示值。HSE失败锁住运动；时钟失效NMI撤输出。
- OLED默认SSD1306、地址0x3C；SH1106需设 `OLED_SH1106=1`，包含两列偏移及对应电荷泵初始化。尺寸为128×64。
- MPU6050默认0x68；AD0高时改为0x69，WHO_AM_I仍按0x68检查。
- 对射、障碍、闭盖、循迹、靠近、DFPlayer BUSY的有效电平；经NPN适配会反相。急停PB13、碰撞PB12固定高为故障，不能为绕开故障随意改成反向。
- 电机左右反向、编码器每格边沿数、光敏AO/DO模式。
- 默认 `BUZZER_USE_SPEAKER=1`。PB9 作为带偏置的输入，TIM4 蜂鸣输出关闭。只有恢复原独立蜂鸣器时才改为 0，并按模块核定 `BUZZER_PASSIVE` 与 `BUZZER_ACTIVE_LOW`。
- 外部FLASH明确允许Winbond JEDEC `EF4015/16/17/18`（W25Q16/32/64/128、3.3V系列），以及已核对资料并在台架读到的Boya BY25Q64ES `684017`（8MiB、2.7～3.6V）。其他ID只读身份，不擦写；不能将博雅所有型号一并放行。初始化失败时容量保持0，阻止后续读写接口误用。
- 独立看门狗入口已实现，`ENABLE_WATCHDOG=0` 是首轮台架默认；完成停止与任务时序测试后置1，再验证复位行为。禁止在中断中无条件喂狗。

## 存储格式与恢复

FLASH 0x000000、0x001000为双4KB快照；0x002000～0x011FFF为16扇区环形日志；0x012000保留TEST区域，本版业务不使用它。

每条事务64B，CRC-32/ISO-HDLC，提交字最后写。快照有效负载2304B，含64个32B账户槽、参数、序号、CRC和提交字。日志每扇区64B头＋63条事务。每256笔或回收需要时保存另一份快照，再允许擦掉被其覆盖的日志；任何NOR等待都分步返回主循环。

REGISTER、STATUS、DEPOSIT、REDEEM、BOOT沿用手册的字段顺序。CONFIG（type=5）将字节16～37作为22B参数载荷，不将这些字节误当余额或日期；CSV以CONFIG行标记。新增ADMIN_RECOVER（type=7）只改角色及状态、保持积分和次数。格式版本为1，不兼容其他程序私有账本。boot_id/uptime仅表示启动编号与运行时长，不是日期时间。

恢复检查双快照、CRC、提交标记、连续序号、完整UID及余额一致性。两个快照均无效且区域非全FF时进入CORRUPT，不自动格式化。序号接近32位上限拒绝新事务，需先导出维护。断电模拟已测试；真实供电坍塌、SPI干扰和芯片行为仍须实验验证。

## 功能与文件对应

| 功能 | 实现位置 |
|---|---|
| A1～A9：完整UID、账户/权限、积分、查询、掉电保存、卡块实验、记录排行、兑换 | `rfid.c`、`storage.c`、`console.c`、`app.c` |
| B1～B5/B8：开盖、经过检测、去重超时、便捷、满桶、维护 | `app.c`、`devices.c` |
| C1/C2/C3/C4/C6/C8/C9：移动、障碍、循迹、站点、遥控、倾角、碰撞 | `app.c`、`platform.c`、`devices.c` |
| D1～D8：界面、喇叭提示音、按键旋钮、停止、自检、电压、导出 | `console.c`、`devices.c`、`platform.c` |
| E1/E2/E4：温湿度、光控、语音 | `devices.c` |

已有功能清单仍称“33项”，原验收表保留原编号；本表按其列出的全部编号建立实现对应，不重新删改编号。

## 验证范围

实际运行了五组原生C测试，直接链接交付源码：账本掉电/日志回收、业务互锁/单次积分、RFID协议状态机、DHT及超声/MCP、真实NOR驱动的允许列表及初始化失败闭锁/容量页边界/写使能/BUSY超时。模拟外设不验证真实电压、波形、机械动作或未提供型号的兼容模块。

当前独立台架的两块VCC/OUT/GND机械按键模块均实测未按0V、按下3.29V、释放0V，因此`MODE_KEY_ACTIVE_HIGH`和`BACK_KEY_ACTIVE_HIGH`设为1；编码器SW仍为低有效。两路OUT各接10kΩ下拉，分别接MCP GPIOB5和GPIOB6。启动或MCP数据失效后必须先观察双键释放50ms，才接受后续双键3秒长按；上电已按住及未接OUT时的MCP上拉电平均不能直接授权初始化。应用测试新增独立进程验证启动按住、数据失效、单键长按、完整双键长按和单次初始化。该配置对应当前台架；恢复A1 PCB时应单独处理原低有效R34/R35上拉与这对高有效模块的适配，PCB部分目前仍暂停。

接入后实测两次独立短按的MCP GPIOB序列为`1F→3F→1F→5F→1F`：MODE只改变B5，BACK只改变B6，松开后两路均低。用户确认26排为蓝色MODE键，27排为红色BACK键。随后通过物理双键手势初始化账本，并经蓝色MODE长按确认，将白卡登记为用户1、管理员、有效状态，积分和次数均为0。一次全部USB断电重接后，导出仍包含该管理员记录，账本`STORE=2`，启动记录使`SEQ`由2增为3。

2026-10-30同次断电重接时用户报告OLED黑屏，后台程序仍响应STATUS；实读`dev.oled=0`、`MPU=0`，MCP/RFID/NOR正常。代码原先只初始化OLED/MPU一次，OLED通信失败后永久停刷，符合外设电源晚于核心启动的现象；具体电源上升过程未测量。现为OLED离线及停车时MPU初始化失败增加每秒一次的重试，OLED重试从第0页第0列重新发送完整初始化并保留显示缓冲，不复位MCP输出、不格式化账本；STATUS增加`OLED`字段。主机故障注入覆盖延迟供电及中途OLED数据失败后的恢复，实物重新断电验证须单独记录。

该启动重试版随后完成一次实际全部USB断电重接：用户确认OLED自动恢复文字，后台`OLED=1 MPU=1 MCP=1 RFID=1 STORE=2`。白卡重刷显示`ADMIN AUTH 60 SECONDS`；蓝色钥匙扣经物理按键确认后登记为用户2、普通用户、有效状态，积分及次数为0，导出已核对。用户1、2的实物卡标识保留在本地台架日志。

2026-10-30按用户要求调整OLED交互：每次启动在OLED就绪后全屏显示`SMART BIN`约2秒，然后显示日常参数。刷卡详情按用户编号、角色、积分、次数、状态分行显示，约6秒后回到日常界面；菜单空闲约8秒后返回。待刷卡、待确认、保存中及未结束的开盖/运动操作保持操作界面，确认超时或结束提示后再返回。普通消息按单词自动换行，每行上限21字符；UID和完整协议仍通过串口输出。长按蓝色键确认、红色键返回的含义保持不变。未标定电池数值和无效温湿度/距离显示占位符，避免把当前台架悬空ADC值当作真实电池电压。以上界面变更不改账户、授权、交易和执行器使能规则。

开机标题随后按用户要求放大：上行`SMART`占116×28像素，下行`BIN`占119×28像素；上下各留2像素、两行间留4像素，整体字形范围119×60像素。复用原字库按像素放大，不增加外部字体或阻塞延时。主机测试从实际OLED页地址/数据输出验证字形边界、行间留白以及进入日常界面后无大字残留；启动显示时间仍约2秒。

最新启动顺序按用户补充要求调整为：`SMART/BIN`大字页1秒，随后姓名/学号页1秒，再进入日常界面。姓名使用指定的三个16×16汉字点阵放大2倍，学号10位数字逐字放大，分别在屏幕上下两行显示，行间留4像素。字符内容与姓名点阵见源代码及本地验收记录，不将完整系统字体放入固件。

用户完整USB断电重接后确认两个开机页面和日常界面显示正常，后台OLED/MCP/MPU/RFID恢复在线。随后按用户明确要求，经物理双键授权、刷蓝色钥匙扣和蓝色MODE键确认，将用户2从普通用户升为管理员：`TX_ADMIN_RECOVER`、`SEQ=15`，导出已核对。编号、积分0和次数0保持，用户1白卡仍为管理员；当前两张已登记卡均为管理员，后续投放积分验收需另选一张普通用户卡。

台架在一次核心复位后出现SDA保持低、OLED/MCP/MPU均离线但OLED保留旧文字的现象。按[NXP UM10204第3.1.16节](https://www.nxp.com/docs/en/user-guide/UM10204.pdf)增加启动阶段的有界总线清理：SCL可释放且SDA仍低时发9个时钟并产生STOP。只在启动、执行器输出已禁用时执行，不在运行中自动复位MCP或改写账本；SCL持续低时仍返回通信失败，需要另查实物连接/供电。

实际运行了Arm Compiler命令行编译和Keil Rebuild；内存严格按64KB Flash、20KB SRAM链接，保留4KB栈，不使用动态分配。具体大小、散列和测试结果见 `release/validation.json`。命令行的旧汇编器会给出弃用提示；Keil重编译结果另记录，不能混为同一次构建。

2026-10-30已在用户的独立核心板台架上备份原Flash，烧录并校验天线初始化修复后的固件；配套白色M1/S50卡与蓝色钥匙扣的4字节UID均已实测读出。未登记卡显示`UNKNOWN CARD`。本次没有对实物卡执行写卡命令，也没有接电机模块；A1 PCB尚未完成断电验收或通电测试。最终仍需按仓库 `docs/ACCEPTANCE.md` 逐项验收。

本次修复：开启天线时改为读取`TxControlReg`后置位低两位，保留复位值中的`InvTx2RFOn`，避免直接写`0x03`清除TX2反相配置。依据[NXP MFRC522数据手册](https://www.nxp.com/docs/en/data-sheet/MFRC522.pdf)第9.3.2.5节、表61—62。RFID测试模型补入该寄存器的`0x80`复位值及天线配置条件，旧驱动在新增条件下不能读卡，修复后四组主机测试和Keil Rebuild均通过。

同日接入博雅BY25Q64ES模块，先用原驱动实读到JEDEC `684017`，再增加该确切ID的支持并重新烧录校验。更新后`NOR=684017`、`STORE=1`；`STORE=1`对应`STORE_FRESH`，表示账本区域尚未初始化。依据[博雅BY25Q64ES厂家手册](https://datasheet.lcsc.com/datasheet/pdf/7b9214627f849d5b4d4494882bf8f226.pdf)表8及标准SPI指令表。

随后已在实物FLASH的最后4KiB扇区`0x007FF000`完成可恢复读写测试：先保存原4096字节并核对主机/设备CRC，验证擦后全FF，写入16页各256字节的已知图案并逐字节回读。用户确认断开所有USB至少5秒并重新上电后，再次读出的全部4096字节与断电前相同。最后恢复原扇区并核对SHA-256一致，恢复正常A1固件且烧录校验通过；用户确认OLED文字恢复。测试未格式化账本，账本仍为`STORE_FRESH`。这只验证了该测试扇区及本次断电保持，不替代整机验收。

## 旋转编码器音量菜单（2026-11-01）

原版只有静音开关，初始化音量固定为5/30。本版在菜单末尾加入 `VOLUME`：

- 短按编码器进入，旋转每格调整一个显示单位，范围0～100；100为最大，0为静音。
- OLED用四行全屏面板显示当前数值、`PRESS SAVE` 和 `RED CANCEL`。DFPlayer实际0～30档按百分比映射，因此相邻显示值可能对应同一硬件音量。
- 旋转只预览，不写FLASH；短按保存后显示 `VOLUME n/100 SAVED`，并按保存音量播放 `mp3/0007.mp3`“音量已调整”。音量不变时仍提示，但不重复写FLASH；0档或全局静音时不播语音。
- 红色BACK取消并恢复原音量，30秒无操作也自动取消。普通用户可调节语音音量；运动、开盖、登记和其他待确认操作期间不进入该编辑页，既有管理员权限不变。
- 确认后的音量通过原有原子配置事务保存，重启恢复。旧配置未含音量字段时默认100；使用配置预留字节及扩展标记，不改变用户UID、角色、积分、次数或校准字段。新增64组音量事务掉电测试验证旧值/新值原子恢复。
- 模块上电后等待就绪，再发送音量命令，留出命令间隔后播放；配置重放和取消预览均会重新应用所需音量。提示音播放期间不被重复的台架故障语音抢断，原有安全停机及音频超时继续执行。
- 按用户要求，仅在操作时提示：待机故障不再每5秒重复播报，桶满及低电量也只显示状态；普通用户刷卡尝试投放而被桶满、低电或其他联锁拒绝时，分别播4、6或5号提示。音量保存播7号，正常投放与积分仍播2、3号。屏幕故障和所有停机联锁保持，不通过全局静音掩盖状态。

## DFPlayer 喇叭提示音

TF 卡根目录的 `mp3` 文件夹保留 `0001.mp3` 至 `0007.mp3` 七条语音，并加入 `0008.mp3` 刷卡单声和 `0009.mp3` 成功双声。文件在 `assets/mp3`，逐条校验值在 `assets/audio_manifest.json`。提示音和原语音共用音量、静音和播放队列。投放被拒时优先说明原因，音量保存仅播 7 号。碰撞及急停逻辑独立于音频播放。

A1 板用 PB10 经板载 R30 接 DFPlayer RX，保留已核对的 BUSY 分压。喇叭接 DFPlayer 的 SPK1、SPK2。断电拔下损坏的 J30 模块，保留 PB9 偏置。接线、烧录和试听步骤见[安装与试听](SPEAKER.md)。

本台架BUSY空闲实测3.45V，外围供电约3.28V，采用BUSY经20kΩ到GPA6、GPA6再经100kΩ到GND的外部分压；预期高电平约2.88V，低电平约0.05V。`AUDIO_BUSY_DIVIDER=1`时关闭GPA6内部上拉，避免上拉改变分压；若后续更换为其他经过验证的接口，必须同步配置，不能只改接线。本设置不改变端口方向、其他MCP输出或急停保护。
取值依据[Microchip MCP23017数据手册表1-1](https://ww1.microchip.com/downloads/en/DeviceDoc/20001952C.pdf)：GPIO高电平门限为0.8VDD，低电平上限为0.2VDD，输入工作范围不超过VDD；未将绝对最大额定值当作工作保证。

## 协议依据与第三方文件

- [ST RM0008](https://www.st.com/resource/en/reference_manual/cd00171190-stm32f101-103-105-107-stm32f100-series-armbased-32bit-mcus-stmicroelectronics.pdf)：寄存器、定时器和中断配置。
- [NXP MFRC522](https://www.nxp.com/docs/en/data-sheet/MFRC522.pdf)：读卡器寄存器、收发、认证。
- [Winbond W25Q32JV资料入口](https://www.winbond.com/hq/support/documentation/?__locale=en&category=%2F.categories%2Fresources%2Fdatasheet%2F&family=%2Fproduct%2Fcode-storage-flash-memory%2Fserial-nor-flash%2Findex.html&line=%2Fproduct%2Fcode-storage-flash-memory%2Findex.html&pno=W25Q32JV)：NOR命令与参数。
- [DFRobot DFPlayer说明](https://wiki.dfrobot.com.cn/_SKU_DFR0299_DFPlayer_Mini%E6%A8%A1%E5%9D%97)：串口帧和MP3目录编号。
- 设备头文件来自已有 `firmware/legacy/SmartBin_F103/CMSIS/Device`，版权保留。`src/startup.s`仅调整栈到4KB、堆到0。
- `vendor/CMSIS5_Core` 为本机已有CMSIS5头文件的所需子集，保留Arm Apache-2.0许可；原归档CMSIS6头文件不完整，不直接混用。应用和字模为本轮实现。

### Continuous ultrasonic bench ranging

HC-SR04 is triggered every 100 ms, including while moving or with the lid open. Distance remains live; echo timeout still invalidates missing readings. Full-bin classification stays restricted to stationary operation with the lid closed for at least 500 ms and five fresh valid samples; the existing five-hit hysteresis and maintenance-only clearing remain. Motion, deposit and lid safety interlocks are unchanged.
