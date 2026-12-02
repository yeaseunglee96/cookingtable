"""501 채점. 499 eval_2b의 결합식(lfuse)·개발 곡선·잠금·부트스트랩을 그대로 부르고, 갈래 라벨만 이 폴더 runs/에서 읽는다. 모델 호출 없음.

python eval_501.py convert <pod_out_dir>   # read_*/<갈래>.jsonl → runs/<갈래>/<영상>/labels.json
python eval_501.py dev <갈래...>            # 개발 23편 lfuse 곡선 → runs/dev_<갈래>.json, 화면 출력
python eval_501.py locked <선언.json>       # 잠금 35편 1회 → runs/locked_<선언>.json (499 locked() 그대로)
"""
import json, os, pathlib, sys

if os.environ.get("CPU_TEXT"):   # 로컬 GPU가 없을 때: 375 zeroshot의 CLIP 문장 임베딩을 CPU로(원본 파일은 고치지 않음, 같은 가중치)
    import torch, open_clip
    torch.Tensor.cuda = lambda self, *a, **k: self
    _cm = open_clip.create_model_and_transforms
    open_clip.create_model_and_transforms = lambda *a, **k: _cm(*a, **dict(k, device="cpu"))

HERE = pathlib.Path(__file__).resolve().parent
P499 = HERE.parent / "20261107_ek100_2b_reading"
sys.path.insert(0, str(P499))
import eval_2b as E  # noqa: E402
lab = E.lab


def register():
    for d in (HERE / "runs").iterdir() if (HERE / "runs").exists() else []:
        if d.is_dir():
            lab.LUNA_RUNS[d.name] = [(f"{HERE.name}/runs", (d.name,))]


def chg_fields(r):
    import re
    m = re.search(r"\{\s*\"frames\"\s*:\s*\[.*\]\s*\}", r.get("retry_text") or r.get("text") or "", re.S)
    try:
        fr = json.loads(m.group(0))["frames"] if m else []
    except Exception:
        return {}
    return {x["id"]: {k: bool(x[k]) for k in ("new_object", "new_action") if k in x} for x in fr if isinstance(x, dict) and isinstance(x.get("id"), int)}


def convert(pod_out):
    stats = {}
    for p in pathlib.Path(pod_out).glob("read_*/*.jsonl"):
        arm, by, fail = p.stem, {}, 0
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if not r["ok"]:
                fail += 1; continue
            extra = chg_fields(r)   # 등록 E: 원문 JSON에서 new_object·new_action을 되살린다(파서는 이 두 필드를 버림)
            for i, row in enumerate(r["rows"]):
                by.setdefault(r["clip"], []).append(dict(t=int(row["t"]), verb=(row.get("verb") or "").strip().lower() or "none",
                                                         object=(row.get("object") or "").strip().lower(), desc=row.get("state") or "", visibility=row.get("visibility"),
                                                         **extra.get(i + 1, {})))
        for v, rows in by.items():
            d = HERE / "runs" / arm / v; d.mkdir(parents=True, exist_ok=True)
            (d / "labels.json").write_text(json.dumps(sorted(rows, key=lambda x: x["t"]), ensure_ascii=False), encoding="utf-8")
        stats[arm] = dict(videos=len(by), failed_windows=fail)
    print(json.dumps(stats, indent=1))
    old = json.loads((HERE / "runs" / "convert_stats.json").read_text(encoding="utf-8")) if (HERE / "runs" / "convert_stats.json").exists() else {}
    (HERE / "runs" / "convert_stats.json").write_text(json.dumps({**old, **stats}, indent=1), encoding="utf-8")


def dev(arms):
    register()
    data = lab.dataset("dev")
    out = {}
    for k in arms:
        for m in ("lfuse", "only"):
            name = f"{m}:{k}"
            s, c = lab.curve({v: E.method(name)(v) for v in data}, data)
            out[name] = dict(summary=s, curve=c)
            print(name, s, flush=True)
    (HERE / "runs" / f"dev_{'_'.join(arms)}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def locked(decl):
    register()
    E.HERE = HERE   # 선언 파일 읽기·결과 쓰기를 이 폴더로(채점 함수는 그대로)
    E.locked(decl)


if __name__ == "__main__":
    {"convert": lambda: convert(sys.argv[2]), "dev": lambda: dev(sys.argv[2:]), "locked": lambda: locked(sys.argv[2])}[sys.argv[1]]()
