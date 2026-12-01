# SG90 一体支架 PETG 正式版

正式打印工程为 [P2S_P03_SG90_INTEGRATED_PETG_FINAL.3mf](P2S_P03_SG90_INTEGRATED_PETG_FINAL.3mf)。使用 Bambu Lab P2S、0.4 mm 喷嘴及 Generic PETG，0.12 mm 层高、5 墙、40% Gyroid、3 mm 外沿、无支撑。原比例单件，打印朝向已保存。回读切片估算 8 小时 46 分钟、67.58 g。[切片检查](P2S_P03_SG90_INTEGRATED_PETG_FINAL.slice-check.json)

## 承力结构

- 主立柱改成工字形截面，前翼缘接入底脚，并加深斜撑。保留中间开口，CAD 实体体积 72.4 cm³，相比原 P03、P04、A01、A02 四个实体减少约 34.5%。
- 理想夹紧、同材料和同载荷的线性模型中，舵盘球心受 1 N 桶内外方向载荷的侧移由 1.62 mm 降至 0.43 mm。按 3.46 N 闭盖起升杆力，球心总位移约由 1.05 mm 降至 0.49 mm。模型使用 1.7 GPa 等效实体模量，未模拟螺丝滑移、层间或填充，也未做实体打印和承载试验。[刚度检查](stiffness-check.json)

## 装配

底脚直接装 P02 的两个原孔 (40,180) 与 (70,180)，孔距 30 mm，用两套 M3×16、平垫和螺母。沿桶内外方向可各调 2 mm。舵机白轴朝桶外，两个耳孔用 M2 机牙螺丝和小平垫、螺母。实际螺丝露牙、舵盘和球头叠层以实物为准。

舵机轴与合页轴平行且同高，水平轴距约 41.5 mm。调底脚，使舵盘和 L03 的两球心共面。闭盖杆向 L03 下斜约 11.2°。已在三个底脚位置、盖角 0～70° 按 2° 取样检查名义 CAD 间隙。[装配图](petg-installation.png) · [CAD 检查](cad-check.json)

装配坐标使用 [STEP](P03_SG90_INTEGRATED.step)，打印网格使用 [STL](P03_SG90_INTEGRATED_PRINT.stl)。`build.py` 使用 CadQuery 和 trimesh 重建模型，`check-stiffness.py` 使用 Gmsh、scikit-fem、NumPy 和 SciPy 复算两版刚度。Bambu Studio macOS CLI 可通过上一目录的 `package-p2s.py` 使用 `--material PETG` 重新打包。
