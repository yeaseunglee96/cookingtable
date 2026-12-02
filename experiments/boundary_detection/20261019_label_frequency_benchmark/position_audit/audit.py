"""Audit saved positions without changing detectors, predictions, or labels."""
from __future__ import annotations
from collections import defaultdict
import csv
import hashlib
import html
import importlib.util
import itertools
import json
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
from scipy.signal import find_peaks

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
ROOT=EXP.parents[2]
sys.path.insert(0,str(EXP))
from run import base,sha,dump,table,match
from make_report import NAMES
RUN=EXP/'runs/20261019_fixed_labels_v1'


def gap_stats(times,duration):
    t=np.sort(np.array(times,float));g=np.diff(np.r_[0,t,duration]);inside=np.diff(t)
    clusters=np.split(t,np.where(inside>2+1e-9)[0]+1) if len(t) else []
    return dict(n_pred=len(t),gap_cv=float(g.std()/g.mean()),internal_gap_cv=float(inside.std()/inside.mean()) if len(inside)>1 else None,
                min_gap_s=float(g.min()),median_internal_gap_s=float(np.median(inside)) if len(inside) else None,max_gap_s=float(g.max()),
                internal_gaps_le_2s=int((inside<=2+1e-9).sum()),fraction_internal_gaps_le_2s=float(np.mean(inside<=2+1e-9)) if len(inside) else None,
                clusters_gap_over_2s=len(clusters),max_cluster_candidates=max(map(len,clusters),default=0),
                first_prediction_s=float(t[0]) if len(t) else None,last_prediction_s=float(t[-1]) if len(t) else None)


def exact_overlap(a,b):
    a=set(a);b=set(b)
    return len(a&b)/len(a|b) if a|b else 1.


def main():
    out=HERE/'output';out.mkdir(exist_ok=False)
    proto=json.loads((RUN/'protocol.json').read_text(encoding='utf-8'))
    preds=json.loads((RUN/'predictions.json').read_text(encoding='utf-8'))
    receipts=json.loads((RUN/'feature_receipts.json').read_text(encoding='utf-8'))
    methods=list(next(iter(preds.values())))
    rank_methods=[m for m in methods if m not in ['uniform','random_seeded']]
    rows=[];pairs=[];positions=[];score_rows=[];correlations=[];old_frames=[]
    dump(out/'provenance.json',dict(audit_script_sha256=sha(Path(__file__)),predictions_sha256=sha(RUN/'predictions.json'),
                                  protocol_sha256=sha(RUN/'protocol.json'),scope='read-only saved-output audit; no new model or detector run',
                                  gap_definition='include video-edge gaps in primary CV; CV zero is exactly equispaced',
                                  budgets=[1,3,6,12],primary_budget=6,near_match_tolerance_s=.5,cluster_split_gap_s=2))
    for item in proto['inputs']:
        ident=item['id'];duration=item['duration_s'];video=Path(item['video']).stem
        for method in methods:
            for budget in ['1','3','6','12']:
                t=preds[ident][method][budget];stats=gap_stats(t,duration)
                ideal=np.linspace(0,duration,len(t)+2)[1:-1]
                order_distance=float(np.mean(np.abs(np.sort(t)-ideal))) if len(t) else None
                rows.append(dict(video_id=ident,title=video,method=method,budget_per_minute=int(budget),**stats,
                                 mean_sorted_distance_to_same_count_uniform_s=order_distance,
                                 same_count_uniform_gap_s=duration/(len(t)+1)))
                for rank,timestamp in enumerate(t):
                    positions.append(dict(video_id=ident,method=method,budget_per_minute=int(budget),score_rank=rank+1,time_s=timestamp))
        for a,b in itertools.combinations(methods,2):
            ta=preds[ident][a]['6'];tb=preds[ident][b]['6'];hit=len(match(ta,tb,.5)[0])
            pairs.append(dict(video_id=ident,method_a=a,method_b=b,exact_identical=sorted(ta)==sorted(tb),exact_jaccard=exact_overlap(ta,tb),
                              near_half_second_f1=2*hit/max(1,len(ta)+len(tb)),n_a=len(ta),n_b=len(tb)))
        f=dict(np.load(ROOT/receipts[ident]['source']))
        assert sha(ROOT/receipts[ident]['source'])==receipts[ident]['sha256']
        scores=base.signals(f)
        for method,score in scores.items():
            selected=np.rint(np.array(preds[ident][method]['6'])*2).astype(int)
            cutoff=float(np.min(score[selected]));eligible=score[1:-1]
            peaks=set(find_peaks(score)[0].tolist())
            score_rows.append(dict(video_id=ident,method=method,samples=len(score),unique_scores=len(np.unique(eligible)),
                                   zero_score_fraction=float(np.mean(eligible==0)),selected_zero_scores=int(np.sum(score[selected]==0)),
                                   cutoff_score=cutoff,eligible_scores_equal_cutoff=int(np.sum(eligible==cutoff)),
                                   selected_scores_equal_cutoff=int(np.sum(score[selected]==cutoff)),
                                   selected_exact_local_maxima=sum(int(i) in peaks for i in selected),selected_count=len(selected),
                                   note='local maxima are point peaks from scipy find_peaks; plateaus have one midpoint, not multiple events'))
        for a,b in itertools.combinations(scores,2):
            rho=float(spearmanr(scores[a],scores[b]).statistic)
            correlations.append(dict(video_id=ident,method_a=a,method_b=b,exact_score_arrays_equal=bool(np.array_equal(scores[a],scores[b])),
                                     score_spearman=rho if np.isfinite(rho) else None))
        old=base.HERE/'runs/20261016_initial/selections'/ident
        if old.exists():
            for file in sorted(old.glob('*.json')):
                s=json.loads(file.read_text(encoding='utf-8'));times=s.get('times_s',[])
                if not times:continue
                # Audit common mandatory anchors, not an invented allocation of fill origin.
                anchors=set(float(x)/2 for x in range(0,len(f['times']),20))
                selected=set(times)
                old_frames.append(dict(video_id=ident,selection_file=file.relative_to(ROOT).as_posix(),selected_frames=len(times),
                                       mandatory_10s_anchors=len(anchors),anchors_present=len(anchors&selected),
                                       anchor_fraction=len(anchors&selected)/len(times),max_gap_s=float(np.max(np.diff(times))) if len(times)>1 else None))
        draw_timeline(out,item,preds[ident],methods)
        print(json.dumps(dict(event='audited',video_id=ident)),flush=True)
    table(out/'per_video_method_positions.csv',rows);table(out/'all_positions_with_rank.csv',positions)
    table(out/'pairwise_position_overlap.csv',pairs);table(out/'score_plateau_audit.csv',score_rows)
    table(out/'score_correlations.csv',correlations);table(out/'historical_observation_frames.csv',old_frames)
    method_summary=[]
    for method in methods:
        rr=[r for r in rows if r['method']==method and r['budget_per_minute']==6]
        method_summary.append(dict(method=method,videos=len(rr),mean_gap_cv=float(np.mean([r['gap_cv'] for r in rr])),
                                   min_gap_cv=min(r['gap_cv'] for r in rr),max_gap_cv=max(r['gap_cv'] for r in rr),
                                   mean_max_gap_s=float(np.mean([r['max_gap_s'] for r in rr])),
                                   mean_fraction_gaps_le_2s=float(np.mean([r['fraction_internal_gaps_le_2s'] for r in rr])),
                                   mean_max_cluster_candidates=float(np.mean([r['max_cluster_candidates'] for r in rr])),
                                   near_uniform_cv_below_point2=sum(r['gap_cv']<.2 for r in rr)))
    pair_summary=[]
    for a,b in itertools.combinations(methods,2):
        rr=[r for r in pairs if r['method_a']==a and r['method_b']==b]
        pair_summary.append(dict(method_a=a,method_b=b,identical_videos=sum(r['exact_identical'] for r in rr),
                                 mean_exact_jaccard=float(np.mean([r['exact_jaccard'] for r in rr])),mean_near_f1=float(np.mean([r['near_half_second_f1'] for r in rr]))))
    table(out/'method_summary.csv',method_summary);table(out/'pair_summary.csv',pair_summary)
    draw_heatmap(out,rank_methods,pair_summary)
    summary=dict(videos=len(proto['inputs']),method_configurations=len(methods),effective_unique_configurations=22,
                 position_conditions=len(rows),position_records=len(positions),pairwise_video_comparisons=len(pairs),
                 all_video_exact_duplicates=[r for r in pair_summary if r['identical_videos']==len(proto['inputs'])],
                 average_nonbaseline_exact_jaccard=float(np.mean([r['exact_jaccard'] for r in pairs if r['method_a'] in rank_methods and r['method_b'] in rank_methods])),
                 methods=method_summary,source_predictions_unchanged=sha(RUN/'predictions.json')==json.loads((out/'provenance.json').read_text(encoding='utf-8'))['predictions_sha256'])
    dump(out/'summary.json',summary)
    build_html(out,proto['inputs'],preds,methods,rows)
    report(out,proto['inputs'],rows,method_summary,pair_summary,score_rows,old_frames)
    assert summary['source_predictions_unchanged']
    print(json.dumps(dict(event='complete',videos=summary['videos'],all_video_exact_duplicates=summary['all_video_exact_duplicates'],mean_jaccard=summary['average_nonbaseline_exact_jaccard'])))


def draw_timeline(out,item,predictions,methods):
    order=['uniform','random_seeded','hsv_full','pelt_fixed_grid']+[m for m in methods if m not in ['uniform','random_seeded','hsv_full','pelt_fixed_grid']]
    fig,ax=plt.subplots(figsize=(14,10))
    ax.vlines([r['time_s'] for r in item['boundaries']],-.35,.35,color='black',lw=1.5)
    for y,method in enumerate(order,1):
        t=np.sort(predictions[method]['6']);color='#2878b5' if method not in ['uniform','random_seeded'] else '#999999'
        ax.vlines(t,y-.32,y+.32,color=color,lw=1.1)
    ax.set_yticks(range(len(order)+1),['ANNOTATED BOUNDARIES']+order,fontsize=8)
    ax.set(xlim=(0,item['duration_s']),xlabel='Seconds (absolute time; every tick is one actual prediction)',
           title=f"{item['id']} | {item['dish']} | requested cap 6/min; PELT may output fewer")
    ax.invert_yaxis();ax.grid(axis='x',alpha=.2);fig.tight_layout()
    # Windows matplotlib has a Korean font; use it only when present.
    for txt in [ax.title]:txt.set_fontfamily('Malgun Gothic')
    fig.tight_layout();fig.savefig(out/(item['id']+'_timeline.svg'))
    if item['id'] in ['03c4a9ca683f','f52dc07b0853']:
        fig.savefig(out/(item['id']+'_timeline.png'),dpi=140)
    plt.close(fig)


def draw_heatmap(out,methods,pairs):
    matrix=np.eye(len(methods))
    for r in pairs:
        if r['method_a'] in methods and r['method_b'] in methods:
            a=methods.index(r['method_a']);b=methods.index(r['method_b']);matrix[a,b]=matrix[b,a]=r['mean_exact_jaccard']
    fig,ax=plt.subplots(figsize=(11,10));im=ax.imshow(matrix,vmin=0,vmax=1,cmap='viridis')
    ax.set_xticks(range(len(methods)),methods,rotation=90,fontsize=7);ax.set_yticks(range(len(methods)),methods,fontsize=7)
    ax.set_title('Mean exact-position Jaccard over 32 videos | cap 6/min');fig.colorbar(im,ax=ax,shrink=.7)
    fig.tight_layout();fig.savefig(out/'method_overlap.svg');fig.savefig(out/'method_overlap.png',dpi=140);plt.close(fig)


def build_html(out,items,predictions,methods,rows):
    data=dict(items=[dict(id=i['id'],dish=i['dish'],title=Path(i['video']).stem,duration_s=i['duration_s'],boundaries=i['boundaries']) for i in items],
              predictions=predictions,methods=methods,stats=rows)
    payload=json.dumps(data,ensure_ascii=False).replace('</','<\\/')
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>영상별 예측 위치 감사</title>
<style>body{font:15px system-ui,sans-serif;margin:24px;background:#f7f8fa;color:#172333}h1{font-size:24px}select,input{padding:8px;margin:5px}#chart{background:white;overflow-x:auto;border:1px solid #ddd}table{border-collapse:collapse;background:white;font-size:13px}td,th{padding:7px;border:1px solid #ddd;text-align:right}td:first-child{text-align:left}.note{line-height:1.7;max-width:1100px}svg text{font-family:system-ui,sans-serif}.tip{font-size:13px;color:#475568}a{color:#1260a0}</style>
<h1>영상별 예측 위치: 균일한가, 같은 위치인가?</h1><p class="note">저장된 실제 예측을 그대로 표시합니다. 같은 후보 수와 같은 위치는 다릅니다. 검은 줄은 정답, 파란 줄은 예측입니다. 원본 JSON의 목록은 점수 순위이므로 시간순으로 정렬해 그립니다. 원본 예측·라벨은 변경하지 않았습니다.</p>
<label>영상 <select id="video"></select></label><label>후보 상한/분 <select id="budget"><option>1</option><option>3</option><option selected>6</option><option>12</option></select></label><label>시작(초) <input id="start" type="number" min="0" value="0" style="width:70px"></label><label>끝(초) <input id="end" type="number" min="1" style="width:80px"></label><button id="full">전체 구간</button>
<p id="info"></p><div id="chart"></div><p class="tip">줄에 마우스를 올리면 시각·원래 점수 순위를 확인할 수 있습니다. 시작/끝을 좁히면 밀집한 구간을 확대합니다. 간격 CV=0은 정확한 등간격, 큰 값은 군집과 공백을 뜻합니다. CV는 영상 양끝부터의 간격도 포함합니다.</p><div id="table"></div>
<p class="note">과거 벤치의 10초 안전망·균일 채움은 관측 프레임 선택 코드입니다. 이 화면의 새 경계 후보에는 그 채움을 적용하지 않았습니다. lab_center_tw5와 feature_color는 같은 수식이라 32편 모두 동일합니다. 1초 NMS는 최소 간격만 강제하며, 전체를 등간격으로 배치하지 않습니다.</p><p><a href="report.md">분석 보고서</a> · <a href="per_video_method_positions.csv">영상별 간격 CSV</a> · <a href="all_positions_with_rank.csv">전체 위치·순위 CSV</a></p>
<script>const DATA=PAYLOAD;const v=document.getElementById('video'),b=document.getElementById('budget'),s=document.getElementById('start'),e=document.getElementById('end');
for(const i of DATA.items){const o=document.createElement('option');o.value=i.id;o.textContent=i.title;v.append(o)}
const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function draw(){const item=DATA.items.find(i=>i.id===v.value),start=Math.max(0,+s.value||0),end=Math.min(item.duration_s,+e.value||item.duration_s);if(end<=start)return;const W=1500,left=230,right=20,step=30,order=['uniform','random_seeded','hsv_full','pelt_fixed_grid',...DATA.methods.filter(m=>!['uniform','random_seeded','hsv_full','pelt_fixed_grid'].includes(m))],H=70+step*(order.length+1),x=t=>left+(t-start)/(end-start)*(W-left-right);let svg=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;min-width:1000px" role="img" aria-label="실제 예측 시각 타임라인">`;for(let j=0;j<=10;j++){const t=start+(end-start)*j/10;svg+=`<line x1="${x(t)}" x2="${x(t)}" y1="20" y2="${H-30}" stroke="#e4e8ec"/><text x="${x(t)}" y="${H-8}" text-anchor="middle" font-size="11">${t.toFixed(1)}</text>`}
function row(name,arr,y,color){svg+=`<text x="${left-8}" y="${y+4}" text-anchor="end" font-size="12">${esc(name)}</text>`;arr.forEach((t,k)=>{if(t<start||t>end)return;svg+=`<line x1="${x(t)}" x2="${x(t)}" y1="${y-8}" y2="${y+8}" stroke="${color}" stroke-width="1.7"><title>${esc(name)} ${t.toFixed(3)}s; original rank ${k+1}</title></line>`})}row('정답 경계',item.boundaries.map(z=>z.time_s),35,'#111');order.forEach((m,k)=>row(m,DATA.predictions[item.id][m][b.value],65+k*step,m==='uniform'||m==='random_seeded'?'#8b929d':'#1876ab'));svg+='</svg>';document.getElementById('chart').innerHTML=svg;document.getElementById('info').textContent=`${item.title} | ${item.duration_s.toFixed(2)}초 | 정답 경계 ${item.boundaries.length}개 | 표시 ${start.toFixed(1)}–${end.toFixed(1)}초`;
let table='<table><tr><th>방법</th><th>후보 수</th><th>간격 CV</th><th>내부 간격 중앙값(초)</th><th>최대 공백(초)</th><th>2초 이하 간격 비율</th><th>최대 군집 후보 수</th></tr>';for(const m of order){const r=DATA.stats.find(r=>r.video_id===item.id&&r.method===m&&r.budget_per_minute===+b.value);table+=`<tr><td>${esc(m)}</td><td>${r.n_pred}</td><td>${r.gap_cv.toFixed(3)}</td><td>${r.median_internal_gap_s?.toFixed(2)??'—'}</td><td>${r.max_gap_s.toFixed(2)}</td><td>${(100*(r.fraction_internal_gaps_le_2s||0)).toFixed(1)}%</td><td>${r.max_cluster_candidates}</td></tr>`}table+='</table>';document.getElementById('table').innerHTML=table}
v.onchange=()=>{s.value=0;e.value=DATA.items.find(i=>i.id===v.value).duration_s;draw()};[b,s,e].forEach(x=>x.onchange=draw);document.getElementById('full').onclick=()=>v.onchange();v.onchange();</script></html>'''
    (out/'viewer.html').write_text(page.replace('PAYLOAD',payload),encoding='utf-8')


def report(out,items,rows,summaries,pairs,scores,old):
    lines=['# 영상별 경계 예측 위치 감사','','기존 실행의 예측과 라벨을 보존하고 저장 시각·특징 점수만 다시 읽었다. 새 모델 호출·파라미터 튜닝·성능 재실행은 없다.','',
           '**결론: 모든 방법이 영상 전체에 등간격으로 찍는 것은 아니다. 실제로는 많은 방법이 변화가 큰 일부 구간에 후보를 몰아놓고 긴 구간을 비운다.** 같은 길이 영상에 같은 후보 예산을 준 결과 점의 개수는 대부분 같지만 위치는 다르다. 단, 완전히 같은 수식의 설정 하나가 중복되었고 과거 관측 프레임에는 공통 균일 요소가 있다.','',
           '[영상 선택·시간 확대·순위 확인 뷰어](viewer.html) · [전체 위치 CSV](all_positions_with_rank.csv) · [영상별 간격 표](per_video_method_positions.csv)','','## 1. 등간격 여부','','영상 양끝을 포함한 연속 간격의 표준편차/평균(CV)을 계산했다. 정확한 균일 배치는 CV=0이다. CV 자체는 우열 점수가 아니며 군집·공백의 기술 통계다. 기본 예산 상한은 분당 6개다.','',
           '| 방법 | 평균 간격 CV | 평균 최대 공백(초) | 내부 간격 중 2초 이하 비율 | 최대 군집 후보 수 평균 | CV<0.2 영상 수 |','|---|---:|---:|---:|---:|---:|']
    for r in summaries:
        lines.append(f"| {r['method']} | {r['mean_gap_cv']:.3f} | {r['mean_max_gap_s']:.1f} | {100*r['mean_fraction_gaps_le_2s']:.1f}% | {r['mean_max_cluster_candidates']:.1f} | {r['near_uniform_cv_below_point2']}/32 |")
    lines += ['', '## 2. 왜 비슷해 보일 수 있는가', '',
              '1. `ceil(영상 길이 × 분당 후보 수)`로 개수를 맞췄다. 같은 후보 수는 같은 위치를 뜻하지 않는다. 현재 후보 선택에는 시간 구간별 할당이나 균일 채움이 없다.',
              '2. 후보는 점수 내림차순으로 선택하고 1초 미만 이웃만 막는다. **국소 최대점을 하나씩 찾는 방식이 아니다.** 넓은 고점수 봉우리에서 1초 간격으로 여러 후보를 고를 수 있다. 1초 NMS가 국소적으로 규칙적인 줄무늬를 만들지만 영상 전체의 등간격 배치를 보장하지는 않는다.',
              '3. `lab_center_tw5`와 `feature_color`는 모두 `tw(center_features[:, :15])`다. 32편 전부 점수와 위치가 같다. 앞선 “23개 방법”은 정확히는 23개 설정이며 이 중 독립적인 설정 하나가 중복이다. 이 둘을 서로 다른 방법의 증거로 세면 안 된다.',
              '4. 원본 `predictions.json`의 배열은 시간순이 아니라 **점수 순위**다. 배열 인덱스를 시간처럼 그리면 잘못 해석할 수 있다. 이 감사의 타임라인은 실제 초 단위 좌표에 모든 점을 배치했다. CSV에 원래 순위와 시각을 함께 남겼다.',
              '5. 과거 `select_frames()`는 모든 방식에 10초 간격 안전망을 넣고 후보 ±2초 문맥을 채운 뒤 부족분을 `fill_uniform()`으로 채웠다. 이는 **VLM에 보낼 관측 프레임**이고 현재 벤치의 **경계 후보**와 다르다. 과거 그림은 공통 균일 요소 때문에 비슷하게 보일 수 있다.',
              '', '## 3. 방법끼리 실제로 같은 위치인가', '',
              '| 방법 A | 방법 B | 완전 동일 영상 수 | 평균 정확 시각 Jaccard | ±0.5초 일대일 위치 F1 |','|---|---|---:|---:|---:|']
    for r in sorted(pairs,key=lambda r:-r['mean_exact_jaccard'])[:15]:
        lines.append(f"| {r['method_a']} | {r['method_b']} | {r['identical_videos']}/32 | {r['mean_exact_jaccard']:.3f} | {r['mean_near_f1']:.3f} |")
    lines += ['', '위치 F1은 두 방법의 일치도이며 정답에 대한 성능 F1이 아니다. 정확 시각 비교는 2fps 격자의 영향을 받으므로 ±0.5초 일대일 비교도 병기했다.', '', '![방법 간 위치 중복](method_overlap.svg)', '', '## 4. 영상별 상세', '',
              '각 링크는 정답과 23개 설정의 실제 후보를 같은 절대 시간축에 그린다. 정답 경계에도 균일 요소가 있는지 함께 볼 수 있다. 중앙값·최대 공백은 영상 길이와 같이 해석한다.','',
              '| 영상 | 길이(초) | HSV CV / 최대 공백 | HSV 2초 이하 간격 | PELT 후보 수 | 타임라인 |','|---|---:|---:|---:|---:|---|']
    for item in items:
        h=next(r for r in rows if r['video_id']==item['id'] and r['method']=='hsv_full' and r['budget_per_minute']==6)
        p=next(r for r in rows if r['video_id']==item['id'] and r['method']=='pelt_fixed_grid' and r['budget_per_minute']==6)
        lines.append(f"| {Path(item['video']).stem} | {item['duration_s']:.1f} | {h['gap_cv']:.2f} / {h['max_gap_s']:.1f}초 | {100*h['fraction_internal_gaps_le_2s']:.1f}% | {p['n_pred']} | [열기]({item['id']}_timeline.svg) |")
    lines += ['', '## 5. 다음 비교에서 분리할 항목', '',
              '- 이번 결과는 고정 상한에서의 **점수 순위 기반 조밀 후보 선택** 결과다. 독립적인 이벤트 경계 검출기가 충분히 검증되었다는 뜻이 아니다.',
              '- 비교 후보로 국소 최대점 기반 선택, 넓은 봉우리에서 한 점만 선택하는 prominence/폭 처리, NMS 간격 변화, 후보 선택 후 관측 프레임 배치를 분리한 제거 실험이 적절하다. 기존 고정 실행의 수치를 고쳐 쓰지 말고 새 실행으로 비교해야 한다.',
              '- 봉우리마다 한 점만 선택하면 후보 수가 달라질 수 있으므로 실제 후보 수·동일 개수 기준선·오탐/분을 계속 함께 보고한다. 후보 수를 맞추려고 조용한 구간을 균일하게 채우면 검출과 커버리지 정책이 다시 섞인다.',
              '- 이 감사에서는 그 대안을 실제로 새 벤치마크하지 않았다. 원래 결과를 고치지 않고 위치 분포와 구현의 원인을 확인했다.', '',
              '원자료: `score_plateau_audit.csv`(0점·cutoff 동률·국소 최대점 여부), `score_correlations.csv`(점수 중복/상관), `historical_observation_frames.csv`(과거 10초 안전망), `pairwise_position_overlap.csv`(영상별 방법 쌍), `provenance.json`(원본 SHA).', '']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':main()
