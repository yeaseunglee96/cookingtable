"""New S1 methods chosen from Track A errors (cook-step boundaries barely beat random with visual-change features).

Hypothesis: a cook-step boundary is a change of *what is being done*, not of how much the frame moves. So model the
cooking state directly and use its change.
  S11_state_stack  per-second HGB "is cooking" classifier (R4 state) on the S5 features with a +-4 s context window;
                   inner-fold OOF state probabilities -> |delta p| over 1/2/4/8 s windows appended to the S5 boundary
                   features (same stacking discipline as bench S4: test folds never seen).
  S12_tcn          small dilated temporal conv net (MS-TCN-style single stage, 6 layers, 64 ch) over the whole clip
                   sequence of S5 features; two heads: boundary (Gaussian-smoothed target, sigma 1 s) and cooking state.
                   Decoder threshold from inner 4-fold OOF like every supervised bench method.
Both register into bench.METHODS and run through run_track.py-style bench.run (same folds, matching, outputs).
Usage: python methods_v2.py --labels data/context_labels_R4.json --tag R4_v2 --methods S11_state_stack,S12_tcn
"""
import torch  # noqa: F401  first: on this Windows PC torch DLLs fail to load after sklearn/cv2
import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))

import bench  # noqa: E402

STATE = {}  # clip id -> per-second cooking state (-1 unlabeled), filled from the R4 label file


def load_state(path):
    for c in json.loads(Path(path).read_text('utf-8'))['clips']:
        n = max(c['labeled_samples']) + 1
        s = np.full(n, -1, np.int8)
        s[c['labeled_samples']] = c['r4_cook']
        STATE[c['clip_sha256']] = s


def state_of(c):
    s = np.full(len(c['emb']), -1, np.int8)
    v = STATE[c['id']]
    s[:min(len(s), len(v))] = v[:len(s)]
    return s


def window(X, k=4):
    """Mean of features over [t-k, t+k] and the left/right halves: what is happening around t."""
    cs = np.vstack([np.zeros((1, X.shape[1])), np.cumsum(X, 0)])
    n = len(X)
    idx = np.arange(n)
    lo, hi = np.maximum(0, idx - k), np.minimum(n, idx + k + 1)
    return (cs[hi] - cs[lo]) / (hi - lo)[:, None]


def delta_cols(p):
    n = len(p)
    cs = np.r_[0, np.cumsum(p)]
    cols = []
    for k in (1, 2, 4, 8):
        i = np.arange(n)
        a, b = np.maximum(0, i - k), np.minimum(n, i + k)
        left = np.where(i > a, (cs[i] - cs[a]) / np.maximum(1, i - a), p)
        right = (cs[b] - cs[i]) / np.maximum(1, b - i)
        cols += [np.abs(right - left), right - left]
    return np.column_stack(cols + [p])


def s11_state_stack():
    hgb = bench.make_model('hgb')

    def m(train, test, ctx):
        E = np.vstack([c['emb'][c['cand']] for c in train])
        pca = bench.PCA(16, random_state=bench.SEED).fit(E)
        base = {c['id']: bench.frame_features(c, pca, motion=True) for c in train + test}
        sx = {k: np.column_stack([v, window(v)]) for k, v in base.items()}

        def fit_state(clips):
            X = np.vstack([sx[c['id']][state_of(c) >= 0] for c in clips])
            y = np.concatenate([state_of(c)[state_of(c) >= 0] for c in clips])
            return hgb().fit(X, y)

        origs = sorted({c['original'] for c in train})
        rng = np.random.default_rng(bench.SEED + 7); rng.shuffle(origs)
        inner = {o: i % 4 for i, o in enumerate(origs)}
        p = {}
        for k in range(4):
            mdl = fit_state([c for c in train if inner[c['original']] != k])
            p.update({c['id']: mdl.predict(sx[c['id']]) for c in train if inner[c['original']] == k})
        mdl = fit_state(train)
        p.update({c['id']: mdl.predict(sx[c['id']]) for c in test})
        feats = {k: np.column_stack([base[k], delta_cols(p[k])]) for k in base}

        def fit(clips):
            X = np.vstack([feats[c['id']][c['cand']] for c in clips])
            y = np.concatenate([c['y'][c['cand']] for c in clips])
            return hgb().fit(X, y)

        oof = {}
        for k in range(4):  # same inner split: the state probs of these clips are themselves OOF
            mdl2 = fit([c for c in train if inner[c['original']] != k])
            oof.update({c['id']: mdl2.predict(feats[c['id']]) for c in train if inner[c['original']] == k})
        mdl2 = fit(train)
        sc = {c['id']: mdl2.predict(feats[c['id']]) for c in test}
        (thr, dist), f = bench.fit_decoder(train, oof)
        ctx.setdefault('scores', {}).update(sc)
        ctx.setdefault('state_probs', {}).update({c['id']: p[c['id']] for c in test})
        return {c['id']: bench.peaks(sc[c['id']], c['cand'], thr, dist) for c in test}, dict(threshold=thr, min_distance=dist, inner_oof_f1=f)
    return m


class TCN(torch.nn.Module):
    def __init__(self, d, ch=64, layers=6, drop=0.3):
        super().__init__()
        nn = torch.nn
        self.inp = nn.Conv1d(d, ch, 1)
        self.blocks = nn.ModuleList([nn.Conv1d(ch, ch, 3, padding=2 ** i, dilation=2 ** i) for i in range(layers)])
        self.mix = nn.ModuleList([nn.Conv1d(ch, ch, 1) for _ in range(layers)])
        self.drop = nn.Dropout(drop)
        self.head = nn.Conv1d(ch, 2, 1)  # 0 boundary, 1 cooking state

    def forward(self, x):
        h = self.inp(x)
        for b, m in zip(self.blocks, self.mix):
            h = h + self.drop(m(torch.relu(b(h))))
        return self.head(h)


def s12_tcn(epochs=60, seed=0):
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'

    def targets(c):
        y = np.zeros(len(c['emb']), np.float32)
        for r in c['refs']:
            i = np.arange(len(y))
            y = np.maximum(y, np.exp(-0.5 * (i - r) ** 2))  # sigma 1 s: +-1 s neighbours ~0.6, the evaluator's tolerance
        return y

    def train_net(clips, feats, mu, sd):
        torch.manual_seed(seed)
        net = TCN(feats[clips[0]['id']].shape[1]).to(dev)
        opt = torch.optim.Adam(net.parameters(), 1e-3, weight_decay=1e-4)
        data = []
        for c in clips:
            x = torch.tensor(((feats[c['id']] - mu) / sd).T[None], dtype=torch.float32, device=dev)
            yb = torch.tensor(targets(c)[None], device=dev)
            st = state_of(c)
            ys = torch.tensor(np.maximum(st, 0)[None], dtype=torch.float32, device=dev)
            data.append((x, yb, torch.tensor(c['cand'][None], device=dev), ys, torch.tensor((st >= 0)[None], device=dev)))
        pos = np.mean([c['y'][c['cand']].mean() for c in clips])
        pw = torch.tensor((1 - pos) / max(pos, 1e-3), device=dev)
        for _ in range(epochs):
            net.train()
            for j in np.random.default_rng(seed + _).permutation(len(data)):
                x, yb, mb, ys, ms = data[j]
                o = net(x)
                lb = torch.nn.functional.binary_cross_entropy_with_logits(o[:, 0], yb, pos_weight=pw, reduction='none')
                ls = torch.nn.functional.binary_cross_entropy_with_logits(o[:, 1], ys, reduction='none')
                loss = (lb * mb).sum() / mb.sum().clamp(min=1) + 0.5 * (ls * ms).sum() / ms.sum().clamp(min=1)
                opt.zero_grad(); loss.backward(); opt.step()
        net.eval()
        return net

    def predict(net, c, feats, mu, sd):
        with torch.no_grad():
            x = torch.tensor(((feats[c['id']] - mu) / sd).T[None], dtype=torch.float32, device=dev)
            return torch.sigmoid(net(x)[0, 0]).cpu().numpy()

    def m(train, test, ctx):
        E = np.vstack([c['emb'][c['cand']] for c in train])
        pca = bench.PCA(16, random_state=bench.SEED).fit(E)
        feats = {c['id']: bench.frame_features(c, pca, motion=True) for c in train + test}
        A = np.vstack([feats[c['id']] for c in train])
        mu, sd = A.mean(0), A.std(0) + 1e-6
        origs = sorted({c['original'] for c in train})
        rng = np.random.default_rng(bench.SEED + 1); rng.shuffle(origs)
        inner = {o: i % 4 for i, o in enumerate(origs)}
        oof = {}
        for k in range(4):
            net = train_net([c for c in train if inner[c['original']] != k], feats, mu, sd)
            oof.update({c['id']: predict(net, c, feats, mu, sd) for c in train if inner[c['original']] == k})
        net = train_net(train, feats, mu, sd)
        sc = {c['id']: predict(net, c, feats, mu, sd) for c in test}
        (thr, dist), f = bench.fit_decoder(train, oof)
        ctx.setdefault('scores', {}).update(sc)
        return {c['id']: bench.peaks(sc[c['id']], c['cand'], thr, dist) for c in test}, dict(threshold=thr, min_distance=dist, inner_oof_f1=f,
                                                                                         params=sum(p.numel() for p in net.parameters()))
    return m


def clip_cols(c, pca):
    """CLIP (extract_clip.py) PCA16 + cosine change over 1/2/4 s windows, same construction as bench change curves."""
    with np.load(HERE / 'data/clip' / f"{c['id']}.npz", allow_pickle=False) as z:
        e = z['emb'][:len(c['emb'])]
    n = len(e)
    cs = np.vstack([np.zeros((1, e.shape[1])), np.cumsum(e, 0)])
    i = np.arange(n)
    cols = [pca.transform(e)]
    for k in (1, 2, 4):
        a, b = np.maximum(0, i - k), np.minimum(n, i + k)
        left = np.where((i > a)[:, None], (cs[i] - cs[a]) / np.maximum(1, i - a)[:, None], e)
        right = (cs[b] - cs[i]) / np.maximum(1, b - i)[:, None]
        cols.append(bench.cosd(left, right)[:, None])
    return np.column_stack(cols)


def s14_clip():
    """S14: S5 features + CLIP semantic change. probe_repr.py predicts no gain (CLIP cook-state AUC 0.60-0.65); run to confirm."""
    hgb = bench.make_model('hgb')

    def m(train, test, ctx):
        pca = bench.PCA(16, random_state=bench.SEED).fit(np.vstack([c['emb'][c['cand']] for c in train]))
        ce = np.vstack([np.load(HERE / 'data/clip' / f"{c['id']}.npz")['emb'][:len(c['emb'])][c['cand']] for c in train])
        pc = bench.PCA(16, random_state=bench.SEED).fit(ce)
        feats = {c['id']: np.column_stack([bench.frame_features(c, pca, motion=True), clip_cols(c, pc)]) for c in train + test}

        def fit(clips):
            return hgb().fit(np.vstack([feats[c['id']][c['cand']] for c in clips]), np.concatenate([c['y'][c['cand']] for c in clips]))

        origs = sorted({c['original'] for c in train}); rng = np.random.default_rng(bench.SEED + 1); rng.shuffle(origs)
        inner = {o: i % 4 for i, o in enumerate(origs)}
        oof = {}
        for k in range(4):
            mdl = fit([c for c in train if inner[c['original']] != k])
            oof.update({c['id']: mdl.predict(feats[c['id']]) for c in train if inner[c['original']] == k})
        mdl = fit(train)
        sc = {c['id']: mdl.predict(feats[c['id']]) for c in test}
        (thr, dist), f = bench.fit_decoder(train, oof)
        ctx.setdefault('scores', {}).update(sc)
        return {c['id']: bench.peaks(sc[c['id']], c['cand'], thr, dist) for c in test}, dict(threshold=thr, min_distance=dist, inner_oof_f1=f)
    return m


bench.METHODS.update({'S11_state_stack': s11_state_stack(), 'S12_tcn': s12_tcn(), 'S14_clip': s14_clip()})

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--labels', required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--methods', required=True)
    a = ap.parse_args()
    load_state(HERE / 'data/context_labels_R4.json')  # cooking state is the same per-second label for every track
    bench.LABELS = str((HERE / a.labels).resolve())
    bench.run('primary', a.methods.split(','), a.tag)
    (HERE / 'runs').mkdir(exist_ok=True)
    shutil.move(str(PREV / 'runs' / f'{a.tag}.json'), str(HERE / 'runs' / f'{a.tag}.json'))
