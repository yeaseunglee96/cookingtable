"""!167 S5 모델을 AI 문맥 라벨 34원본(primary) 전체로 학습하고, 사람 검수 16편에 한 번 적용한다. API 호출 없음.
운영점 A(학습 OOF ±1초 F1 최대)·B(학습 OOF ±3초 정밀도≥0.90에서 F1 최대)는 !167 코드가 AI 라벨만 보고 정한다.
라벨 규칙 R0(현재)·R3(조리 단계 중심)을 각각 학습한다. 16편의 점수 곡선도 저장해 운영점 C(사람 정답 CV)에 쓴다.
"""
import json
import numpy as np
import paths
paths.m167()
import bench
bench.WS = paths.workspace()


def dev_clips():
    out = []
    for v in json.loads(paths.VIDEOS.read_text('utf-8')):
        z = np.load(paths.FEAT / f"{v['video_id']}.npz")
        n = len(z['timestamps_s'])
        mdir = paths.M167 / 'data/motion'; mdir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(mdir / f"{v['video_id']}.npz", x=z['motion'])  # bench.motion_cols가 data/motion/<id>.npz를 읽는다
        cand = np.ones(n, bool); cand[0] = False
        out.append(dict(id=v['video_id'], original=v['video_id'], source='dev16', emb=z['embedding'].astype(np.float32),
                        dif=z['difference'].astype(np.float32), ev=z['embedding_valid'], dv=z['difference_valid'], cand=cand,
                        y=np.zeros(n, np.int8), refs=np.array([]), labeled_s=float(cand.sum()), t=z['timestamps_s']))
    return out


res = {}
for rule, labels in (('R0', 'context_labels.json'), ('R3', 'context_labels_R3.json')):
    bench.LABELS = labels
    train = bench.load('primary')
    nref = sum(len(c['refs']) for c in train); lab = sum(c['labeled_s'] for c in train)
    for op, mp in (('A', None), ('B', 0.90)):
        test = dev_clips()
        ctx = {}
        try:
            preds, info = bench.supervised('hgb', True, motion=True, min_precision=mp)(train, test, ctx)
        except TypeError:  # fit_decoder found no operating point meeting min_precision (MR 167 reports the same for R3)
            res[f'{rule}_{op}'] = dict(failed='no train-OOF operating point with precision>=0.90'); print(rule, op, 'FAILED: no p>=0.90 point', flush=True)
            continue
        res[f'{rule}_{op}'] = dict(info=info, train_clips=len(train), train_refs_per_min=nref / (lab / 60),
                                   preds={c['id']: [float(c['t'][int(i)]) for i in preds[c['id']]] for c in test},
                                   pred_idx={c['id']: preds[c['id']] for c in test},
                                   scores={c['id']: np.round(ctx['scores'][c['id']], 5).tolist() for c in test},
                                   times={c['id']: c['t'].tolist() for c in test})
        n = sum(len(v) for v in preds.values())
        print(rule, op, info, 'train ref/min', round(nref / (lab / 60), 1), 'dev preds', n, flush=True)
paths.RUN.mkdir(parents=True, exist_ok=True)
(paths.RUN / 'apply_dev16.json').write_text(json.dumps(res), 'utf-8')
print('saved')
