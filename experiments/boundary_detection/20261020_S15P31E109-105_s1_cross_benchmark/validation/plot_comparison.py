"""Plot frozen cross-benchmark results using bundled Pretendard."""
from pathlib import Path
import csv
import shutil
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from fontTools.ttLib import TTFont

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
B=HERE.parent
font_source=ROOT/"experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/runs/20261020_paper5_diff5_v1/PretendardVariable.woff2"
ttf=HERE/"PretendardVariable.ttf"
font=TTFont(font_source);font.flavor=None;font.save(ttf)
shutil.copyfile(ROOT/"presentations/robotable_direction/assets/Pretendard-LICENSE.txt",HERE/"Pretendard-LICENSE.txt")
font_manager.fontManager.addfont(ttf)
family=font_manager.FontProperties(fname=ttf).get_name()
plt.rcParams.update({"font.family":family,"axes.unicode_minus":False,"font.size":11,
                     "svg.fonttype":"path","axes.spines.top":False,"axes.spines.right":False,
                     "axes.edgecolor":"#b8c3ce","xtick.color":"#526171","ytick.color":"#526171"})
with (B/"runs/20261020_cpu_cross_v1/summary.csv").open(encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
series=[
("egemma_kts_1fps","Gemma + KTS · 기준선","#4b637e","-"),
("mobile_fusion_tcn__native_observation_times","소형 결합 TCN · 현재 선택","#08715b","-"),
("mobile_fusion_tcn__center_adapter","소형 결합 TCN · 중심점 진단","#d9822b","--")]
fig,axes=plt.subplots(1,2,figsize=(11.8,5.1),sharey=True)
fig.patch.set_facecolor("#fbfcfe")
for ax,tolerance in zip(axes,[1.,5.]):
    ax.set_facecolor("#fbfcfe")
    for method,label,color,style in series:
        yy=[100*float(next(r["f1"] for r in rows if r["method"]==method and float(r["budget_per_min"])==rate and float(r["tolerance_s"])==tolerance)) for rate in [2,4,8]]
        ax.plot([2,4,8],yy,label=label,color=color,linestyle=style,lw=2.4,marker="o",markersize=6)
    ax.set_title("허용 오차 ±"+str(int(tolerance))+"초",loc="left",fontweight="bold",pad=12)
    ax.set_xticks([2,4,8]);ax.set_xlim(1.6,8.4);ax.set_ylim(0,65)
    ax.grid(axis="y",color="#e1e7ed",linewidth=.8)
    ax.set_xlabel("분당 경계 후보 수",labelpad=10)
axes[0].set_ylabel("경계 F1 (%)",labelpad=9)
fig.suptitle("S1 경계 후보 교차평가",x=.075,y=.96,ha="left",fontweight="bold",fontsize=20,color="#203347")
handles,labels=axes[0].get_legend_handles_labels()
fig.legend(handles,labels,loc="lower left",bbox_to_anchor=(.062,.10),ncol=3,frameon=False,fontsize=10)
fig.text(.075,.055,"32편 · 419경계 | 기존 그룹 OOF 출력 | 중심점 진단은 측정 전 고정 | 독립 최종 평가 아님",fontsize=10,color="#526171")
fig.subplots_adjust(left=.075,right=.975,bottom=.27,top=.81,wspace=.14)
fig.savefig(HERE/"f1_budget_comparison.png",dpi=180,facecolor=fig.get_facecolor())
fig.savefig(HERE/"f1_budget_comparison.svg",facecolor=fig.get_facecolor())
plt.close(fig)
print("Saved PNG/SVG with Pretendard; SVG glyphs converted to paths.")
