from pathlib import Path
import math
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as Patch,Arc
from shapely.geometry import Polygon
import numpy as np
ROOT=Path(__file__).resolve().parents[1]/'stable-20261031/tilt50'
# Draw a dimensioned side projection of one actual cradle station.
plt.rcParams['font.family']='Microsoft YaHei';plt.rcParams['axes.unicode_minus']=False
angle=math.radians(50);slope=1/math.tan(angle);offset=5*math.sin(angle)
surface=lambda z:offset+slope*z
outline=Polygon([(surface(0)+2,0),(181,0),(surface(205)+2,205)])
inner=outline.buffer(-4,join_style=2)
fig,ax=plt.subplots(figsize=(8.6,9))
xy=np.array(outline.exterior.coords);ax.fill(xy[:,0],xy[:,1],color='#e6a34f')
xy=np.array(inner.exterior.coords);ax.fill(xy[:,0],xy[:,1],color='white')
quad=[(0,5*math.cos(angle)),(offset,0),(280*math.cos(angle)+offset,280*math.sin(angle)),(280*math.cos(angle),280*math.sin(angle)+5*math.cos(angle))]
ax.add_patch(Patch(quad,fc='#4c85aa',ec='#22566e',lw=1))
ax.add_patch(plt.Rectangle((surface(0)+2,0),181-surface(0)-2,3.2,color='#c47b29'))
for z in range(0,201,20):
    p=[(surface(z)-.2,z),(surface(z)+2.2,z),(surface(z+3.6)+2.2,z+3.6),(surface(z+3.6)-.2,z+3.6)]
    ax.add_patch(Patch(p,fc='#bb7730',lw=0))
ax.plot([-4,195],[-.5,-.5],color='#617482',lw=2)
ax.annotate('',(surface(0)+2,-12),(181,-12),arrowprops={'arrowstyle':'<->','color':'#263e4a'})
ax.text(92,-20,'撑脚展开 175.2 mm',ha='center',fontsize=14)
ax.add_patch(Arc((offset,0),58,58,theta1=0,theta2=50,color='#263e4a'))
ax.text(40,13,'50°',fontsize=14)
ax.text(8,231,'整片底板：280×220×5 mm；打印高度约217.7 mm',fontsize=13)
ax.text(26,193,'三组框架沿220 mm方向分布',fontsize=13)
ax.text(75,65,'底座：12 mm宽、3.2 mm厚\n框架：4 mm宽、3.2 mm厚',fontsize=13,ha='center',linespacing=1.8)
ax.annotate('可拆连接点',xy=(surface(160)+1,160),xytext=(78,170),fontsize=12,arrowprops={'arrowstyle':'->'})
ax.set_xlim(-16,207);ax.set_ylim(-27,244);ax.set_aspect('equal');ax.axis('off');fig.tight_layout()
fig.savefig(ROOT/'preview/C_cradle_side.png',dpi=180);plt.close(fig)

