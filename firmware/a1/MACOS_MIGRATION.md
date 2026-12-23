# Mac / Apple Silicon 迁移与操作说明

2026-11-12。对象：现有 SmartBin_A1、STM32F103C8T6、CMSIS 寄存器固件。
这是工具链迁移，未修改业务代码、引脚配置或板卡配置；A1/B1 接线适配仍需按当前硬件记录核对。

## 使用的软件

- STM32CubeIDE Apple Silicon 版。本机已有，内置 GNU Arm GCC 14.3.1、GDB、ST-LINK GDB Server 和 CubeProgrammer CLI。
- Python 3（本机已有）、make（本机 Apple Command Line Tools 已提供）。
- VS Code 仅作为可选编辑器；不要求 PlatformIO 或 CubeMX，也不生成 HAL 工程。
- 原 Windows/Keil 流程继续使用 `MDK/SmartBin_A1.uvprojx`；不删除原工程。

## 在 CubeIDE 中导入、编译

1. 打开 STM32CubeIDE，选择一个工作空间。
2. File → Import → General → Existing Projects into Workspace。
3. Select root directory 选择本文件所在的 `firmware/a1` 目录。
4. 选中 `SmartBin_A1_Mac`，**不要勾选 Copy projects into workspace**。工程仍依赖旁边的 `firmware/legacy` 设备头文件，复制单个 a1 目录会破坏相对路径。
5. Finish，选中项目，Project → Build Project。构建配置是 `GCC`，Makefile 调用 `tools/build_gcc.py`。
6. 控制台应显示成功，输出在 `build/gcc/`：
   - `SmartBin_A1.elf`：含源码调试符号的程序；
   - `SmartBin_A1.hex`：带地址的烧录文件；
   - `SmartBin_A1.bin`：裸映像，烧录起始地址为 `0x08000000`；
   - `SmartBin_A1.map`、`validation.json`、`build.log`：内存布局、散列与构建记录；
   - `compile_commands.json`：可用于 VS Code C/C++ 扩展的 compileCommands 配置。

这是一套外部 Makefile 工程，编译参数在 `tools/build_gcc.py`，不要在 CubeIDE 的自动生成工具设置里修改。
若 Finder 启动的 IDE 报找不到 python3，在项目 Properties → C/C++ Build → Environment 中为 PATH 添加实际 Python 的 bin 目录；本机 headless 构建已实际通过。

## 终端编译与测试

在完整仓库的 `firmware/a1` 目录运行：

```sh
make                  # GCC 编译，不访问硬件
make test             # Mac 原生 C 测试，不访问硬件
make clean            # 只删除 build/gcc，不删除 Keil/release
python3 tools/debug_tools.py check  # 只检查调试工具，不连接实物
```

也可以运行 `python3 tools/build_gcc.py` 和 `python3 tools/test.py`。
原 Windows/MSVC 测试分支保留；Mac/Linux 分支转到 `tools/test_host.py`。

脚本优先使用 `ARM_GCC_BIN` 或 PATH 中的 GNU Arm GCC，否则自动发现标准 `/Applications/STM32CubeIDE.app` 安装内的工具链。自定义安装可运行：

```sh
python3 tools/build_gcc.py --toolchain '/实际工具链路径/bin'
```

## ST-LINK 下载与源码调试

下面流程会连接并操作实物，本次迁移未执行这些步骤。模板用于 **ST-LINK/SWD**；若实际使用 J-Link，需另配对应 GDB Server。

1. 核对实物型号与供电，SWDIO 接 PA13、SWCLK 接 PA14、GND 共地，下载器参考电压按下载器要求接核心板 3.3V。首次以核心板台架调试为宜，电机保持安全状态。供电与外设接线遵循已有硬件说明。
2. 先完成 Build。在 `firmware/a1` 的终端运行：

   ```sh
   python3 tools/debug_tools.py server
   ```

   该命令使用 CubeIDE 内置 **arm64 ST-LINK GDB Server**，端口 61234、SWD 125 kHz，启用下载校验。终端保持运行。若提示找不到 ST-LINK，检查连接、数据线与下载器；服务器启动本身不下载固件。
3. CubeIDE 中右键 `SmartBin_A1_STLINK.launch` → Debug As → SmartBin_A1_STLINK；或 Run → Debug Configurations → GDB Hardware Debugging 选择该配置。
4. 模板会加载当前 `build/gcc/SmartBin_A1.elf` 的符号与程序、复位并停在 `main`。继续运行后可设置断点、看变量；`-Os` 优化可能导致某些变量被优化掉。
5. 结束调试后，在服务器终端 Ctrl+C。不要同时让另一个 IDE/烧录工具占用 ST-LINK。

GDB 包装器自动寻找当前 CubeIDE 的工具链，可通过 `ARM_GCC_BIN` 指定；模板不硬编码用户目录。
本机附带的 OpenOCD 文件实际为 x86_64，无法直接在当前环境启动，因此此流程使用已验证可启动的原生 ST-LINK Server。

若只需烧录，可用 CubeProgrammer 打开本次 GCC HEX，连接实际 ST-LINK 后下载并校验。原 `release/` 仍是原 Keil 产物，请勿混淆。

## 迁移内容及边界

- `GCC/startup_stm32f103xb.S`：保留原中断向量顺序，GNU 汇编格式，调用 SystemInit 后初始化 data/bss，再进入 C runtime/main，与原 Keil 初始化顺序一致。
- `GCC/STM32F103C8TX_FLASH.ld`：Flash 严格为 64 KiB，静态 RAM 区为 16 KiB，顶部 4 KiB 专门预留栈；链接时强制检查越界，不假定 C8 有 128 KiB。
- `GCC/no_heap.c`：禁止动态堆分配，延续原零堆策略；使用 newlib-nano，不启用浮点 printf 或半主机。
- `vendor/CMSIS5_Core/cmsis_gcc.h`：补齐 CMSIS_5 5.9.0 官方 GCC 适配头，保留 Apache-2.0 许可；来源 https://github.com/ARM-software/CMSIS_5/blob/5.9.0/CMSIS/Core/Include/cmsis_gcc.h 。
- 保留现有 OLED 固定宽度 snprintf 的截断行为；GCC 关闭 `format-truncation` 诊断，其余 `-Wall -Wextra -Werror` 保留。链接使用非可执行栈，避免工具链库缺少 GNU-stack 标记导致的警告。
- 原 Keil 启动文件、散装链接文件、构建脚本与 release 映像保持原样；迁移不代表 GCC 和 Keil 会生成相同二进制。

## 已完成的验证

- 本机 CubeIDE 的独立临时 workspace 实际 Import → Clean → Build，0 errors、0 warnings；未操作用户原 workspace。
- 原生 GCC 完整编译与 ELF/HEX/BIN 生成，Flash 39120 字节；静态 RAM 11968 字节，另预留 4096 字节栈，剩余 4416 字节静态区余量。
- 原有 5 组主机测试、15 个运行场景全部通过：storage、app（含按钮/UI/音量/语音）、rfid、sensors（含启动/界面/距离）、nor。
- 校验最终 BIN 中全部 59 个向量的顺序、初始栈指针、Thumb 地址及保留项；每次 GCC 构建都会重复此校验。
- GDB 可启动并解析 ELF 的 Reset_Handler、USART1_IRQHandler 和 main 符号；ST-LINK Server 7.14.0 可原生启动并显示版本。
- 没有连接或烧录硬件；上电、时钟、实际下载、断点、外设与整机功能仍需实物验证。构建通过及 host 测试不能替代这些验证。

机器验证摘要见 `GCC/migration-validation.json`；每次构建的最新数字以 `build/gcc/validation.json` 为准。

## 2026-11-12 核心板实测补充

以上“未连接实物”描述的是迁移初始验证阶段。随后用户接入 ST-LINK，在 SWD 125 kHz、Normal 模式识别到设备 ID 0x410、64 KiB Flash。
原片内 Flash 完整读取两次、65536 字节逐字节一致，备份保存在工作目录外层“实物备份/20261112-Mac首次烧录”。
GCC HEX 下载及设备校验通过；真实硬件断点命中 main 和 app_step，SystemCoreClock=72000000、clock_ok=true。
后续调试读取 ticks=25230，OLED/RFID/NOR/MCP/MPU 均未识别、STORE_OFFLINE；当前外设接线状态待用户确认，不能把这些离线值归因为已证实的软件缺陷。
已退出调试并释放下载器；未初始化外置 Flash，未主动测试执行器。该结果只验证核心板下载与启动，不代表外设/账本/整机验收通过。
调试服务器默认频率同步降为本次实际可用的 125 kHz；此前连接失败原因尚未确定。
