# SmartBin C1 100 mm 底板安装图

本目录对应 100 × 100 mm 杜邦接口制板版。四个 PCB 安装孔中心距为 88 × 88 mm。装配指南中的打印盘名称沿用原 C1 100 mm 打印工程。

- [底板上面安装图](安装图/C1_100_底板上面安装图.png)
- [底板下面安装图](安装图/C1_100_底板下面安装图.png)
- [万向轮宽座安装爆炸图](安装图/C1_100_万向轮宽座安装爆炸图.png)
- [碰撞横杠装配图](安装图/C1_100_碰撞横杠装配图.png)
- [碰撞横杠导向座固定详图](安装图/C1_100_碰撞横杠导向座固定详图.png)
- [打印与装配说明](打印与装配说明.md)

图中颜色用于辨认零件。两张总图和爆炸图中的打印件取自同目录的最终 STEP。爆炸图中的螺栓、限压套、轮片和锁母按装配关系示意。板孔已同制板 Gerber 交叉核对，实际尺寸和承载仍需试装确认。[校验数据](安装图校验.json)

使用配有 CadQuery、VTK、NumPy 和 Pillow 的 macOS Python 环境，可以在本目录重新绘图。

```sh
python 安装图/render_base.py --source 源设计 --output /tmp/c1-100-installation
python 安装图/render_caster.py 源设计/C1_100_下平台及固定件.step --output /tmp/c1-100-installation/caster.png
```
