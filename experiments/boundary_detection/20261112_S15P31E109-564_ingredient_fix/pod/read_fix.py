"""마디 1-라: 합친 2B(가지 A 어댑터) 하나로 세 방식을 같은 실행에서 판독한다. Runpod Pod 안에서 실행. 정의는 ../PREREG.md 2절.

python read_fix.py --model <합친 모델> --jobs <jobs.json> --frames <frames 폴더> --out <출력 폴더>

  기준선 bl : LIST(448 최대 25장) → 목록 전체(ingredients+tools) → PICK(1280 1장)            = 1-잠-1 ga와 같은 방식(read_vllm.py와 같은 호출)
  가지 ga2  : 같은 목록 답의 ingredients만 → PICK_ING(1280 1장)
  가지 nb   : FREE_ING(1280 1장, 목록 없음) → 영상별 목록(na_list) → PICK_ING(1280 1장)

출력: list.jsonl, pick_bl.jsonl, pick_ga2.jsonl, free_nb.jsonl, pick_nb.jsonl, lists.json(방식별 영상 목록), summary.json
판독 호출(LLM, SamplingParams, 대화 형식, 사진 여는 법)은 524 pod/read_vllm.py와 같다(온도 0, 생각 끔, 사진은 줄이지 않음).
"""
import argparse, collections as CC, json, pathlib, re, time

HERE = pathlib.Path(__file__).resolve().parent


def parse_obj(text):
    """score_locked.py parse_obj와 같다."""
    if not text:
        return ""
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        try:
            v = json.loads(m.group(0)).get("object")
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            pass
    m = re.search(r'"object"\s*:\s*"([^"]*)"', text)
    return m.group(1).strip().lower() if m else ""


def parse_list(text, keys=("ingredients", "tools")):
    """read_vllm.py parse_list와 같다. keys로 읽을 칸만 고른다(가지 가는 ingredients만)."""
    o = []
    try:
        d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
        for k in keys:
            for x in d.get(k) or []:
                x = str(x).strip().lower()
                if x and x not in o:
                    o.append(x)
    except Exception:
        pass
    return o


def norm_word(w):
    """복수형 정리(PREREG 2-3절): -ies→-y, -oes/-ches/-shes/-sses/-xes→끝 es 뗌, 그 밖 -s(길이 4 이상, -ss 아님)→s 뗌."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    for e in ("oes", "ches", "shes", "sses", "xes"):
        if w.endswith(e):
            return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def name_key(s):
    """같은 이름으로 묶는 열쇠: 소문자, 앞뒤 공백·따옴표·마침표 뗌, 공백 하나로, 낱말마다 복수형 정리. 그 밖의 묶음(비슷한 말)은 하지 않는다."""
    s = re.sub(r"\s+", " ", (s or "").strip().strip("\"'.").lower())
    return " ".join(norm_word(w) for w in s.split(" ")) if s else ""


def na_list(free_names):
    """가지 나의 영상 목록. free_names: 그 영상 구간 순서대로의 자유 답(이름 글자).
    none·other·빈 답은 뺀다. 열쇠(name_key)가 같은 답을 한 이름으로 센다. 구간이 10개 이상이면 두 구간 이상에서 나온 이름만, 10개 미만이면 한 번 나온 이름도 넣는다.
    목록에 적는 글자는 그 열쇠로 묶인 답 가운데 가장 많이 나온 글자(같으면 먼저 나온 것). 순서는 나온 구간 수 많은 순, 같으면 먼저 나온 순."""
    cnt = CC.Counter(); first = {}; spell = CC.defaultdict(CC.Counter); order = {}
    for i, n in enumerate(free_names):
        k = name_key(n)
        if k in ("", "none", "other"):
            continue
        cnt[k] += 1; first.setdefault(k, i); spell[k][n.strip().lower()] += 1
        order.setdefault((k, n.strip().lower()), i)
    need = 2 if len(free_names) >= 10 else 1
    keys = sorted((k for k in cnt if cnt[k] >= need), key=lambda k: (-cnt[k], first[k]))
    return [min(spell[k], key=lambda s: (-spell[k][s], order[(k, s)])) for k in keys]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--jobs", required=True); ap.add_argument("--frames", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    J = json.loads(pathlib.Path(a.jobs).read_text(encoding="utf-8"))
    PR = json.loads(next(q for q in (HERE / "prompts_fix.json", HERE.parent / "prompts_fix.json") if q.exists()).read_text(encoding="utf-8"))
    for k in ("LIST", "PICK"):
        assert J[k] == PR[k], f"{k}가 jobs.json과 다르다"
    FR = pathlib.Path(a.frames)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)

    from PIL import Image
    from vllm import LLM, SamplingParams
    import torch
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=None, max_model_len=8192, limit_mm_per_prompt={"image": 25}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32, tensor_parallel_size=1)
    summ = dict(model=a.model, gpu=torch.cuda.get_device_name(0), engine="vllm", load_s=round(time.monotonic() - t0, 1), arms={})

    def img(w, c, t):
        return Image.open(FR / str(w) / c / f"{t:05d}.jpg").convert("RGB")

    def run(name, jobs, convs, max_tokens):
        t1 = time.monotonic()
        res = llm.chat(convs, SamplingParams(temperature=0, max_tokens=max_tokens), chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
        wall = time.monotonic() - t1
        rows = [dict(j, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids)) for j, r in zip(jobs, res)]
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        summ["arms"][name] = dict(calls=len(rows), wall_s=round(wall, 1), in_tokens=sum(r["in_tokens"] for r in rows), out_tokens=sum(r["out_tokens"] for r in rows))
        print(name, json.dumps(summ["arms"][name]), flush=True)
        (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
        return rows

    def conv(images, text):
        return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in images] + [{"type": "text", "text": text}]}]

    jobs = J["jobs"]
    # 기준선: 목록(448, 최대 25장) → 목록 전체에서 고르기(1280)
    lj = [dict(clip=c, seg=-1) for c in J["clips"]]
    rows = run("list", lj, [conv([img(448, c, t) for t in J["clips"][c]], J["LIST"].format(n=len(J["clips"][c]))) for c in J["clips"]], 256)
    items = {"bl": {r["clip"]: parse_list(r["text"]) for r in rows}, "ga2": {r["clip"]: parse_list(r["text"], ("ingredients",)) for r in rows}}
    run("pick_bl", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK"].format(items=", ".join(items["bl"][j["clip"]]))) for j in jobs], 64)
    # 가지 가: 같은 목록 답의 ingredients만에서 고르기
    run("pick_ga2", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK_ING"].format(items=", ".join(items["ga2"][j["clip"]]))) for j in jobs], 64)
    # 가지 나: 목록 없이 자유 답 → 영상 목록 → 고르기
    fr = run("free_nb", jobs, [conv([img(1280, j["clip"], j["t"])], PR["FREE_ING"]) for j in jobs], 64)
    by = CC.defaultdict(list)
    for r in sorted(fr, key=lambda r: (r["clip"], r["seg"])):
        by[r["clip"]].append(parse_obj(r["text"]))
    items["nb"] = {c: na_list(by[c]) for c in J["clips"]}
    (out / "lists.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    run("pick_nb", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK_ING"].format(items=", ".join(items["nb"][j["clip"]]))) for j in jobs], 64)
    summ["empty_lists"] = {k: sum(1 for c in v if not v[c]) for k, v in items.items()}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE", json.dumps(summ["empty_lists"]), flush=True)


if __name__ == "__main__":
    main()
