"""Measured report and synchronized local video review, Pretendard visuals."""
import argparse,csv,html,shutil,subprocess
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
import imageio_ffmpeg
from common import *
from experiment import load_items,decode,evaluate,iou_matrix
from scipy.optimize import linear_sum_assignment
NAMES={'gemma1_short':'Gemma 1fps · ±3초','gemma1_long':'Gemma 1fps · ±7초','spatial5_short':'공간·움직임+Gemma 5fps · ±1.4초','spatial5_long':'공간·움직임+Gemma 5fps · ±3초'}
def pct(x):return f'{100*x:.2f}%'
def bmatch(pred,ref,tol=1):
 a=np.asarray(pred);b=np.asarray(ref);n=0
 if len(a) and len(b):
  d=abs(a[:,None]-b[None,:]);r,c=linear_sum_assignment(np.where(d<=tol,-1-d*0.00001,0));n=int((d[r,c]<=tol).sum())
 return dict(tp=n,fp=len(a)-n,fn=len(b)-n,f1=2*n/max(1,len(a)+len(b)))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='events_v1');a=ap.parse_args();run=H/'runs'/a.run;cfg=read(H/'protocol.json');freeze=read(run/'selection_freeze.json');summary=read(run/'results_summary.json');selected=freeze['selected'];results=read(run/(selected+'_results.json'))
 font=GEMMA/'fonts/Pretendard-Regular.ttf';font_manager.fontManager.addfont(str(font));plt.rcParams.update({'font.family':font_manager.FontProperties(fname=font).get_name(),'axes.unicode_minus':False,'svg.fonttype':'path','font.size':11})
 figs=run/'figures';figs.mkdir(exist_ok=True);case=next(v for v in videos() if v['id'].startswith(CASE));cid=case['id'];ref=[e for e in events(case) if e['eligible'] and e['start_s']<265 and e['end_s']>240]
 oldrun=GEMMA/'runs/ai50_signals_v1';oldval=read(oldrun/'validation_results.json')['fusion7_context'];oldtest=read(oldrun/'test_results.json')['fusion7_context'];oldrow=next(r for r in oldval['per_clip'] if r['id']==cid);oldbounds=oldrow['predictions_s'];all_items={};scores={};decoded={}
 fig,axes=plt.subplots(5,1,figsize=(16,13),sharex=True,layout='constrained')
 for j,arm in enumerate(cfg['arms']):
  items=load_items(arm);i=next(i for i in items if i['id']==cid);all_items[arm]=items;z=np.load(run/(arm+'_all_eval_scores.npz'));p=z[cid];scores[arm]=p;t=i['t'];threshold=summary[arm]['selection_validation']['0.3']['threshold'];pred=decode(t,p,case['duration_s'],threshold);decoded[arm]=pred
  ax=axes[j];ax.plot(t,p[:,0],alpha=.55,label='투입 중 확률');ax.plot(t,np.sqrt(p[:,0]*p[:,1]),color='#2563eb',label='사건 중심 점수');ax.axhline(threshold,color='#b91c1c',ls=':',label=f'다른 검증15편 선택 임계값 {threshold:g}')
  for e in ref:ax.axvspan(e['start_s'],e['end_s'],color='#16a34a',alpha=.17)
  for k,e in enumerate(pred):
   if e['start_s']<265 and e['end_s']>240:ax.plot([e['start_s'],e['end_s']],[1.04,1.04],color='#dc2626',lw=4);ax.plot(e['center_s'],1.04,'v',color='#dc2626')
  ax.set(ylabel='확률',ylim=(-.03,1.1),title=NAMES[arm]+(' · 검증 선택' if arm==selected else ''));ax.legend(loc='upper right',ncol=3,fontsize=9);ax.grid(alpha=.15)
 ax=axes[4]
 for j,e in enumerate(ref):ax.broken_barh([(e['start_s'],e['end_s']-e['start_s'])],(.65,.25),facecolors='#16a34a');ax.text((e['start_s']+e['end_s'])/2,.94,f'{e["start_s"]:g}–{e["end_s"]:g}',ha='center',fontsize=9)
 for e in decoded[selected]:ax.broken_barh([(e['start_s'],e['end_s']-e['start_s'])],(.25,.25),facecolors='#dc2626')
 for b in oldbounds:ax.plot([b,b],[-.12,.08],color='#7c3aed',lw=2)
 ax.set(yticks=[0,.375,.775],yticklabels=['기존 경계','새 투입 구간','미검수 AI 참조'],ylim=(-.2,1.15),xlabel='클립 기준 시각 (초)');ax.grid(axis='x',alpha=.2)
 for ax in axes:ax.set_xlim(240,265)
 fig.suptitle('bcf4b4eacff3 · 반복 투입 실패 사례의 고정 설정 확인\n초록: AI 투입 참조 · 빨강: 예측 구간 · 대상 영상은 학습·모델/임계값 선택 제외',fontsize=16)
 fig.savefig(figs/'case_240_265.png',dpi=140);fig.savefig(figs/'case_240_265.svg');plt.close(fig)
 # Pair-level measurements from full-clip one-to-one matching, not a favorable local rematch.
 caserow=results['case']['0.3']['per_clip'][0];matches={m['reference_index']:m for m in caserow['matches']};case_table=[]
 for j,e in enumerate(caserow['references']):
  if not(e['start_s']<265 and e['end_s']>240):continue
  hit=matches.get(j);p=caserow['predictions'][hit['prediction_index']] if hit else None
  case_table.append(dict(reference_start_s=e['start_s'],reference_end_s=e['end_s'],label=e['label'],detected=bool(hit),prediction=p,tiou=hit['tiou'] if hit else None))
 dump(run/'case_240_265.json',dict(case_id=cid,selection_exclusion=True,selected=selected,threshold=freeze['threshold'],references=case_table,old_boundary_predictions=[x for x in oldbounds if 240<=x<=265],raw_new_event_predictions=[e for e in decoded[selected] if e['start_s']<265 and e['end_s']>240],note='AI-label agreement only; source/check boxes not modified; no independent human confirmation'))
 # Parallel addition to existing134 boundaries. No2s NMS between start/end of a new event.
 fusion={};boundary_rows=[]
 for split,oldreport in [('validation',oldval),('test',oldtest)]:
  ids={v['id']:v for v in videos() if v['split']==split};ss=np.load(run/(selected+'_all_eval_scores.npz'));items={i['id']:i for i in all_items[selected]}
  for row in oldreport['per_clip']:
   v=ids[row['id']];i=items[v['id']];pred=decode(i['t'],ss[v['id']],v['duration_s'],freeze['threshold']);new=[x for e in pred for x in [e['start_s'],e['end_s']]];new=[x for x in new if mask(np.array([x]),v)[0]];union=sorted(set(round(float(x),6) for x in row['predictions_s']+new));refb=v['boundary_times_s'];base=bmatch(row['predictions_s'],refb);combined=bmatch(union,refb);boundary_rows.append(dict(id=v['id'],split=split,base=base,parallel=combined,base_predictions=row['predictions_s'],added_predictions=new,union_predictions=union,reference=refb))
  totals={}
  for mode in ['base','parallel']:
   counts={k:sum(r[mode][k] for r in boundary_rows if r['split']==split) for k in ['tp','fp','fn']};counts['f1']=2*counts['tp']/max(1,2*counts['tp']+counts['fp']+counts['fn']);totals[mode]=counts
  fusion[split]=totals
 dump(run/'parallel_boundary_results.json',dict(summary=fusion,per_clip=boundary_rows,note='Event model selected on eventF1, not boundaryF1. Added pairs bypass old2secondNMS. Same closed unknown mask and±1s one-to-one comparison. Exposed development test.'))
 # Seekable short actual-video excerpt for the local HTML viewer.
 snippet=run/'case_235_270.mp4'
 if not snippet.exists():
  cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-nostdin','-ss','235','-i',str(OLD/case['media_path']),'-t','35','-an','-vf','scale=960:-2','-c:v','libx264','-preset','fast','-crf','23','-movflags','+faststart',str(snippet)]
  r=subprocess.run(cmd,capture_output=True);assert r.returncode==0,r.stderr.decode(errors='replace')
 shutil.copy(font,run/'Pretendard-Regular.ttf')
 hit=sum(x['detected'] for x in case_table);rows=[]
 for arm in cfg['arms']:
  s=summary[arm];rows.append(f'| {NAMES[arm]} | {pct(s["selection_validation"]["0.3"]["f1"])} | {pct(s["development_test"]["0.3"]["f1"])} | {s["case"]["0.3"]["tp"]}/{s["case"]["0.3"]["tp"]+s["case"]["0.3"]["fn"]} | {s["selection_validation"]["0.3"]["threshold"]:g} |')
 lines=['# AI50 투입 사건 TCN 실험',f'선택: **{NAMES[selected]}**, 임계값 **{freeze["threshold"]:g}**. 240–265초 투입 참조 **{len(case_table)}개 중 {hit}개**가 tIoU≥0.3으로 일대일 매칭됐다. 검출 여부와 구간은 아래 실측이며 성공을 가정하지 않는다.','', '[영상과 그래프 함께 보기](review.html) · [240–265초 그래프](figures/case_240_265.png) · [사례 수치](case_240_265.json)','', '| 모델 | 선택 검증15편 사건F1@0.3 | 개발test4편 사건F1@0.3 | 대상 전체 영상 TP/참조 | 임계값 |','|---|---:|---:|---:|---:|',*rows,'','## 250초 주변 사건','| AI 참조 | 종류 | 예측 | IoU≥0.3 검출 |','|---|---|---|---|']
 for e in case_table:
  p=e['prediction'];lines.append(f'| {e["reference_start_s"]:g}–{e["reference_end_s"]:g}초 | {e["label"]} | '+(f'{p["start_s"]:.2f}–{p["end_s"]:.2f}초' if p else '미매칭')+f' | {"예" if e["detected"] else "아니오"} |')
 lines+=['','## 기존 경계 검출과 병렬 결합','| 분할 | 기존 경계F1±1초 | 투입 구간 경계 추가 후 | TP/FP/FN 변화 |','|---|---:|---:|---|']
 for split,rr in fusion.items():
  b=rr['base'];u=rr['parallel'];lines.append(f'| {split} | {pct(b["f1"])} | {pct(u["f1"])} | {b["tp"]}/{b["fp"]}/{b["fn"]} → {u["tp"]}/{u["fp"]}/{u["fn"]} |')
 lines+=['','## 시간 범위와 구현','각 시점에서 국소 앞뒤 입력을 사용하지만 영상 전체를 훑는다. 5fps±1.4초는15개 관측,±3초는31개 관측이다.1fps±3초는7개,±7초는15개다. 영상 양끝은 zero padding. 비인과 모델이므로 실시간 적용에는 오른쪽 문맥만큼 지연이 필요하다. 실제 관측PTS 간격에 따른 범위 차이와 직전차분의 추가 과거시점도 존재한다.','', '5fps 입력은 고정 ImageNet MobileNet 공간2×2 풀링2304차원과3×3차분/RGB72차원, 기존 AI50 Gemma768+차이768의 이전시점 hold를 결합한다(3912차원). 손·숟가락 추적이나 그릇 관계를 직접 추출한 모델은 아니다. Gemma의1Hz 의미정보를5Hz로 새로 인코딩한 것도 아니다.','', '1×1 3912→32(또는 Gemma1536→32), GELU, residual kernel3/dilation 단계,1×1 32→4. 출력은 사건 중 확률·중심 확률·시작까지 거리·끝까지 거리다. 좌우거리는log1p 회귀로 학습.2seed 확률/거리 평균,중심 peak와구간IoU NMS0.3으로 복호하며 기존2초 경계NMS로 가까운 시작/끝을 삭제하지 않는다.','', '## 데이터·선택·한계','AI50 고정50원본65클립의30/16/4분할 유지. 과거32편 학습입력0, AI검수플래그 변경0. 라벨이 unreviewed AI이므로 본 점수는 사람/회사정답 정확도가 아니다. 영어 label 규칙으로 추출한 Adding/Pouring/Sprinkling/Seasoning/Squeezing juice/Cracking into 후보이며, 투입·붓기·일부이동이 포함된다. 1초 단위 AI 경계를5fps로 보간해도0.2초 정답정밀도가 생기지 않는다.','', '학습은45클립30원본뿐이다. 대상 영상은원본 단위 학습·정상화·체크포인트·임계값·아키텍처 선택 제외, 나머지검증15원본에서선택. 대상은이미노출된실패를계기로한개발사례이고test4도이전실험에서노출된개발확인이다. 별도블라인드성능을주장하지않는다.','', '기존 closed unknown 구간 보존. 사건시작·끝·중심이unknown인후보는사건매칭대상에서제외한다. 해당사건영역의중심학습은마스킹하고,그영역또는unknown에중심이있는예측은사건평가에서ignore한다. 따라서전체후보보다평가참조가적다. 삭제·검수완료처리가아니다.','', '모델8개×800업데이트. 체크포인트는100업데이트간격 검증loss, 임계값과아키텍처는검증15편microF1@tIoU0.3으로선택. 모든선택동결후개발test4추론. 시작·끝±1초와IoU0.5도별도기록한다. 결과를보고250초에맞춰임계값을변경하지않았다.','', '## 재현·산출물','같은134의runtime/Scripts/python.exe로 extract.py → experiment.py --run <새Run> → verify.py --run <새Run> → report.py --run <새Run>. 코드/프로토콜/가중치/특징/입력의SHA와실측시간은동일Run참고. source/에는실행소스를보존한다.','', '로컬미커밋·미공유산출물. 유료API호출0,Gitpush/merge없음. Jira S15P31E109-141/Parent1/Relates31. index.csv는타세션선점중이라등록대기기록을별도로보존한다.']
 (run/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 table=''.join('<tr><td>'+f'{e["reference_start_s"]:g}–{e["reference_end_s"]:g}'+'</td><td>'+html.escape(e['label'])+'</td><td>'+('검출' if e['detected'] else '미검출')+'</td><td>'+ (f'{e["prediction"]["start_s"]:.2f}–{e["prediction"]["end_s"]:.2f}' if e['prediction'] else '—')+'</td></tr>' for e in case_table)
 data=json.dumps(dict(ref=ref,pred=decoded[selected],old=oldbounds),ensure_ascii=False)
 page='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>AI50 반복 투입 사건 검증</title><style>@font-face{font-family:Pretendard;src:url(Pretendard-Regular.ttf)}*{box-sizing:border-box}body{font-family:Pretendard,sans-serif;max-width:1440px;margin:auto;padding:24px;background:#f1f5f9;color:#0f172a}h1{font-size:27px}section{background:white;padding:20px;margin:16px 0;border-radius:14px}video{width:100%;max-height:530px;background:#000}button{font:inherit;padding:8px 14px;margin:4px;border:1px solid #cbd5e1;border-radius:8px;background:white;cursor:pointer}img{width:100%}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:9px;text-align:left}.status{font-size:20px;min-height:65px;padding:12px;background:#eff6ff}.small{color:#475569}#cursor{color:#2563eb}</style><h1>bcf4b4eacff3 · 250초 주변 반복 투입 검증</h1><p>SELECTED · HIT / TOTAL개 매칭(tIoU≥0.3) · AI 미검수 참조와의 일치도</p><section><video id="v" controls src="case_235_270.mp4"></video><div><button onclick="jump(242)">242초</button><button onclick="jump(248)">248초</button><button onclick="jump(251)">251초</button><button onclick="jump(254)">254초</button><button onclick="jump(258)">258초</button><button onclick="v.playbackRate=.5">0.5배속</button><button onclick="v.playbackRate=1">1배속</button></div><div class="status" id="s"></div><p class="small">표시 시각은 원본 클립 기준. 이 발췌 영상은235초부터 시작합니다. 초록 AI 참조와 모델 예측은 각각 별도 표시합니다.</p></section><section><h2>사건별 결과</h2><table><tr><th>AI 참조(초)</th><th>종류</th><th>매칭</th><th>예측 구간(초)</th></tr>TABLE</table></section><section><h2>4가지 시간 범위의 실제 곡선</h2><img src="figures/case_240_265.png"><p>대상 영상은 학습·정상화·모델/임계값 선택에 포함하지 않았습니다. 임계값은 다른 검증15편에서 선택했습니다. 기존32편 사용0.</p><a href="report.md">전체 보고서</a> · <a href="case_240_265.json">사건별 수치</a> · <a href="verification.json">검증 기록</a></section><script>const d=DATA;const v=document.getElementById('v');function jump(t){v.currentTime=t-235;v.play()}function update(){let t=v.currentTime+235;let ref=d.ref.filter(x=>x.start_s<=t&&t<x.end_s).map(x=>x.label).join(', ');let pred=d.pred.filter(x=>x.start_s<=t&&t<x.end_s).map(x=>`${x.start_s.toFixed(2)}–${x.end_s.toFixed(2)}초`).join(', ');document.getElementById('s').textContent=`${t.toFixed(2)}초 | AI 참조: ${ref||'투입 참조 없음'} | 모델: ${pred||'투입 예측 없음'}`}v.addEventListener('timeupdate',update);v.addEventListener('loadedmetadata',()=>{v.currentTime=13;update()});update();</script></html>'''.replace('SELECTED',html.escape(NAMES[selected])).replace('HIT',str(hit)).replace('TOTAL',str(len(case_table))).replace('TABLE',table).replace('DATA',data)
 (run/'review.html').write_text(page,encoding='utf-8')
 dump(run/'report-receipt.json',dict(selected=selected,case_matched=hit,case_references=len(case_table),parallel_boundary=fusion,artifacts=['report.md','review.html','figures/case_240_265.png','case_235_270.mp4'],snippet_sha256=sha(snippet),font='Bundled Pretendard',review_status='Same-agent visual check, not human review'))
 print(json.dumps(dict(selected=selected,hit=hit,total=len(case_table),fusion=fusion),ensure_ascii=False))
if __name__=='__main__':main()
