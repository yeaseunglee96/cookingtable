"""Post-benchmark visualization only; does not fit or select a model."""
import argparse, hashlib, html, importlib.util, json, pathlib, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
H=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('shape_run',H/'run.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
c=m.c

def ranges(times,mask,duration):
    edges=np.r_[0.,(times[:-1]+times[1:])/2,duration]
    starts=np.flatnonzero(np.r_[True,mask[1:]!=mask[:-1]])
    ends=np.r_[starts[1:],len(mask)]
    return [(edges[a],edges[b]) for a,b in zip(starts,ends) if not mask[a]]

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',default='shape_v1');a=p.parse_args()
    out=H/'runs'/a.run
    assert c.read(out/'completion.json')['status']=='verified_complete'
    saved={name:c.sha(out/name) for name in ['results.json','selection_freeze.json','verification.json','completion.json']}
    cfg=c.read(H/'config.yaml');protocol=c.read(out/'protocol.json')
    ds=c.read(m.b.DATA/'data/dataset.json');kcfg=c.read(m.A/'config.yaml')
    items=[];stats=[]
    # Labels remain AI drafts. Read historical observations directly; no inference or KTS refit.
    for meta in ds['videos']:
        arr=m.b.am.load_features(m.b.DATA,meta)
        with np.load(m.A/'features/gemma'/(meta['id']+'.npz')) as z:
            t=z['timestamps'].copy();e=m.b.unit(z['embedding'].copy());g=z['attention_graph'].copy()
        np.testing.assert_array_equal(t,arr['timestamps_s'])
        ed=np.r_[0.,np.linalg.norm(e[1:]-e[:-1],axis=1)]
        gd=np.r_[0.,np.linalg.norm(g[1:]-g[:-1],axis=1)]
        signal=np.sqrt(np.mean(arr['difference']**2,axis=1))
        kts,_,_=m.b.kts_signals(e,t,meta['duration_s'],kcfg)
        values=np.column_stack([ed,gd,signal,kts]);mask=m.b.am.mode_mask(arr,'fusion')
        if meta['split']=='train':stats.append(values[mask])
        else:items.append(dict(meta=meta,t=t,values=values,mask=mask,refs=m.b.am.eligible_boundaries(meta)))
    tr=np.concatenate(stats);mu=tr.mean(0);sd=np.maximum(tr.std(0),1e-6)
    folder=out/'curves';folder.mkdir(exist_ok=True)
    validation={arm:np.load(out/arm/'validation_scores.npz') for arm in cfg['arms']}
    tests={arm:np.load(out/arm/'test_scores.npz') for arm in cfg['arms']}
    freeze=c.read(out/'selection_freeze.json');gallery=[];receipts=[]
    def draw(item,zoom=False):
        meta=item['meta'];cid=meta['id'];t=item['t'];mask=item['mask'];refs=item['refs']
        values=(item['values']-mu)/sd
        scores=validation if meta['split']=='validation' else tests
        fig,axes=plt.subplots(4,1,figsize=(15,11),sharex=True)
        for j,(name,col) in enumerate(zip(['Embedding change','Attention relation change','RGB/gray difference'],['#2563eb','#8b5cf6','#d97706'])):
            axes[0].plot(t,values[:,j],label=name,color=col,lw=1)
        axes[0].set_ylabel('TRAIN z-score');axes[0].legend(loc='upper right',ncol=3,fontsize=8)
        for j,name in enumerate(['KTS local 2s','KTS local 4s','KTS local 8s','KTS global vote','Adjacent cosine change']):axes[1].plot(t,values[:,j+3],lw=.9,label=name)
        axes[1].set_ylabel('KTS TRAIN z-score');axes[1].legend(loc='upper right',ncol=3,fontsize=8)
        for ax,suffix in zip(axes[2:],['point','context']):
            for prefix,col in [('baseline','#2563eb'),('attention','#d97706')]:
                arm=prefix+'_'+suffix;s=scores[arm][cid];threshold=freeze['validation'][arm]['threshold']
                ax.plot(t,s,label=arm,color=col,lw=1.1)
                ax.axhline(threshold,color=col,ls=':',lw=.8,alpha=.7)
                pred=m.b.ev.peaks(t,s,mask,threshold,2.)
                if pred:
                    idx=np.abs(t[:,None]-np.asarray(pred)[None,:]).argmin(0)
                    ax.scatter(t[idx],s[idx],s=16,marker='o',facecolors='none',edgecolors=col)
            ax.set(ylim=(-.04,1.04),ylabel='Boundary probability');ax.legend(loc='upper right',fontsize=8)
        for ax in axes:
            for j,r in enumerate(refs):ax.axvline(r,color='#c62828',ls='--',lw=.9,alpha=.7,label='AI reference boundary' if j==0 and ax is axes[0] else None)
            for left,right in ranges(t,mask,meta['duration_s']):ax.axvspan(left,right,color='#64748b',alpha=.16)
            ax.grid(alpha=.15)
        axes[0].legend(loc='upper right',ncol=4,fontsize=8)
        axes[-1].set_xlabel('Time within prepared clip (seconds)')
        if zoom:
            center=float(refs[0]) if len(refs) else meta['duration_s']/2
            axes[-1].set_xlim(max(0,center-20),min(meta['duration_s'],center+20))
        else:axes[-1].set_xlim(0,meta['duration_s'])
        fig.suptitle(f"{meta['split']} | {cid[:12]} | AI reference: red dashed lines; excluded: gray\nInput change magnitudes are display summaries, not the full model input. Dotted horizontal lines: frozen thresholds.",fontsize=11)
        fig.tight_layout(rect=(0,0,1,.94))
        name=f"{meta['split']}_{cid[:12]}"+('_first_boundary' if zoom else '')+'.png'
        fig.savefig(folder/name,dpi=150);plt.close(fig)
        receipts.append(dict(file=name,id=cid,split=meta['split'],reference_boundaries_s=refs.tolist(),mask_sha256=hashlib.sha256(mask.tobytes()).hexdigest(),sha256=c.sha(folder/name)))
        return name
    for item in items:
        name=draw(item);extra=draw(item,True) if item['meta']['split']=='test' else None
        gallery.append(f"<details open><summary>{item['meta']['split']} · {item['meta']['id'][:12]}</summary><img loading='lazy' src='curves/{name}'>"+(f"<img loading='lazy' src='curves/{extra}'>" if extra else '')+'</details>')
    for z in [*validation.values(),*tests.values()]:z.close()
    text='''<!doctype html><html lang="ko"><meta charset="utf-8"><style>body{font-family:system-ui;max-width:1500px;margin:30px auto;padding:20px;line-height:1.7}img{width:100%}details{margin:25px 0}</style><h1>AI50 기준 라벨과 신호·예측 곡선</h1><p>빨간 세로 점선은 평가에 사용하는 미검수 AI 기준 경계이며 사람이 확정한 정답이 아닙니다. 회색은 평가 제외 구간입니다. 검증16편·개발4편 전체 시간축과 개발4편 첫 경계 확대를 표시합니다.</p><p>상단은 임베딩·attention의 인접 변화 크기와 RGB/밝기 차분 RMS를 TRAIN 통계로 표준화한 표시용 요약입니다. 실제 모델은 이 세 개 스칼라만이 아니라 원래 고차원 특징과 KTS5곡선을 각각 학습합니다. 아래 두 패널은 같은 시점 결합과 전후 패턴 결합의 실제 예측입니다. 가로 점선은 검증에서 고정한 임계값, 동그라미는 임계값·NMS를 통과한 경계 후보입니다.</p><a href="report.html">벤치마크 보고서</a>'''+''.join(gallery)+'</html>'
    (out/'gallery.html').write_text(text,encoding='utf-8')
    report=(out/'report.html').read_text(encoding='utf-8')
    if 'gallery.html' not in report:
        report=report.replace('</h1>','</h1><p><a href="gallery.html">AI 기준 경계가 표시된 전체 신호·예측 그래프</a></p>',1)
        (out/'report.html').write_text(report,encoding='utf-8')
    for name,sha in saved.items():assert c.sha(out/name)==sha
    c.dump(out/'visualization.json',dict(status='rendered_pending_visual_review',renderer_sha256=c.sha(H/'render_curves.py'),figures=receipts,display_normalization=dict(train_mean=mu.tolist(),train_std=sd.tolist()),numerical_results_preserved=True,protocol_sha256=c.sha(out/'protocol.json')))
    print('Rendered',len(receipts),'figures; numeric results unchanged',flush=True)

if __name__=='__main__':main()
