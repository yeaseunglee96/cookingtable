"""Exact GELU scientific plot, PNG and font-outlined SVG. Python + numpy/matplotlib."""
from pathlib import Path
import math, shutil, csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE=Path(__file__).resolve().parent
fonts=HERE/'fonts'
if not fonts.exists():
    shutil.copytree(HERE.parent/'20261021_tcn_kts/fonts',fonts)
for f in fonts.glob('*.ttf'):
    font_manager.fontManager.addfont(str(f))
plt.rcParams.update({'font.family':'Pretendard','font.size':16,'axes.unicode_minus':False,
                     'svg.fonttype':'path','axes.spines.top':False,'axes.spines.right':False})
blue,teal,ink,muted='#2858CD','#00867E','#15243B','#52627A'
phi=lambda a: np.array([.5*(1+math.erf(float(v)/math.sqrt(2))) for v in a])
x=np.linspace(-4,4,1601); p=phi(x); y=x*p
fig=plt.figure(figsize=(16,11.5),facecolor='#F5F7FC')
fig.text(.06,.949,'GELU는 입력값을 어떻게 바꾸나?',fontsize=31,weight='bold',color=ink)
fig.text(.06,.903,'GELU(x) = x × Φ(x)     |     Φ(x): 표준정규분포의 누적확률',fontsize=19,color=muted)

ax=fig.add_axes([.085,.415,.365,.39],facecolor='white')
ax.plot(x,p,color=teal,lw=3)
ax.set(xlim=(-4,4),ylim=(-.05,1.1),xlabel='입력 x',ylabel='곱해 주는 비율 Φ(x)')
ax.set_title('① 입력에 따라 0~1 사이 비율 결정',loc='left',fontsize=18,pad=17,weight='bold',color=ink)
ax.grid(alpha=.15)
for v,offset in [(-2,(-17,20)),(0,(-63,20)),(2,(9,-20))]:
    a=float(phi([v])[0]);ax.scatter([v],[a],color=teal,zorder=5)
    ax.annotate(f'Φ({v}) ≈ {a:.3f}',(v,a),xytext=offset,textcoords='offset points',fontsize=13,color=teal)

ax=fig.add_axes([.585,.415,.365,.39],facecolor='white')
ax.plot(x,x,color='#99A5B6',lw=1.7,ls=':',label='그대로 통과: y = x')
ax.plot(x,np.maximum(x,0),color='#D4A14A',lw=1.7,ls='--',label='ReLU: 음수는 0')
ax.plot(x,y,color=blue,lw=3,label='GELU: x × Φ(x)')
ax.set(xlim=(-4,4),ylim=(-.55,4.15),xlabel='입력 x',ylabel='변환된 출력 GELU(x)')
ax.set_title('② 입력 × 비율 = 부드러운 비선형 출력',loc='left',fontsize=18,pad=17,weight='bold',color=ink)
ax.axhline(0,color='#BAC3D0',lw=1);ax.grid(alpha=.15)
ax.legend(loc='upper left',fontsize=12,frameon=False)
ax.annotate('작은 음수가 남음\n항상 0 이상은 아님',xy=(-.8,-.1695),xytext=(-3.5,.8),fontsize=13,color=blue,
            arrowprops={'arrowstyle':'->','color':blue})
ax.annotate('큰 양수는 거의 그대로',xy=(2.5,2.4845),xytext=(-.1,1.65),fontsize=13,color=blue,
            arrowprops={'arrowstyle':'->','color':blue})

fig.text(.085,.345,'숫자로 따라가기',fontsize=19,weight='bold',color=ink)
ax=fig.add_axes([.075,.172,.88,.137]);ax.axis('off')
vals=[-2,-1,0,1,2]
rows=[['입력 x']+[str(v) for v in vals],['비율 Φ(x)']+[f'{v:.4f}' for v in phi(vals)],
      ['출력 x × Φ(x)']+[f'{v:.4f}' for v in np.array(vals)*phi(vals)]]
t=ax.table(cellText=rows,cellLoc='center',loc='center',colWidths=[.24]+[.152]*5)
t.auto_set_font_size(False);t.set_fontsize(17);t.scale(1,2)
for (r,c),cell in t.get_celld().items():
    cell.set_edgecolor('#E1E7F0');cell.set_facecolor('white' if c else '#E6EDF9')
    cell.get_text().set_color(blue if r==2 else ink)

fig.text(.085,.12,'TCN 내부: Conv 가중합 → GELU를 숫자마다 적용 → 다음 층 / 잔차 덧셈',fontsize=18,weight='bold',color=ink)
fig.text(.085,.077,'채널 수와 시점 수는 그대로 유지합니다. GELU 자체의 학습 파라미터는 없습니다.',fontsize=16,color=muted)
fig.text(.085,.034,'정확식 erf로 계산 · 임계값 판정/무작위 통과 아님 · Pretendard · 2026-10-21 · S15P31E109-118',fontsize=12,color=muted)
fig.savefig(HERE/'gelu_explained.png',dpi=160,facecolor=fig.get_facecolor())
fig.savefig(HERE/'gelu_explained.svg',facecolor=fig.get_facecolor())
from PIL import Image
im=Image.open(HERE/'gelu_explained.png');im.resize((1280,920)).save(HERE/'preview.png')
with (HERE/'gelu_values.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['x','Phi(x)','GELU(x)'])
    for v in vals:w.writerow([v,float(phi([v])[0]),float(v*phi([v])[0])])
print(HERE/'gelu_explained.png')
