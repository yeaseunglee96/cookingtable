"""S15P31E109-375: 점수 곡선 '모양' 학습. 여러 임베딩·창의 변화 곡선, Foote, KTS 변화점, (선택) Luna 라벨 바뀜을
초마다 앞뒤 ±CTX초 문맥과 함께 특징으로 묶어 LightGBM이 경계 확률을 배운다(CPU, 모델 API 호출 없음).
값의 크기가 서로 맞지 않는 곡선들을 영상 안 z 정규화·순위(백분위)로 바꿔 함께 쓴다.

평가: 개발 세트 안에서 참가자 단위 4겹 교차 검증의 겹 밖 예측으로 굵기 곡선을 잰다(개발 비교용).
최종 모델은 정해진 설정으로 학습 자료(+개발)를 써서 잠금 세트에 한 번만 적용한다.
"""
import random

import lightgbm as lgb
import numpy as np

import lab
import scorers as sc

MODELS = {"b16": "ViT-B-16_laion2b_s34b_b88k", "l14": "ViT-L-14_laion2b_s32b_b82k", "sig": "ViT-B-16-SigLIP_webli",
          "sig2": "ViT-B-16-SigLIP2_webli", "dino": "dinov2_vitb14", "eva": "EVA02-B-16_merged2b_s8b_b131k",
          "sig2l": "ViT-L-16-SigLIP2-256_webli", "vj": "vjepa2_vitl"}
CTX = 3


def rank01(s):
    r = np.argsort(np.argsort(s))
    return r / max(1, len(s) - 1)


def kts_feature(e, dens=(4, 8, 15)):
    """KTS 근사: ruptures KernelCPD(코사인 커널)로 분당 d개 변화점 → 가장 가까운 변화점까지 거리(초)."""
    import ruptures as rpt
    n = len(e)
    out = []
    algo = rpt.KernelCPD(kernel="cosine", min_size=2).fit(e)
    for d in dens:
        k = max(1, min(n // 3, round(d * n / 60)))
        try:
            bk = np.array(algo.predict(n_bkps=k)[:-1])
        except Exception:  # noqa: BLE001
            bk = np.array([n // 2])
        dist = np.abs(np.arange(n)[:, None] - bk[None, :]).min(1)
        out.append(np.minimum(dist, 10) / 10.0)
    return out


def channels(vid, models=("b16",), kts=True, luna=None, motion=False, hand_motion=False):
    ch = []
    es = {m: lab.emb(MODELS[m], vid) for m in models}
    n = min(len(e) for e in es.values())
    for m, e in es.items():
        e = e[:n]
        for w in (1, 2, 3, 4):
            s = sc.cos_change(e, w)
            ch += [sc.zn(s), rank01(s)]
        if m == models[0]:
            ch += [sc.zn(sc.foote(e, 2)), sc.zn(sc.foote(e, 4))]
            if kts:
                ch += kts_feature(e)
    if luna:
        for lv in ("action", "object", "verb"):
            ch.append(lab.luna_change(vid, n, lv, luna))
    if motion:
        import motion as mo
        mf = mo.features(vid)
        mf = np.vstack([mf, np.repeat(mf[-1:], max(0, n - len(mf)), 0)])[:n]
        dm = np.vstack([np.zeros((1, mf.shape[1])), np.abs(np.diff(mf, axis=0))])
        ch += [sc.zn(c) for c in mf.T] + [sc.zn(c) for c in dm.T]
    if hand_motion:
        import motion as mo
        mf = mo.hand_features(vid)
        mf = np.vstack([mf, np.repeat(mf[-1:], max(0, n - len(mf)), 0)])[:n]
        dm = np.vstack([np.zeros((1, mf.shape[1])), np.abs(np.diff(mf, axis=0))])
        ch += [sc.zn(c) for c in mf.T] + [sc.zn(c) for c in dm.T]
    X = np.stack(ch, 1)
    ctx = [np.roll(X, k, 0) for k in range(-CTX, CTX + 1) if k != 0]
    return np.concatenate([X] + ctx, 1).astype(np.float32)


def labels(n, refs, tol=1.0):
    t = np.arange(n) - 0.5
    y = {}
    for lv in ("action", "object"):
        r = np.array(refs[lv]) if len(refs[lv]) else np.array([-99.0])
        y[lv] = (np.abs(t[:, None] - r[None, :]).min(1) <= tol).astype(np.float32)
        y[lv][0] = 0
    return y


PARAMS = dict(objective="binary", learning_rate=0.05, num_leaves=31, min_data_in_leaf=40, feature_fraction=0.7,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=0, num_threads=8)


def fit(train, feat_fn, rounds=300):
    Xs, ya, yo = [], [], []
    for v, x in train.items():
        X = feat_fn(v)
        y = labels(len(X), x["refs"])
        Xs.append(X); ya.append(y["action"]); yo.append(y["object"])
    X = np.concatenate(Xs)
    ma = lgb.train(PARAMS, lgb.Dataset(X, np.concatenate(ya)), rounds)
    mo = lgb.train(PARAMS, lgb.Dataset(X, np.concatenate(yo)), rounds)
    return ma, mo


def strength(pa, po, mode):
    return {"action": pa, "object": po, "sum": pa + po, "obj_first": po + 0.5 * pa}[mode]


def oof_dev(feat_fn, rounds=300, folds=4, seed=0, extra_train=None):
    """개발 세트 참가자 단위 겹 밖 예측. extra_train(학습 구간)이 있으면 매 겹 학습에 더한다."""
    dev = lab.dataset("dev")
    parts = sorted({x["participant"] for x in dev.values()})
    random.Random(seed).shuffle(parts)
    P = {}
    for f in range(folds):
        hold = set(parts[f::folds])
        tr = {v: x for v, x in dev.items() if x["participant"] not in hold}
        if extra_train:
            tr.update(extra_train)
        ma, mo = fit(tr, feat_fn, rounds)
        for v, x in dev.items():
            if x["participant"] in hold:
                X = feat_fn(v)
                P[v] = (ma.predict(X), mo.predict(X))
    return dev, P


def train_only(feat_fn, train, rounds=300):
    dev = lab.dataset("dev")
    ma, mo = fit(train, feat_fn, rounds)
    return dev, {v: (ma.predict(feat_fn(v)), mo.predict(feat_fn(v))) for v in dev}
