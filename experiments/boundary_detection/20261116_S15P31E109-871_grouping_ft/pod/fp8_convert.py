"""합친 bf16 27B를 운영 모델(Qwen/Qwen3.5-27B-FP8)과 같은 꼴로 바꾼다(S15P31E109-793 A100 마디).

공식 FP8 폴더를 틀로 쓴다: 공식에 `<이름>_scale_inv`가 있는 가중치만 128x128 블록 FP8(e4m3)로 바꾸고,
나머지는 합친 모델 값을 공식과 같은 dtype으로 옮긴다. `mtp.*`(다음 토큰 예측 보조층)는 합친 모델에 없으므로 공식 값을 그대로 쓴다.
설정·토크나이저 파일은 공식 폴더 것을 복사한다(양자화 설정 포함). 이름·모양이 하나라도 다르면 멈춘다.
--check-base <원본 bf16 폴더>: 같은 방법으로 원본을 바꿨을 때 공식 FP8과 얼마나 같은지 먼저 재서 출력한다(변환 방식 점검).

python fp8_convert.py <합친 bf16> <공식 FP8> <출력> [--check-base <원본 bf16>]
"""
import json, pathlib, shutil, sys

import torch
from safetensors import safe_open
from safetensors.torch import save_file

FMAX = 448.0
B = 128


def quant(w, scale_dtype):
    w = w.to(device="cuda" if torch.cuda.is_available() else "cpu", dtype=torch.float32)
    o, i = w.shape
    po, pi = (-o) % B, (-i) % B
    wp = torch.nn.functional.pad(w, (0, pi, 0, po))
    blk = wp.view((o + po) // B, B, (i + pi) // B, B)
    s = (blk.abs().amax(dim=(1, 3)) / FMAX).clamp(min=1e-12)
    q = (blk / s[:, None, :, None]).clamp(-FMAX, FMAX).to(torch.float8_e4m3fn).view(o + po, i + pi)[:o, :i].contiguous()
    return q.cpu(), s.to(scale_dtype).cpu()


class Dir:
    def __init__(self, d):
        self.d = pathlib.Path(d)
        idx = self.d / "model.safetensors.index.json"
        self.map = json.loads(idx.read_text())["weight_map"] if idx.exists() else {k: "model.safetensors" for k in self._keys("model.safetensors")}
        self.h = {}

    def _keys(self, f):
        with safe_open(self.d / f, "pt") as h:
            return list(h.keys())

    def get(self, k):
        f = self.map[k]
        if f not in self.h:
            self.h[f] = safe_open(self.d / f, "pt")
        return self.h[f].get_tensor(k)


def check(base, off):
    rep = []
    for k in [k for k in off.map if k.endswith("_scale_inv") and (".layers.0." in k or ".layers.3." in k) and k.startswith("model.")][:6]:
        wk = k[: -len("_scale_inv")]
        q, s = quant(base.get(wk), off.get(k).dtype)
        oq, os_ = off.get(wk), off.get(k)
        assert q.shape == oq.shape and s.shape == os_.shape, (wk, q.shape, oq.shape, s.shape, os_.shape)
        same = (q.view(torch.uint8) == oq.view(torch.uint8)).float().mean().item()
        rel = ((s.float() - os_.float()).abs() / os_.float().abs().clamp(min=1e-12)).max().item()
        rep.append(dict(key=wk, same_fp8_bytes=round(same, 4), scale_max_rel_diff=rel))
    return rep


def main():
    merged, off, out = Dir(sys.argv[1]), Dir(sys.argv[2]), pathlib.Path(sys.argv[3])
    if "--check-base" in sys.argv:
        rep = check(Dir(sys.argv[sys.argv.index("--check-base") + 1]), off)
        print(json.dumps({"check_base": rep}), flush=True)
        if min(r["same_fp8_bytes"] for r in rep) < 0.95:
            sys.exit("원본으로 재현한 FP8이 공식과 95% 미만 일치 — 변환 방식이 다르다")
    out.mkdir(parents=True, exist_ok=False)
    keys = list(off.map)
    missing = [k for k in keys if not k.startswith("mtp.") and not k.endswith("_scale_inv") and k not in merged.map]
    extra = [k for k in merged.map if k not in off.map]
    if missing:
        sys.exit(f"합친 모델에 없는 이름 {len(missing)}개: {missing[:5]}")
    wmap, shard, size, n, stats = {}, {}, 0, 0, dict(quantized=0, copied=0, mtp_from_official=0, extra_in_merged=len(extra))

    def flush():
        nonlocal shard, size, n
        if shard:
            n += 1
            name = f"model-{n:05d}.safetensors"
            save_file(shard, str(out / name), metadata={"format": "pt"})
            for k in shard:
                wmap[k] = name
            shard, size = {}, 0

    for k in keys:
        if k.endswith("_scale_inv"):
            continue
        ref = off.get(k)
        if k.startswith("mtp."):
            t = {k: ref}; stats["mtp_from_official"] += 1
            if k + "_scale_inv" in off.map:
                t[k + "_scale_inv"] = off.get(k + "_scale_inv")
        elif k + "_scale_inv" in off.map:
            sref = off.get(k + "_scale_inv")
            q, s = quant(merged.get(k), sref.dtype)
            assert q.shape == ref.shape and s.shape == sref.shape, (k, q.shape, ref.shape, s.shape, sref.shape)
            t = {k: q, k + "_scale_inv": s}; stats["quantized"] += 1
        else:
            w = merged.get(k)
            assert w.shape == ref.shape, (k, w.shape, ref.shape)
            t = {k: w.to(ref.dtype)}; stats["copied"] += 1
        for kk, v in t.items():
            shard[kk] = v; size += v.numel() * v.element_size()
        if size > 4 * 2**30:
            flush()
    flush()
    (out / "model.safetensors.index.json").write_text(json.dumps({"metadata": {"total_size": 0}, "weight_map": wmap}, indent=1))
    for x in off.d.iterdir():
        if x.is_file() and not x.name.endswith(".safetensors") and x.name != "model.safetensors.index.json":
            shutil.copy(x, out / x.name)
    stats["extra_names_sample"] = extra[:5]
    (out / "convert_report.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
    print(json.dumps(stats, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
