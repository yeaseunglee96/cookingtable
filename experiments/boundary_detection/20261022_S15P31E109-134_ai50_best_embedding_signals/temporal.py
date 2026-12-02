import argparse
import copy
import csv
import hashlib
import json
import os
import pathlib
import platform
import random
import subprocess
import time
from datetime import datetime, timezone
import numpy as np
import torch
from scipy.optimize import linear_sum_assignment
from torch import nn
from torch.nn import functional as F

def read(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

def dump(p, x):
    p = pathlib.Path(p)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, p)

def now():
    return datetime.now(timezone.utc).isoformat()

class Head(nn.Module):

    def __init__(self, dim, cfg):
        super().__init__()
        self.input = nn.Conv1d(dim, cfg['width'], 1)
        self.layers = nn.ModuleList([nn.Conv1d(cfg['width'], cfg['width'], 3, padding=d, dilation=d) for d in cfg['dilations']])
        self.output = nn.Conv1d(cfg['width'], 1, 1)

    def forward(self, x):
        h = F.gelu(self.input(x))
        for layer in self.layers:
            h = h + F.gelu(layer(h))
        return self.output(h).squeeze(1)

def normalize(item, arm, mean, std):
    return np.clip((item['x'][arm] - mean) / std, -10, 10).astype(np.float32)

def predict(model, items, arm, mean, std, device):
    model.eval()
    with torch.inference_mode():
        return {i['id']: torch.sigmoid(model(torch.from_numpy(normalize(i, arm, mean, std).T.copy()).unsqueeze(0).to(device)))[0].cpu().numpy() for i in items}

def fit(train, val, arm, seed, cfg, out, device):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    joined = np.concatenate([i['x'][arm][i['mask']] for i in train])
    (mean, std) = (joined.mean(axis=0), np.maximum(joined.std(axis=0), 0.01))
    positive = sum((float(i['y'][i['mask']].sum()) for i in train))
    negative = sum((int(i['mask'].sum()) for i in train)) - positive
    weight = min(30.0, negative / max(positive, 1))
    model = Head(len(mean), cfg).to(device)
    torch.manual_seed(seed + 10000)
    torch.cuda.manual_seed_all(seed + 10000)
    for layer in [*model.layers, model.output]:
        layer.reset_parameters()
    common_init = hashlib.sha256(b''.join((p.detach().cpu().numpy().tobytes() for layer in [*model.layers, model.output] for p in layer.parameters()))).hexdigest()
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg['lr'], weight_decay=cfg['weight_decay'])
    prepared = [(torch.from_numpy(normalize(i, arm, mean, std).T.copy()).to(device), torch.from_numpy(i['y']).to(device), torch.from_numpy(i['mask']).to(device)) for i in train]
    valid = [(torch.from_numpy(normalize(i, arm, mean, std).T.copy()).unsqueeze(0).to(device), torch.from_numpy(i['y']).to(device), torch.from_numpy(i['mask']).to(device)) for i in val]
    w = torch.tensor(weight, device=device)
    rng = np.random.default_rng(seed)
    order = hashlib.sha256()
    (history, best, best_state) = ([], float('inf'), None)
    start = time.perf_counter()
    for step in range(1, cfg['steps'] + 1):
        model.train()
        (xs, ys, masks) = ([], [], [])
        for _ in range(cfg['batch']):
            number = int(rng.integers(len(prepared)))
            (x, y, m) = prepared[number]
            begin = int(rng.integers(max(1, x.shape[1] - cfg['crop_samples'] + 1)))
            order.update(f'{number}:{begin};'.encode())
            end = begin + cfg['crop_samples']
            pad = max(0, end - len(y))
            xs.append(F.pad(x[:, begin:end], (0, pad)))
            ys.append(F.pad(y[begin:end], (0, pad)))
            masks.append(F.pad(m[begin:end], (0, pad)))
        (logits, targets, m) = (model(torch.stack(xs)), torch.stack(ys), torch.stack(masks))
        loss = (F.binary_cross_entropy_with_logits(logits, targets, pos_weight=w, reduction='none') * m).sum() / m.sum().clamp_min(1)
        assert torch.isfinite(loss)
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), cfg['gradient_clip'])
        optimizer.step()
        if step % cfg['validation_every'] == 0:
            model.eval()
            with torch.inference_mode():
                values = [float(F.binary_cross_entropy_with_logits(model(x)[0][m], y[m], pos_weight=w).cpu()) for (x, y, m) in valid]
            value = float(np.mean(values))
            history.append(dict(step=step, train_crop_loss=float(loss.detach().cpu()), validation_bce=value))
            if value < best:
                (best, best_step) = (value, step)
                best_state = {k: v.detach().cpu().clone() for (k, v) in model.state_dict().items()}
    model.load_state_dict(best_state)
    model.eval()
    out.mkdir(parents=True)
    torch.save(dict(state_dict=best_state, mean=mean, std=std), out / 'best.pt')
    receipt = dict(arm=arm, seed=seed, steps=cfg['steps'], best_step=best_step, best_validation_bce=best, history=history, parameters=sum((p.numel() for p in model.parameters())), input_dim=len(mean), train_ids=[i['id'] for i in train], validation_ids=[i['id'] for i in val], positive_weight=weight, sample_order_sha256=order.hexdigest(), elapsed_seconds=time.perf_counter() - start, shared_initial_weights_sha256=common_init, checkpoint_sha256=sha(out / 'best.pt'), device=device)
    dump(out / 'receipt.json', receipt)
    return (model, mean, std, receipt)

def candidates(times, score, duration, rate):
    interior = np.flatnonzero((times > 0) & (times < duration))
    interior = interior[(interior > 0) & (interior < len(score) - 1)]
    peaks = interior[(score[interior] >= score[interior - 1]) & (score[interior] > score[interior + 1])]
    rank = lambda a: sorted(a, key=lambda j: (-float(score[j]), float(times[j])))
    ordered = list(dict.fromkeys(rank(peaks) + rank(interior)))
    k = round(rate * duration / 60)
    return np.sort(times[ordered[:k]])

def counts(pred, ref, tol):
    if not len(pred) or not len(ref):
        return (0, len(pred), len(ref))
    distance = np.abs(pred[:, None] - ref[None, :])
    cost = np.where(distance <= tol + 1e-09, distance / (tol + 1) / (max(distance.shape) + 1), 1.0)
    (a, b) = linear_sum_assignment(cost)
    tp = int(np.sum(distance[a, b] <= tol + 1e-09))
    return (tp, len(pred) - tp, len(ref) - tp)

def metric(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn, precision=tp / max(1, tp + fp), recall=tp / max(1, tp + fn), f1=2 * tp / max(1, 2 * tp + fp + fn))
