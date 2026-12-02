#!/usr/bin/env bash
# 9차(D24·D25): 2B 요리 관문(172판), 지금 LoRA 34편 BF16·FP8 448px 판독. 볼륨의 s15p31e109-yte2e-run9/ 아래에만 쓴다. 회사 원본(company15/originals)·이전 장면·모델·어댑터는 읽기만.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-yte2e-run9}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/yte2e
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/out/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-45} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-yte2e-run3/code/. $W/
cp -r $R/code/. $W/
for t in /workspace/s15p31e109-yte2e/frames.tar /workspace/s15p31e109-yte2e-run2/frames.tar /workspace/s15p31e109-yte2e-run3/synthetic_frames.tar; do tar -xf $t -C $W/ 2>/dev/null; done
mark copy_frames_done
python -m pip install -q uv imageio-ffmpeg > /dev/null 2>&1
FF=$(python -c "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())")
# company originals -> 3 s frames, 640 px, named by second (the 435 reader's input format)
python - "$FF" > "$L/company_frames.log" 2>&1 <<'PY'
import json, pathlib, subprocess, sys
ff = sys.argv[1]; W = pathlib.Path("/root/run/yte2e")
man = json.loads((W / "frames_manifest.json").read_text(encoding="utf-8"))["clips"]
for cid, m in man.items():
    if "src" not in m: continue
    d = W / "frames" / cid; d.mkdir(parents=True, exist_ok=True)
    tmp = d / "_f%05d.jpg"
    subprocess.run([ff, "-v", "error", "-y", "-i", m["src"], "-vf", "fps=1/3,scale=640:-2", "-q:v", "3", str(tmp)], check=True)
    for i, f in enumerate(sorted(d.glob("_f*.jpg"))):
        f.rename(d / f"{i * 3:05d}.jpg")
    n = len(list(d.glob("*.jpg")))
    m["seconds"] = min(m["seconds"], 3 * n)   # the fps filter may not emit the last 3 s frame: read only frames that exist
    print(cid, n, m["seconds"], flush=True)
(W / "frames_manifest.json").write_text(json.dumps({"clips": man}, ensure_ascii=False, indent=1), encoding="utf-8")
PY
cp $W/frames_manifest.json $W/out/frames_manifest_effective.json
mark company_frames_rc_$?
timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
mkdir -p $W/gate_sheets; tar -xf $R/gate_sheets.tar -C $W/gate_sheets
timeout 900 python read_gate.py --sheets $W/gate_sheets --prompt gate_prompt.txt --lora /root/ckpt_ep2 --out out/gate > "$L/read_gate.log" 2>&1
mark read_gate_rc_$?
save
FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/frames_manifest.json timeout 1200 python read_yt3.py --width 448 --manifest frames_manifest.json --arms arms_run9b.json --lora /root/ckpt_ep2 --out out > "$L/read_bf16.log" 2>&1
mark read_bf16_rc_$?
save
mkdir -p out_f
FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/frames_manifest.json timeout 1200 python read_yt3.py --width 448 --quant fp8 --manifest frames_manifest.json --arms arms_run9f.json --lora /root/ckpt_ep2 --out out_f > "$L/read_fp8.log" 2>&1
mark read_fp8_rc_$?
cp out_f/lorafp8_orig.jsonl out/ 2>/dev/null; cp out_f/summary.json out/summary_fp8.json 2>/dev/null
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
