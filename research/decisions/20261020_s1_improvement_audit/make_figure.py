"""Export an explanatory scientific figure and original-reference table from frozen diagnostics."""
from pathlib import Path
import json,hashlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
data=json.loads((HERE/'fixed_cap_diagnostics.json').read_text(encoding='utf-8'));s=data['summary']
font=ROOT.parent/'review-output/report-system-five-20261019/fonts/Pretendard-Regular.ttf'
font_manager.fontManager.addfont(str(font));plt.style.use('dark_background');plt.rcParams.update({'font.family':'Pretendard','axes.unicode_minus':False,'svg.fonttype':'path'})
fig,axes=plt.subplots(1,2,figsize=(14,5.8));fig.subplots_adjust(left=.07,right=.98,bottom=.16,top=.82,wspace=.23)
for method,label,color in [('small_fusion','소형 결합','#8ed5bd'),('large_fusion','큰 DINO 결합','#8db8fa'),('uniform_frames','균일 개별 프레임','#f2b56b')]:
 for ax,field in zip(axes,['A1','segment_observation']):
  ax.plot([10,20,40],[s[method][str(k)][field]*100 for k in [10,20,40]],marker='o',color=color,label=label)
axes[0].plot([10,20,40],[s['small_fusion'][str(k)]['oracle_A1']*100 for k in [10,20,40]],'--',marker='s',color='#b7bbc3',label='정답을 아는 A1 상한 · 실현 가능한 선택기 아님')
for ax,title in zip(axes,['경계 전후 관측 A1 · 총간격 1초','라벨 구간 최소 관측 R · 의미 판독 아님']):
 ax.set(title=title,xlabel='영상당 최종 이미지 상한 K',ylabel='영상별 관측률 평균 (%)',ylim=(0,103),xticks=[10,20,40]);ax.grid(alpha=.2);ax.legend(fontsize=8)
fig.suptitle('같은 적은 이미지라도 “경계 근처”와 “단계 내용”의 관측은 다르다',fontsize=17)
fig.text(.5,.045,'확장41편 · 고정 OOF 출력 탐색 진단 · 새 학습/API 0회 · 독립 최종 평가 아님',ha='center',fontsize=10)
fig.savefig(HERE/'diagnostic_summary.png',dpi=170);fig.savefig(HERE/'diagnostic_summary.svg');plt.close(fig)
lines=['# 진단 전체 요약 표','','확장41편은42개 개인 참조를 영상 안에서 평균한다. 공통32편은 기존32개 참조만 별도로 사용한다. 선택 프레임 집합은 동일하다.','','| 코호트 | 방법 | K | A1 | A3 | 구간 최소 관측 R | A1 정답 상한 |','|---|---|---:|---:|---:|---:|---:|']
for cohort,title in [(data['summary'],'확장41'),(data['common_32_original_references'],'공통32·기존참조')]:
 for m in ['uniform_frames','uniform_pairs','rbf_adapter','diff_tcn','vector_tcn','small_fusion','large_fusion']:
  for k in ['10','20','40']:
   r=cohort[m][k];lines.append(f'| {title} | {m} | {k} | {r["A1"]:.1%} | {r["A3"]:.1%} | {r["segment_observation"]:.1%} | {r["oracle_A1"]:.1%} |')
(HERE/'DIAGNOSTIC_TABLES.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
(HERE/'figure_receipt.json').write_text(json.dumps({'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'input_sha256':hashlib.sha256((HERE/'fixed_cap_diagnostics.json').read_bytes()).hexdigest(),'font_sha256':hashlib.sha256(font.read_bytes()).hexdigest(),'font':'Pretendard','status':'rendered'},indent=2),encoding='utf-8')
print('Figure and common32/expanded41 tables saved')

