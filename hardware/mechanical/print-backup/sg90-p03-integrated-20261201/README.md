# SG90 一体支架

一个打印件替代 P03 高支架、P04 托片、A01 底座和 A02 舵机座。直接固定到原 P02 上平台的两个 Ø3.4 mm 孔，孔位 (40,180)、(70,180)，中心距 30 mm。斜撑把舵机座的力传到两处螺丝座，顶部为开放式 U 形座，底脚避开原后立柱。CAD 实体体积约 51.0 cm³，相比原四件的约 110.6 cm³ 减少约 54%。

## 文件

- [P2S PETG 打印工程](P2S_P03_SG90_INTEGRATED_PETG_012.3mf)，单件原比例，Generic PETG、0.4 mm 喷嘴、0.12 mm 层高、5 墙、40% Gyroid、3 mm 外沿，关闭支撑。切片估算约 6 小时 13 分钟、46.43 g。[PETG 回读切片记录](P2S_P03_SG90_INTEGRATED_PETG_012.slice-check.json)
- [P2S PLA 打印工程](P2S_P03_SG90_INTEGRATED_PLA_012.3mf)，同一摆放，PLA 材料配置。切片估算约 6 小时 9 分钟、46.77 g。[PLA 回读切片记录](P2S_P03_SG90_INTEGRATED_PLA_012.slice-check.json)
- [打印 STL](P03_SG90_INTEGRATED_PRINT.stl)，外侧承力面已转到热床。装配坐标使用 [STEP](P03_SG90_INTEGRATED.step)。
- [CAD 核对](cad-check.json)记录硬件和连杆的数字验证。

## 对齐与安装

1. 先用两套 M3×16、平垫和螺母松装底脚。两条长孔沿桶内外方向留出 ±2 mm，供最后对齐两端球头。看实物确认螺母露牙和上、下侧空间。
2. SG90 用用户给出的壳体 23 × 12.3 mm、耳孔距 27.5 mm 建模。舵机壳体由桶外侧穿过 U 形座后朝桶内伸，白轴朝桶外。两侧用 M2 机牙螺钉、小外径平垫和螺母，长度按实物叠层选。CAD 沿用白轴相对壳体中心横向偏约 5.8 mm 的假设，装前核对实物。
3. 舵机轴和合页轴平行，闭盖时轴心同高，水平轴距名义 41.5 mm。移动支架使 **舵盘球心和 L03 球心处在同一个竖直运动面**，再紧固底脚。球头、舵盘、垫圈的轴向叠层以实物为准。
4. 舵盘有效臂约 20 mm，连杆两球心距约 50 mm。现有 L03 几何下，闭盖时舵臂朝桶前上方约 55.8°，连杆向 L03 下倾约 11.2°。先断电脱杆手合盖，空载定好舵盘后再断电挂杆，最后用实际开合位置定舵机行程。

CAD 对三个底脚偏移位置做了上半主体、螺丝通道和连杆包络核对，以 2° 间隔检查闭盖至开盖 70°。舵机实装、线束转动净隙和载荷仍需在打印件上验证。

## PETG 承载初核

取 45 g 活动件、重心在合页前约 81 mm，预计闭盖起升的静态杆力约 3.5 N，尚未计合页摩擦和启停冲击。采用理想夹紧的两个底脚、等效实心各向同性弹性模量 1.7 GPa，三组四面体网格的估算显示该杆力下舵盘球心总位移约 0.9～1.0 mm，桶内外位移约 0.4～0.6 mm。另施加 1 N 桶内外方向力时，侧向位移约 1.3～1.6 mm。该模型用来识别变形方向，实际 40% 填充、层间结合、底脚与平台的夹紧、循环寿命需实测。[PETG 弹性模量的参考量级](https://wiki.polymaker.com/polymaker-products/more-about-our-products/documents/technical-data-sheets/petg-pet/polymax-tm-petg)

首次装配检查 M2 耳孔附近的桥接底面、两颗 M3 底脚及杆端共面情况。脱杆手动开合，确认顺畅再做低速单次带盖开合，观察顶部是否向桶内外偏摆。

`python build.py` 使用 CadQuery 与 trimesh 生成 STEP、STL 和 CAD 核对记录。用 Bambu Studio macOS CLI 执行 `python3 package-p2s.py P03_SG90_INTEGRATED_PRINT.stl --material PETG --output /path/to/rebuilt.3mf` 可重新打包和回读 PETG 切片。
