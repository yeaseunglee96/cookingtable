"""S15P31E109-375: 고정 임베딩 위에 작은 시간 합성곱(TCN) 경계 검출기를 EK100 사람 주석으로 학습한다(로컬 GPU, 모델 API 호출 없음).

입력: 초별 임베딩 e[t](여러 모델이면 이어 붙임) + 변화량 특징(앞뒤 창 코사인 거리, 창 1·2·4).
출력: 초 i-0.5마다 두 확률 p_action, p_object. 강도 s = mix 규칙(아래 STRENGTH)으로 하나로 합친다.
학습 정답: 경계 ±1초 안 표본을 1(가우시안 가중 σ=1), 나머지 0. action·object 두 머리.
학습 자료: train_manifest.jsonl의 학습 구간(개발·잠금과 영상이 겹치지 않음). 개발 세트는 선택·채점에만 쓴다.
"""
import json
import pathlib

import numpy as np
import torch
import torch.nn as nn

import lab
import scorers as sc

DEV = "cuda"


def train_items():
    rows = [json.loads(x) for x in (lab.HERE / "train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    from ek_eval import annotations, gt_boundaries
    ann = annotations(sorted({r["video_id"] for r in rows}))
    out = {}
    for r in rows:
        if not r["ok"]:
            continue
        s0, d = r["source_start_s"], r["dur_s"]
        acts = [{**a, "start": a["start"] - s0, "stop": a["stop"] - s0} for a in ann[r["video_id"]] if s0 <= a["start"] < s0 + d]
        out[r["clip_id"]] = dict(duration=float(d), refs=gt_boundaries(acts, float(d)), participant=r["video_id"].split("_")[0])
    return out


def feats(vid, models):
    es = [lab.emb(m, vid) for m in models]
    n = min(len(e) for e in es)
    es = [e[:n] for e in es]
    ch = []
    for e in es:
        for w in (1, 2, 4):
            ch.append(sc.zn(sc.cos_change(e, w)))
    x = np.concatenate(es + [np.stack(ch, 1)], 1).astype(np.float32)
    return x  # [n, D]


def targets(n, refs, sigma=1.0):
    t = np.arange(n) - 0.5
    y = np.zeros((n, 2), np.float32)
    for j, lv in enumerate(("action", "object")):
        for b in refs[lv]:
            y[:, j] = np.maximum(y[:, j], np.exp(-0.5 * ((t - b) / sigma) ** 2))
    y[0] = 0
    return y


class TCN(nn.Module):
    def __init__(self, d_in, h=128, layers=4, k=5, drop=0.3):
        super().__init__()
        self.inp = nn.Sequential(nn.Dropout(drop), nn.Conv1d(d_in, h, 1))
        self.blocks = nn.ModuleList([nn.Conv1d(h, h, k, padding=(k // 2) * (2 ** i), dilation=2 ** i) for i in range(layers)])
        self.out = nn.Conv1d(h, 2, 1)
        self.drop = nn.Dropout(drop)

    def forward(self, x):  # x [B, D, T]
        h = self.inp(x)
        for b in self.blocks:
            h = h + self.drop(torch.relu(b(h)))
        return self.out(h)  # logits [B, 2, T]


def fit(train_vids, models, epochs=60, lr=1e-3, wd=1e-3, h=128, layers=4, seed=0, pos_w=3.0):
    torch.manual_seed(seed)
    np.random.seed(seed)
    X = {v: feats(v, models) for v in train_vids}
    Y = {v: targets(len(X[v]), train_vids[v]["refs"]) for v in train_vids}
    d_in = next(iter(X.values())).shape[1]
    mu = np.concatenate(list(X.values())).mean(0)
    sd = np.concatenate(list(X.values())).std(0) + 1e-6
    net = TCN(d_in, h, layers).to(DEV)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=wd)
    vids = list(train_vids)
    for ep in range(epochs):
        net.train()
        np.random.shuffle(vids)
        for v in vids:
            x = torch.tensor(((X[v] - mu) / sd).T[None], device=DEV)
            y = torch.tensor(Y[v].T[None], device=DEV)
            logit = net(x)
            w = 1 + pos_w * y
            loss = (nn.functional.binary_cross_entropy_with_logits(logit, y, reduction="none") * w).mean()
            opt.zero_grad(); loss.backward(); opt.step()
    net.eval()
    return dict(net=net, mu=mu, sd=sd, models=models)


@torch.no_grad()
def predict(model, vid):
    x = feats(vid, model["models"])
    p = torch.sigmoid(model["net"](torch.tensor(((x - model["mu"]) / model["sd"]).T[None], device=DEV)))[0].cpu().numpy()
    return p  # [2, T]


STRENGTH = {
    "action": lambda p: p[0],
    "object": lambda p: p[1],
    "max": lambda p: np.maximum(p[0], p[1]),
    "mean": lambda p: (p[0] + p[1]) / 2,
    "obj_first": lambda p: p[1] + 0.5 * p[0],
}
