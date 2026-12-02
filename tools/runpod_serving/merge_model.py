"""latest.json의 재료 모델이 볼륨에 없으면 어댑터를 기본 2B에 합쳐 저장한다(포드 안, 처음 한 번).

합치는 방식은 마디 1-다-3·4-2·4-3의 `merge_adapter.py`와 같다(PeftModel → merge_and_unload → bf16 save_pretrained).
다른 점은 기본 모델을 HF 캐시 이름이 아니라 볼륨의 스냅샷 폴더 경로로 읽는 것뿐이다(다른 폴더에 잠금 파일을 쓰지 않으려고).

python merge_model.py --latest <latest.json> --vol /workspace
"""
import argparse, hashlib, json, pathlib, shutil, time

FALLBACK_ROOT = "/root/serving_fallback"   # 볼륨에 못 쓸 때만. launch.py와 같은 값


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--latest", required=True); ap.add_argument("--vol", default="/workspace")
    a = ap.parse_args()
    L = json.loads(pathlib.Path(a.latest).read_text(encoding="utf-8"))
    S = L["stages"]["ingredient_pick"]
    vol = pathlib.Path(a.vol)
    out = vol / S["model"]["volume_path"]
    if (out / "merge_report.json").exists():
        print("already merged", out, flush=True); return
    base = vol / L["base_model"]["volume_path"]
    adapter = vol / S["adapter"]["volume_path"]
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import PeftModel
    t0 = time.monotonic()
    tmp = out.with_name(out.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    proc = AutoProcessor.from_pretrained(base)
    m0 = Qwen3_5ForConditionalGeneration.from_pretrained(base, torch_dtype=torch.bfloat16, device_map="cuda")
    m = PeftModel.from_pretrained(m0, adapter)
    n_lora = sum(1 for n, _ in m.named_parameters() if "lora_A" in n)
    n_vis = sum(1 for n, _ in m.named_parameters() if "lora_A" in n and "visual" in n)
    m = m.merge_and_unload()
    try:
        tmp.mkdir(parents=True)
        m.save_pretrained(tmp, safe_serialization=True); proc.save_pretrained(tmp)
    except Exception as e:   # 볼륨 쿼터 초과는 OSError가 아니라 SafetensorError로 온다
        # 볼륨이 가득 차면(Disk quota exceeded) 볼륨의 반쯤 쓴 파일을 지우고 포드 디스크(FALLBACK_ROOT)에 저장한다.
        # 이 경우 합친 모델은 포드를 지우면 사라진다. launch.py가 이 경로를 대신 쓴다.
        print("volume save failed:", e, flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
        out = pathlib.Path(FALLBACK_ROOT) / S["model"]["volume_path"]
        tmp = out.with_name(out.name + ".partial")
        shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
        m.save_pretrained(tmp, safe_serialization=True); proc.save_pretrained(tmp)
    files = {p.name: dict(bytes=p.stat().st_size, sha256=sha256(p)) for p in sorted(tmp.iterdir()) if p.is_file()}
    rep = dict(saved_to=str(out), on_volume=str(out).startswith(str(vol)), base=str(L["base_model"]), adapter=S["adapter"]["volume_path"], adapter_sha256=sha256(adapter / "adapter_model.safetensors"),
               lora_modules=n_lora, lora_visual_modules=n_vis, merge_s=round(time.monotonic() - t0, 1), dtype="bfloat16",
               total_bytes=sum(v["bytes"] for v in files.values()), files=files,
               at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    (tmp / "merge_report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    tmp.rename(out)
    print(json.dumps(rep), flush=True)   # 포드 디스크에 저장한 경우에도 해시가 볼륨 로그(merge.log)에 남게 전부 출력


if __name__ == "__main__":
    main()
