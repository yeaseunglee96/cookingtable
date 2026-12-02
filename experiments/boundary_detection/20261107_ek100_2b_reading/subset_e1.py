"""추가 등록 5 탐색(호출 없음): 고정 시점 개발 11구간에서 판독 밀도(1초 vs 3초) 비교. → runs/subset_e1_dev.json"""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_2b as e  # noqa: E402
import lab  # noqa: E402
data = {v: x for v, x in lab.dataset("dev").items() if "_s" in v}
out = {}
for name in ["base"] + [f"{m}:{k}" for k in ("b120f", "luna_e3", "sonnet_app", "sonnet_single", "sonnet_single_e1", "lora_e3", "lora_e1") for m in ("lfuse", "only")]:
    fn = e.method(name)
    s, _ = lab.curve({v: fn(v) for v in data}, data)
    out[name] = s; print(name, s, flush=True)
(HERE / "runs" / "subset_e1_dev.json").write_text(json.dumps(dict(videos=len(data), results=out), ensure_ascii=False, indent=1), encoding="utf-8")
