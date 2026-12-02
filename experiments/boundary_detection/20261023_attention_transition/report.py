"""Standalone report and scientific plots from completed numeric results."""
import argparse
import csv
import html
import json
import pathlib
import sys
import zipfile
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
from extract import DATA,H,clip_frames,native_frames

def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();out=H/'runs'/a.run
    result=read(out/'results.json');freeze=read(out/'selection_freeze.json');ds=read(DATA/'data/dataset.json')
    images=out/'figures';images.mkdir(exist_ok=True)
    rows=result['rows'];flat=[]
    for r in rows:
        f=dict(encoder=r['encoder'],representation=r['representation'],method=r['method'])
        for split in ['validation','development_test']:
            for tolerance in ['1','3']:
                for metric in ['precision','recall','f1','tp','fp','fn']:f[f'{split}_{tolerance}s_{metric}']=r[split][tolerance][metric]
        flat.append(f)
    with (out/'results.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(flat[0]));writer.writeheader();writer.writerows(flat)
    # Display each representation's validation-selected method, not test winner.
    summary=[]
    for encoder in ['gemma','internvideo']:
        for rep in ['embedding','attention_graph','attention_structure','embedding_attention']:
            candidates=[r for r in rows if r['encoder']==encoder and r['representation']==rep and r['method']!='difference_control']
            best=sorted(candidates,key=lambda r:(-r['validation']['1']['f1'],r['validation']['1']['fp'],r['method']))[0]
            summary.append(best)
    fig,ax=plt.subplots(figsize=(11,5.5))
    labels=[r['encoder']+' / '+r['representation'] for r in summary];x=np.arange(len(summary));w=.38
    ax.bar(x-w/2,[r['validation']['1']['f1']*100 for r in summary],w,label='Validation-selected method: validation')
    ax.bar(x+w/2,[r['development_test']['1']['f1']*100 for r in summary],w,label='Same method: development test')
    ax.set_xticks(x,labels,rotation=32,ha='right');ax.set_ylabel('Boundary F1 (+/-1s), %');ax.set_ylim(0,100);ax.legend(fontsize=8)
    ax.set_title('Agreement with unreviewed AI references; previously exposed development set')
    fig.tight_layout();fig.savefig(images/'comparison.png',dpi=160);plt.close(fig)
    gallery=[];test=[v for v in ds['videos'] if v['split']=='test']
    for encoder in ['gemma','internvideo']:
        selected=sorted([r for r in summary if r['encoder']==encoder],key=lambda r:(-r['validation']['1']['f1'],r['validation']['1']['fp'],r['representation']))[0]
        for v in test:
            cid=v['id'];file=H/'features'/encoder/(cid+'.npz')
            with np.load(file) as z:t=z['timestamps'].copy();g=z['attention_graph'].copy();structure=z['attention_structure'].copy()
            fig,axs=plt.subplots(3,1,figsize=(13,7),sharex=True)
            change=np.r_[0,np.linalg.norm(np.diff(g,axis=0),axis=1)]
            axs[0].plot(t,change,lw=.9,color='#8d478c');axs[0].set_ylabel('Attention graph\nchange (L2)')
            axs[1].plot(t,structure.mean(1),lw=.9,color='#218577');axs[1].set_ylabel('Mean structural\ndescriptor')
            for rep,method,label in [('embedding','tcn_base','Embedding TCN'),('embedding','fusion7_context','Embedding 7-channel context'),(selected['representation'],selected['method'],'Validation-selected '+selected['representation']+'/'+selected['method'])]:
                with np.load(out/encoder/rep/'test_curves.npz') as z:s=z[method+'__'+cid].copy()
                axs[2].plot(t,s,lw=.9,label=label)
            axs[2].set_ylabel('Boundary score');axs[2].set_xlabel('Clip time (seconds)');axs[2].legend(fontsize=7,loc='upper right')
            for ax in axs:
                for b in v['boundary_times_s']:ax.axvline(b,color='#a74829',alpha=.22,lw=.7)
                for start,end in v['unknown_intervals_closed_s']:ax.axvspan(start,end,color='gray',alpha=.12)
                ax.grid(alpha=.12)
            axs[0].set_title(f'{encoder} | {cid[:12]} | vertical lines: unreviewed AI boundaries')
            fig.tight_layout();name=f'{encoder}_{cid[:12]}_curves.png';fig.savefig(images/name,dpi=150);plt.close(fig);gallery.append((encoder,cid,name))
    # Same first development clip and same reference boundary for both models.
    v=test[0];cid=v['id'];anchor=v['boundary_times_s'][0] if v['boundary_times_s'] else v['duration_s']/2
    fig,axs=plt.subplots(2,3,figsize=(13,8))
    for row,encoder in enumerate(['gemma','internvideo']):
        with np.load(H/'features'/encoder/(cid+'.npz')) as z:
            idx=int(np.abs(z['timestamps']-anchor).argmin());t=float(z['timestamps'][idx]);g=z['attention_graph'][idx]
        rec=read((H/'features'/encoder/(cid+'.json')));layout=rec['layout'];cols=layout['key_time_bins']*16+1
        graph=g.reshape(3,16,cols)[-1]
        if encoder=='gemma':
            stream=native_frames(DATA/v['media_path'],images/'preview-decode.log')
            try:
                for j,frame in enumerate(stream):
                    if j==idx:break
            finally:stream.close()
            image=np.asarray(frame);mass=graph[:,:16].mean(0).reshape(4,4)
        else:
            frames=clip_frames(DATA/v['media_path']);image=frames[min(round(t*4),len(frames)-1)]
            mass=graph[:,:64].mean(0).reshape(4,4,4).sum(0)
        axs[row,0].imshow(image);axs[row,0].set_title(f'{encoder}: model view at {t:.3f}s');axs[row,0].axis('off')
        axs[row,1].imshow(image)
        heat=np.asarray(Image.fromarray(mass).resize((image.shape[1],image.shape[0]),resample=Image.Resampling.BILINEAR))
        axs[row,1].imshow(heat,cmap='magma',alpha=.55);axs[row,1].set_title('Incoming mass from 16 sampled queries');axs[row,1].axis('off')
        if encoder=='gemma':
            axs[row,2].imshow(graph[:,:16],cmap='magma',aspect='auto');axs[row,2].set_xlabel('4x4 key region');axs[row,2].set_ylabel('4x4 sampled query');axs[row,2].set_title('Last selected vision layer; head average')
        else:
            temporal=graph[:,:64].mean(0).reshape(4,16).sum(1)
            axs[row,2].bar([-1.625,-.625,.375,1.375],temporal,width=.8);axs[row,2].set_xlabel('Key frame offset from clip center (s)');axs[row,2].set_ylabel('Attention mass');axs[row,2].set_title('Last selected layer; 4 temporal bins')
    fig.suptitle('Sampled attention relationships, not causal importance or object labels',fontsize=12)
    fig.tight_layout();fig.savefig(images/'attention_comparison.png',dpi=150);plt.close(fig)
    def table(rr):
        body=''
        for r in rr:
            v=r['validation']['1'];t=r['development_test']['1']
            body+=f"<tr><td>{html.escape(r['encoder'])}</td><td>{html.escape(r['representation'])}</td><td>{html.escape(r['method'])}</td><td>{v['f1']*100:.2f}</td><td>{t['f1']*100:.2f}</td><td>{t['tp']} / {t['fp']} / {t['fn']}</td></tr>"
        return '<table><thead><tr><th>모델</th><th>입력</th><th>방법</th><th>검증 F1%</th><th>개발 테스트 F1%</th><th>TP / FP / FN</th></tr></thead><tbody>'+body+'</tbody></table>'
    chosen=freeze['chosen_representation']+' / '+freeze['chosen_method']
    body=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>S1 attention 전이 검출 비교</title>
    <style>body{{font-family:system-ui,sans-serif;max-width:1200px;margin:40px auto;padding:0 20px;color:#22332f;background:#fafbf8;line-height:1.65}}h1,h2{{color:#174d42}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:9px;text-align:left;border-bottom:1px solid #d4ded8}}th{{background:#e6eee8}}img{{width:100%;height:auto}}.note{{padding:18px;background:#fff1da;border-left:4px solid #ad7324}}details{{margin:24px 0}}code{{font-size:13px}}</style>
    <h1>S1: attention의 시간 변화가 전이 검출에 도움이 되는가?</h1>
    <p>검증에서 선택한 조합: <strong>{html.escape(chosen)}</strong>. 새 개발 테스트 결과로 선택을 바꾸지 않았습니다.</p>
    <p class="note">모든 수치는 미검수 AI 참조와의 일치도입니다. 사람 정답 정확도나 독립 최종 일반화 성능이 아닙니다. 4개 개발 테스트 원본은 이전 실험에서 노출됐습니다. reviewed:false를 유지했습니다.</p>
    <p>방법 채택 판단은 보류합니다. 아래는 이번 조건의 관측 결과이며 팀 채택이나 사람 정답 검증을 뜻하지 않습니다.</p>
    <h2>조건별 검증 선택 결과</h2>{table(summary)}<img src="figures/comparison.png" alt="조건별 F1 비교">
    <p>각 행의 방법은 검증 F1로 선택했습니다. 전역 선택은 selection_freeze.json에 고정했습니다. 전체 수치: <a href="results.csv">CSV</a> · <a href="results.json">JSON</a> · <a href="verification.json">검증</a>.</p>
    <h2>두 모델의 attention</h2><img src="figures/attention_comparison.png" alt="같은 순간의 두 모델 attention">
    <p>Gemma는 vision encoder 4·8·16번째 층, InternVideo는 backbone 8·16·24번째 층을 사용합니다. 각 층의 4×4 위치에서 16개 query를 골라 모든 유효 key에 대한 softmax attention을 계산했습니다. 헤드 평균 후 key를 4×4 공간 격자로 합칩니다. InternVideo는 4초·16프레임 입력의 시간축도 4구간으로 합칩니다. CLS 질량은 별도 채널에 보존합니다.</p>
    <p>이는 전체 attention 행렬이나 causal attribution이 아닙니다. Gemma의 텍스트 층과 InternVideo의 clip_projector attention pooling은 이 비교의 대상이 아닙니다. 집중도 요약도 고정 공간 query를 쓰므로 완전한 위치 불변성을 보장하지 않습니다.</p>
    <h2>실험과 한계</h2><p>AI50 50원본·65클립, 훈련30/검증16/개발 테스트4 원본을 보존했습니다. 1차 예측기는 원본별 4fold OOF로 2차 학습용 곡선을 생성합니다. 같은 원본의 다른 클립도 제외합니다. TRAIN 수집 그룹은 하나이므로 내부 OOF의 수집 그룹 분리는 보장하지 못합니다.</p>
    <p>TCN 단독, KTS 곡선, TCN 곡선 재학습, KTS 곡선 재학습, 같은 시점 결합, 입력 곡선 기준 전후 ±7초 결합, 차분 TCN을 추가한 7채널 결합을 비교했습니다. 1차 TCN과 인코더의 문맥까지 합친 전체 범위는 더 큽니다. KTS 전역 DP와 분당 4후보 평가는 별도 *_fixed4_results.json에 저장했습니다. KTS와 전후 문맥은 오프라인 방식입니다.</p>
    <p>Gemma는 원래 해상도 전체 프레임, InternVideo는 224 중앙 crop·4fps·4초 창을 사용합니다. 따라서 모델 간 차이에는 입력 전처리와 시간 범위 차이도 포함됩니다. 각 모델 내부에서 임베딩과 attention 입력을 비교해야 합니다. 최종 임베딩도 대조군으로 함께 추출했으며 attention만 추출하면 연산이 줄어든다고 주장하지 않습니다.</p>
    <p>새 유료 API 호출이나 새 라벨 생성은 없습니다. 사용 모델·revision·실측 장치·정밀도·입력 해시·소스·시간·체크포인트는 각 manifest와 Run protocol에 기록했습니다. 과거 결과는 수정하지 않았습니다.</p>
    <details><summary>전체 방법 결과</summary>{table(rows)}</details><h2>개발 테스트 원본별 곡선</h2>'''
    for encoder,cid,name in gallery:body+=f'<details><summary>{encoder} · {cid[:12]}</summary><img loading="lazy" src="figures/{name}" alt="attention 변화와 경계 점수"></details>'
    body+='</html>';(out/'report.html').write_text(body,encoding='utf-8')
    with zipfile.ZipFile(out/'report-bundle.zip','w',compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in [out/'report.html',out/'results.csv',out/'results.json',out/'verification.json',out/'selection_freeze.json',out/'protocol.json',*images.glob('*.png')]:bundle.write(path,path.relative_to(out).as_posix())
        for encoder in ['gemma','internvideo']:
            for rep in ['embedding','attention_graph','attention_structure','embedding_attention']:
                for name in ['validation_fixed4_results.json','test_fixed4_results.json']:
                    path=out/encoder/rep/name;bundle.write(path,path.relative_to(out).as_posix())
    root_protocol=read(H/'protocol.json');root_protocol['status']='verified_complete'
    root_protocol['completion_artifacts']={'run':a.run,'report':(out/'report.html').relative_to(H).as_posix(),'verification':(out/'verification.json').relative_to(H).as_posix(),'bundle':(out/'report-bundle.zip').relative_to(H).as_posix()}
    (H/'protocol.json').write_text(json.dumps(root_protocol,ensure_ascii=False,indent=2),encoding='utf-8')
    from publish_index import update
    print('INDEX',update(a.run)['status'],flush=True)
    print('REPORT_COMPLETE',out/'report.html',flush=True)

if __name__=='__main__':main()
