"""로보터블 시트 기준 경계 검출: 비지도 기준선과 지도학습 시간 모델, 요리 단위 교차검증.

  python train.py --run <id> --method sup --feats clip,motion --model tcn
  python train.py --run <id> --method kts --feats gemma

평가 요리(outer fold)의 정답은 학습·복호 설정 선택 어디에도 쓰지 않는다.
복호 설정(봉우리 높이·최소 간격, KTS 밀도)은 학습 요리 안의 inner leave-one-dish-out 예측으로 고른다.
"""
import argparse
import json
import time

import numpy as np
import torch
import torch.nn as nn
from scipy.signal import find_peaks

from common import CACHE, FEAT_UNIFIED, HERE, STATES, prf, sheet_boundaries, sheet_videos, state_track

TOLS = (1.0, 2.0, 3.0, 5.0)
HZ = 1  # 시간 격자(초당 칸 수), main에서 --hz로 설정
V3_RUN = HERE.parent / "20261021_adding_event_v3_global/runs/dev_v3"


# ---------------------------------------------------------------- 특징

def per_second(t, x, n):
    """시각 t의 샘플을 [i, i+1) 초 구간으로 모아 평균·최대."""
    idx = np.clip(np.floor(t + 1e-6).astype(int), 0, n - 1)
    mean = np.zeros((n, x.shape[1]), np.float32)
    mx = np.full((n, x.shape[1]), -np.inf, np.float32)
    cnt = np.zeros(n)
    for i, row in zip(idx, x):
        mean[i] += row; cnt[i] += 1; mx[i] = np.maximum(mx[i], row)
    empty = cnt == 0
    for i in np.where(empty)[0]:  # 빈 초는 앞 초를 복사
        j = i - 1 if i > 0 else np.where(~empty)[0][0]
        mean[i], mx[i], cnt[i] = mean[j] / max(cnt[j], 1), mx[j], 1
    return mean / cnt[:, None], mx


def contrast(e, widths=(1, 2, 4, 8)):
    """i칸 경계 앞뒤 창(초 단위 widths) 평균의 cosine 거리."""
    n, out = len(e), []
    widths = [w * HZ for w in widths]
    c = np.vstack([np.zeros((1, e.shape[1])), np.cumsum(e, 0)])
    for w in widths:
        col = np.zeros(n, np.float32)
        for i in range(1, n):
            a, b = c[i] - c[max(i - w, 0)], c[min(i + w, n)] - c[i]
            col[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
        out.append(col)
    return np.stack(out, 1)


def ft_dir(excluded):
    from finetune import tag_of
    return CACHE / "ft" / tag_of(excluded)


def load_features(v, feats, excluded=None):
    n = int(np.floor(v["duration_s"] * HZ))
    blocks, emb_dims = [], []
    own = np.load(CACHE / f"{v['video_id']}.ownfeat.npz") if any(f in feats for f in ("clip", "motion", "ftclip")) else None
    for f in feats:
        if f == "clip":
            e, _ = per_second(own["clip_t"] * HZ, own["clip"], n)
        elif f == "ftclip":  # 제외 요리 없이 미세조정한 CLIP (frames224와 같은 2fps 시각)
            x = np.load(ft_dir(excluded) / f"{v['video_id']}.npy")
            e, _ = per_second(np.arange(len(x)) / 2.0 * HZ, x, n)
        elif f == "gemma":
            g = np.load(FEAT_UNIFIED / f"{v['video_id']}.egemma2_280tok_full_1fps_fp32.npz")["frames"].astype(np.float32)
            g = np.repeat(g, HZ, axis=0)
            e = np.zeros((n, g.shape[1]), np.float32); e[:min(n, len(g))] = g[:n]
            e[len(g):] = g[-1] if len(g) < n else e[len(g):]
        elif f == "x3d":  # Kinetics X3D-S 행동 특징, 1초마다(t+0.5초 중심 2.6초 창)
            g = np.repeat(np.load(CACHE / f"{v['video_id']}.x3d.npz")["feat"], HZ, axis=0)
            e = np.zeros((n, g.shape[1]), np.float32); e[:min(n, len(g))] = g[:n]
            if len(g) < n:
                e[len(g):] = g[-1]
        elif f == "v3":
            # v3 VLM 재료 투입 시각(dev_v3 주 방법 최종 출력). 라벨이 아니라 모델 예측이다.
            p = V3_RUN / "ens_a05_g025" / v["video_id"] / "result.json"
            ev = [e["time_s"] for e in json.loads(p.read_text(encoding="utf-8"))["final_events"]]
            blocks.append(np.stack([soft_target([t * HZ for t in ev], n, 1.0 * HZ), soft_target([t * HZ for t in ev], n, 3.0 * HZ)], 1))
            continue
        elif f == "motion":
            mean, mx = per_second(own["motion_t"] * HZ, np.log1p(np.maximum(own["motion"], 0) * 10), n)
            m = np.hstack([mean, mx])
            m = (m - m.mean(0)) / (m.std(0) + 1e-6)  # 영상 안 표준화(라벨 미사용)
            blocks.append(np.hstack([m, contrast_l2(mean)]))
            continue
        e = e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9)
        blocks.append(np.hstack([e, contrast(e) * 10]))
        emb_dims.append(e.shape[1])
    return np.hstack(blocks).astype(np.float32), n


def contrast_l2(m, widths=(1, 2, 4, 8)):
    n, out = len(m), []
    widths = [w * HZ for w in widths]
    c = np.vstack([np.zeros((1, m.shape[1])), np.cumsum(m, 0)])
    for w in widths:
        col = np.zeros(n, np.float32)
        for i in range(1, n):
            a = (c[i] - c[max(i - w, 0)]) / min(w, i)
            b = (c[min(i + w, n)] - c[i]) / min(w, n - i)
            col[i] = np.linalg.norm(a - b) / np.sqrt(m.shape[1])
        out.append(col)
    return np.stack(out, 1)


# ---------------------------------------------------------------- 모델

class TCN(nn.Module):
    def __init__(self, d_in, hid=96, layers=(1, 2, 4, 8, 16), drop=0.3, kind="tcn"):
        super().__init__()
        self.inp = nn.Sequential(nn.Dropout(0.2), nn.Linear(d_in, hid), nn.GELU())
        self.kind = kind
        if kind == "tcn":
            self.blocks = nn.ModuleList([nn.Conv1d(hid, hid, 3, padding=d, dilation=d) for d in layers])
            self.norms = nn.ModuleList([nn.LayerNorm(hid) for _ in layers])
        else:
            self.gru = nn.GRU(hid, hid // 2, num_layers=2, batch_first=True, bidirectional=True, dropout=drop)
        self.drop = nn.Dropout(drop)
        self.head_b = nn.Linear(hid, 1)
        self.head_s = nn.Linear(hid, len(STATES))

    def forward(self, x):  # x: (B, T, D)
        h = self.inp(x)
        if self.kind == "tcn":
            for conv, norm in zip(self.blocks, self.norms):
                h = norm(h + self.drop(torch.relu(conv(h.transpose(1, 2)).transpose(1, 2))))
        else:
            h = self.drop(self.gru(h)[0])
        return self.head_b(h).squeeze(-1), self.head_s(h)


def soft_target(bounds, n, sigma):
    i = np.arange(n)[:, None]
    b = np.asarray(bounds, np.float32)[None, :]
    return np.exp(-((i - b) ** 2) / (2 * sigma ** 2)).max(1).astype(np.float32) if len(bounds) else np.zeros(n, np.float32)


def train_predict(train, test, a, seed):
    torch.manual_seed(seed); np.random.seed(seed)
    dev = "cuda"
    d_in = train[0]["x"].shape[1]
    m = TCN(d_in, a.hid, kind=a.model).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=a.lr, weight_decay=1e-2)
    pos_w = torch.tensor(a.pos_weight, device=dev)
    xs = [torch.tensor(d["x"], device=dev) for d in train]
    ybs = [torch.tensor(d["yb"], device=dev) for d in train]
    yss = [torch.tensor(d["ys"], device=dev) for d in train]
    for ep in range(a.epochs):
        m.train()
        # 영상마다 같은 길이 L의 무작위 시간 구간을 잘라 한 배치로 학습(과적합 완화)
        L = min(min(len(x) for x in xs), np.random.randint(60 * HZ, 240 * HZ))
        starts = [np.random.randint(0, len(x) - L + 1) for x in xs]
        xb = torch.stack([x[s:s + L] for x, s in zip(xs, starts)])
        yb = torch.stack([y[s:s + L] for y, s in zip(ybs, starts)])
        ys = torch.stack([y[s:s + L] for y, s in zip(yss, starts)])
        pb, ps = m(xb + a.noise * torch.randn_like(xb))
        loss = nn.functional.binary_cross_entropy_with_logits(pb, yb, pos_weight=pos_w) + \
            a.state_w * nn.functional.cross_entropy(ps.reshape(-1, len(STATES)), ys.reshape(-1))
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(m.parameters(), 1.0)
        opt.step()
    m.eval()
    out = []
    with torch.no_grad():
        for d in test:
            pb, ps = m(torch.tensor(d["x"], device=dev)[None])
            out.append((torch.sigmoid(pb[0]).cpu().numpy(), torch.softmax(ps[0], -1).cpu().numpy()))
    return out


def peaks(score, h, dist, smooth):
    sm = np.convolve(score, [0.25, 0.5, 0.25], mode="same") if smooth else score
    pk, _ = find_peaks(np.r_[0, sm, 0], height=h, distance=dist)
    return [float(p - 1) / HZ for p in pk if p - 1 > 0]


def state_changes(prob):
    s = prob.argmax(1)
    return [float(i) / HZ for i in range(1, len(s)) if s[i] != s[i - 1]]


def decode(score, prob, cfg):
    """cfg = (mode, h, dist, smooth, r). mode: peaks / union(봉우리 + r초 밖의 상태 전환)."""
    mode, h, dist, smooth, r = cfg
    pk = peaks(score, h, dist, smooth)
    if mode == "peaks":
        return pk
    extra = [t for t in state_changes(prob) if all(abs(t - p) > r for p in pk)]
    return sorted(pk + extra)


HS = np.round(np.arange(0.05, 0.95, 0.025), 3)
DS = (1, 2, 3, 4, 6)
CFGS = [("peaks", h, d, s, 0) for h in HS for d in DS for s in (0, 1)] + \
       [("union", h, d, s, r) for h in HS for d in (1, 2, 3) for s in (0, 1) for r in (1, 2, 3)]


def greedy_found(gt, pred, tol):
    """직선 위 허용 오차 매칭의 최대 쌍 수(탐욕 = 최대 매칭 수). 설정 탐색 속도용."""
    i = j = k = 0
    while i < len(gt) and j < len(pred):
        if abs(gt[i] - pred[j]) <= tol:
            k += 1; i += 1; j += 1
        elif pred[j] < gt[i]:
            j += 1
        else:
            i += 1
    return k


def fast_f1(gts, preds, tol):
    found = sum(greedy_found(g, sorted(p), tol) for g, p in zip(gts, preds))
    n, t = sum(map(len, preds)), sum(map(len, gts))
    return 2 * found / (n + t) if n + t else 0.0


def pick_decoder(scores, probs, gts, tol):
    best = (-1, None)
    for cfg in CFGS:
        f = fast_f1(gts, [decode(s, p, cfg) for s, p in zip(scores, probs)], tol)
        if f > best[0]:
            best = (f, (cfg[0], float(cfg[1]), cfg[2], cfg[3], cfg[4]))
    return best[1]


# ---------------------------------------------------------------- KTS 기준선

def kts_predict(x, rate_per_min, n):
    import sys
    from common import UNIFIED
    sys.path.insert(0, str(UNIFIED))
    from s1bench.methods import kts_boundaries
    k = max(1, round(rate_per_min * n / 60))
    return kts_boundaries(x.astype(np.float64), k)


# ---------------------------------------------------------------- 실행

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--method", choices=["sup", "kts"], default="sup")
    ap.add_argument("--feats", default="clip,motion")
    ap.add_argument("--model", choices=["tcn", "gru"], default="tcn")
    ap.add_argument("--hid", type=int, default=96)
    ap.add_argument("--epochs", type=int, default=400)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--sigma", type=float, default=1.0)
    ap.add_argument("--pos_weight", type=float, default=4.0)
    ap.add_argument("--state_w", type=float, default=0.5)
    ap.add_argument("--noise", type=float, default=0.05)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--videos", default="all", help="all 또는 gemma13(김치우동1·3 제외)")
    ap.add_argument("--hz", type=int, default=1, choices=[1, 2])
    a = ap.parse_args()
    global HZ
    HZ = a.hz
    feats = a.feats.split(",")
    saved = {}  # 복호기 개발용 예측 점수(inner/outer)
    vids = sheet_videos()
    if a.videos == "gemma13" or "gemma" in feats or "v3" in feats:
        vids = [v for v in vids if (FEAT_UNIFIED / f"{v['video_id']}.egemma2_280tok_full_1fps_fp32.npz").exists()]
    def build(excluded=None):
        out = []
        for v in vids:
            x, n = load_features(v, feats, excluded)
            gt = sheet_boundaries(v["rows"])
            out.append({"v": v, "x": x, "n": n, "gt": gt, "yb": soft_target([b * HZ for b in gt], n, a.sigma * HZ),
                        "ys": state_track(v["rows"], int(np.ceil(n / HZ)) + 1)[np.arange(n) // HZ]})
        return out

    fold_specific = "ftclip" in feats
    data = None if fold_specific else build()
    dishes = sorted({v["dish"] for v in vids})
    t0 = time.time()
    oof = {}
    chosen = {}
    inner_feature_source = {}
    for dish in dishes:
        fold_data = build([dish]) if fold_specific else data
        test = [d for d in fold_data if d["v"]["dish"] == dish]
        train = [d for d in fold_data if d["v"]["dish"] != dish]
        inner_dishes = sorted({d["v"]["dish"] for d in train})
        if a.method == "kts":
            # 학습 요리에서 F1이 가장 좋은 분당 경계 수(KTS는 라벨을 쓰지 않으므로 inner fold가 따로 필요 없다)
            rates = np.arange(2, 12.5, 0.5)
            for d in data:
                d.setdefault("kts", {})
            for d in train:
                for r in rates:
                    if r not in d["kts"]:
                        d["kts"][r] = kts_predict(d["x"][:, :-4], r, d["n"])
            best = {}
            for tol in TOLS:
                fs = [prf([d["gt"] for d in train], [d["kts"][r] for d in train], tol)[2] for r in rates]
                best[tol] = float(rates[int(np.argmax(fs))])
            for d in test:
                oof[d["v"]["video_id"]] = {tol: kts_predict(d["x"][:, :-4], best[tol], d["n"]) for tol in TOLS}
            chosen[dish] = best
            continue
        # inner OOF 점수로 복호 설정 선택
        inner_scores, inner_probs, inner_gts = [], [], []
        for idish in inner_dishes:
            pool = train
            if fold_specific:
                nested = ft_dir([dish, idish]).exists()
                inner_feature_source[f"{dish}|{idish}"] = "nested" if nested else "outer_finetune"
                if nested:
                    pool = [d for d in build([dish, idish]) if d["v"]["dish"] != dish]
            itest = [d for d in pool if d["v"]["dish"] == idish]
            itrain = [d for d in pool if d["v"]["dish"] != idish]
            preds = [train_predict(itrain, itest, a, s) for s in range(a.seeds)]
            for j, d in enumerate(itest):
                inner_scores.append(np.mean([p[j][0] for p in preds], 0))
                inner_probs.append(np.mean([p[j][1] for p in preds], 0)); inner_gts.append(d["gt"])
                saved[f"inner|{dish}|{d['v']['video_id']}|score"] = inner_scores[-1]
                saved[f"inner|{dish}|{d['v']['video_id']}|prob"] = inner_probs[-1]
        dec = {tol: pick_decoder(inner_scores, inner_probs, inner_gts, tol) for tol in TOLS}
        preds = [train_predict(train, test, a, s) for s in range(a.seeds)]
        for j, d in enumerate(test):
            sc = np.mean([p[j][0] for p in preds], 0)
            st = np.mean([p[j][1] for p in preds], 0)
            oof[d["v"]["video_id"]] = {tol: decode(sc, st, dec[tol]) for tol in TOLS}
            oof[d["v"]["video_id"]]["score"] = sc.round(4).tolist()
            oof[d["v"]["video_id"]]["state"] = st.argmax(1).tolist()
            saved[f"outer|{dish}|{d['v']['video_id']}|score"] = sc
            saved[f"outer|{dish}|{d['v']['video_id']}|prob"] = st
        chosen[dish] = {str(k): v for k, v in dec.items()}
        print(dish, "done", f"{time.time() - t0:.0f}s", flush=True)
    data = build([dishes[0]]) if fold_specific else data  # 정답·길이만 사용(특징 무관)
    res = {"args": vars(a), "videos": [d["v"]["video_id"] for d in data], "decoder_by_fold": chosen,
           "inner_feature_source": inner_feature_source, "metrics": {}}
    for tol in TOLS:
        P, R, F = prf([d["gt"] for d in data], [oof[d["v"]["video_id"]][tol] for d in data], tol)
        res["metrics"][f"tol{tol:g}"] = {"P": round(P, 4), "R": round(R, 4), "F1": round(F, 4)}
    if a.method == "sup":  # 상태 정확도(보조)
        acc = np.mean(np.concatenate([np.array(oof[d["v"]["video_id"]]["state"]) == d["ys"] for d in data]))
        res["metrics"]["state_acc"] = round(float(acc), 4)
    res["per_video"] = {d["v"]["video_id"]: {"sheet": d["v"]["sheet"], "gt": d["gt"],
                                             **{f"pred_tol{t:g}": oof[d["v"]["video_id"]][t] for t in TOLS},
                                             "F1_tol3": round(prf([d["gt"]], [oof[d["v"]["video_id"]][3.0]], 3.0)[2], 4)} for d in data}
    out = HERE / "runs" / a.run
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if saved:
        np.savez_compressed(out / "scores.npz", **{k: v.astype(np.float32) for k, v in saved.items()})
    print(a.run, json.dumps(res["metrics"]), f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
