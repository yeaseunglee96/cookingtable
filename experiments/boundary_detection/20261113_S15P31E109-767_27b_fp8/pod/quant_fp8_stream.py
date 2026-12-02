"""마디 4-25(S15P31E109-767) 예비 길: 합친 bf16 27B를 공개 판 `Qwen/Qwen3.5-27B-FP8`과 같은 꼴의 8비트(FP8 e4m3, 128×128 묶음마다 배율 하나) 파일로
CPU에서 조각 파일 하나씩 바꿔 저장한다(GPU·큰 메모리 불필요). vLLM이 `--quantization fp8`(올리면서 바꾸기)로 48GB급에 못 올릴 때만 쓴다.

어떤 무게를 8비트로 바꾸나: 공개 FP8 판의 색인(model.safetensors.index.json, 2026-11-13 내려받아 확인)에 `weight_scale_inv`가 있는 것과 같은 무리다.
  model.language_model.layers.N.{self_attn.{q,k,v,o}_proj, linear_attn.{in_proj_qkv, in_proj_z, out_proj}, mlp.{gate,up,down}_proj}.weight
  mtp.layers.N.{self_attn.{q,k,v,o}_proj, mlp.{gate,up,down}_proj}.weight
나머지(사진 인코더 visual, embed_tokens, lm_head, in_proj_a/b, conv1d, mtp.fc, 정규화)는 bf16 그대로 둔다(공개 판의 modules_to_not_convert와 같은 무리).
바꾸는 식: 무게 [출력, 입력]을 128×128 묶음으로 나눠 묶음마다 s = max|w| / 448, q = round_to_e4m3(w / s), `<이름>_scale_inv` = s (float32, [ceil(출력/128), ceil(입력/128)]).
되돌리면 w ≈ q × s. config.json에 공개 판과 같은 quantization_config(quant_method fp8, activation_scheme dynamic, weight_block_size [128,128])를 넣는다.
python quant_fp8_stream.py <합친 bf16 폴더> <저장 폴더>
"""
import json, pathlib, re, shutil, sys, time

import torch
from safetensors.torch import load_file, save_file

src, out = map(pathlib.Path, sys.argv[1:3])
B = 128
PAT = re.compile(r"^(model\.language_model\.layers\.\d+\.(self_attn\.(q|k|v|o)_proj|linear_attn\.(in_proj_qkv|in_proj_z|out_proj)|mlp\.(gate|up|down)_proj)"
                 r"|mtp\.layers\.\d+\.(self_attn\.(q|k|v|o)_proj|mlp\.(gate|up|down)_proj))\.weight$")


def q8(w):
    o, i = w.shape
    po, pi = (-o) % B, (-i) % B
    x = torch.nn.functional.pad(w.float(), (0, pi, 0, po))
    x = x.view((o + po) // B, B, (i + pi) // B, B)
    s = x.abs().amax(dim=(1, 3), keepdim=True).clamp(min=1e-12) / 448.0
    q = (x / s).clamp(-448, 448).to(torch.float8_e4m3fn)
    q = q.view(o + po, i + pi)[:o, :i].contiguous()
    return q, s.view((o + po) // B, (i + pi) // B).contiguous()


t0 = time.monotonic()
out.mkdir(parents=True, exist_ok=True)
idx = json.loads((src / "model.safetensors.index.json").read_text())
wm, n_q, not_conv = {}, 0, set()
for shard in sorted(set(idx["weight_map"].values())):
    t = load_file(str(src / shard)); o = {}
    for name, w in t.items():
        if PAT.match(name) and w.dim() == 2:
            q, s = q8(w); o[name] = q; o[name + "_scale_inv"] = s; wm[name + "_scale_inv"] = shard; n_q += 1
        else:
            o[name] = w
            if name.endswith(".weight") and w.dim() >= 2:
                not_conv.add(name[:-len(".weight")])
        wm[name] = shard
    save_file(o, str(out / shard), metadata={"format": "pt"})
    print(shard, len(t), n_q, f"{time.monotonic() - t0:.0f}s", flush=True)
    del t, o
for x in src.iterdir():
    if x.is_file() and not x.name.endswith(".safetensors") and x.name not in ("model.safetensors.index.json", "config.json"):
        shutil.copy(x, out / x.name)
idx["weight_map"] = wm
(out / "model.safetensors.index.json").write_text(json.dumps(idx, indent=1))
cfg = json.loads((src / "config.json").read_text())
cfg["quantization_config"] = dict(quant_method="fp8", activation_scheme="dynamic", weight_per_tensor=False, act_per_tensor=False,
                                  weight_block_size=[B, B], modules_to_not_convert=sorted(not_conv))
(out / "config.json").write_text(json.dumps(cfg, indent=2))
assert n_q > 300, n_q
print(json.dumps(dict(quantized_tensors=n_q, not_converted=len(not_conv), quant_min=round((time.monotonic() - t0) / 60, 2))), flush=True)
