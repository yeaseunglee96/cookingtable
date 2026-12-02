"""마디 1-바: 합친 2B(가지 A 어댑터) 하나로 방식 넷(bl, ga2, nb, nc)을 요청을 하나씩 보내 판독한다. Runpod Pod 안에서 실행. 정의는 ../PREREG.md 2절.

python read_seq.py --model <합친 모델> --ds locked=<jobs.json>,<frames> --ds ek11=<jobs.json>,<frames> --seq locked:1,ek11:1,locked:2,ek11:2 --out <출력 폴더>

  한 실행(run) = 실행 시작 전 llm.reset_prefix_cache() 한 번 →
    list     : LIST(448 최대 25장, 클립마다 1회)                                   (1-마 read_rerun.py와 같음)
    pick_bl  : 목록 전체(ingredients+tools) → PICK(1280 1장)                      기준선 = 1-마 하나씩(o) 실행과 같은 순서·같은 호출
    pick_ga2 : 같은 목록 답의 ingredients만 → PICK_ING(1280 1장)                   방식 (가) = 1-라 read_fix.py pick_ga2와 같은 호출
    free_nb  : FREE_ING(1280 1장) → na_list → lists["nb"] → pick_nb: PICK_ING     방식 (나) = 1-라 read_fix.py와 같은 호출·규칙
    free_nc  : FREE_TOOL(1280 1장) → na_list → lists["nc"] → pick_nc: PICK_ING    방식 (다) = (나)에서 자유 답 지시문만 FREE_TOOL
  모든 요청은 llm.chat([요청 하나])로 하나씩 차례로 보낸다(1-마의 o 조건, 동시 요청 1). 엔진 설정은 1-라·1-마와 같다.
  1-마 read_rerun.py에서 바꾼 줄: (1) 실행 하나에 방식 넷의 단계를 차례로 넣음(read_fix.py의 단계와 같은 순서·같은 지시문) (2) --mode를 없애고 늘 하나씩
  (3) 지시문을 prompts_seq.json에서 읽음(LIST·PICK·PICK_ING·FREE_ING은 1-라 prompts_fix.json과 글자 그대로 같다).
  na_list·name_key·norm_word·parse_obj·parse_list는 1-라 pod/read_fix.py에서 글자 그대로 복사했다.

출력: <out>/<ds>/r<번호>/{list,pick_bl,pick_ga2,free_nb,pick_nb,free_nc,pick_nc}.jsonl, lists.json, run.json ; <out>/summary_<tag>.json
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
    ap.add_argument("--model", required=True); ap.add_argument("--ds", action="append", required=True); ap.add_argument("--seq", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    PR = json.loads(next(q for q in (HERE / "prompts_seq.json", HERE.parent / "prompts_seq.json") if q.exists()).read_text(encoding="utf-8"))
    DS = {}
    for s in a.ds:
        name, rest = s.split("=", 1); jp, fp = rest.split(",", 1)
        J = json.loads(pathlib.Path(jp).read_text(encoding="utf-8"))
        for k in ("LIST", "PICK"):
            assert J.get(k, PR[k]) == PR[k], f"{name} {k}가 prompts_seq.json과 다르다"
        DS[name] = (J, pathlib.Path(fp))
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)

    from PIL import Image
    from vllm import LLM, SamplingParams
    import torch, vllm
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=None, max_model_len=8192, limit_mm_per_prompt={"image": 25}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32, tensor_parallel_size=1)
    summ = dict(model=a.model, gpu=torch.cuda.get_device_name(0), vllm=vllm.__version__, engine="vllm", load_s=round(time.monotonic() - t0, 1), tag=a.tag, runs=[])
    sfile = out / f"summary_{a.tag or int(time.time())}.json"

    def conv(images, text):
        return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in images] + [{"type": "text", "text": text}]}]

    def chat(convs, max_tokens):
        """하나씩: 앞 요청의 답이 나와야 다음 요청을 보낸다(1-마 read_rerun.py의 mode 'o'와 같음)."""
        sp = SamplingParams(temperature=0, max_tokens=max_tokens)
        kw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
        res = []
        for c in convs:
            res += llm.chat([c], sp, **kw)
        return res

    def step(rdir, name, jobs, convs, max_tokens, rec):
        t1 = time.monotonic()
        res = chat(convs, max_tokens)
        wall = time.monotonic() - t1
        rows = [dict(j, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids)) for j, r in zip(jobs, res)]
        (rdir / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        rec[name] = dict(calls=len(rows), wall_s=round(wall, 1), in_tokens=sum(r["in_tokens"] for r in rows), out_tokens=sum(r["out_tokens"] for r in rows))
        print(rdir.name, name, json.dumps(rec[name]), flush=True)
        return rows

    for item in a.seq.split(","):
        ds, n = item.split(":")
        J, FR = DS[ds]
        rdir = out / ds / f"r{n}"
        if (rdir / "run.json").exists():
            print("건너뜀(이미 있음)", item, flush=True); continue
        rdir.mkdir(parents=True, exist_ok=True)
        rec = dict(ds=ds, n=int(n), mode="o", tag=a.tag, started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        try:
            llm.reset_prefix_cache(); rec["prefix_cache_reset"] = True
        except Exception as e:  # noqa: BLE001
            rec["prefix_cache_reset"] = f"실패: {e!r}"[:200]

        def img(w, c, t):
            return Image.open(FR / str(w) / c / f"{t:05d}.jpg").convert("RGB")
        t1 = time.monotonic()
        jobs = J["jobs"]
        lj = [dict(clip=c, seg=-1) for c in J["clips"]]
        rows = step(rdir, "list", lj, [conv([img(448, c, t) for t in J["clips"][c]], PR["LIST"].format(n=len(J["clips"][c]))) for c in J["clips"]], 256, rec)
        items = {"bl": {r["clip"]: parse_list(r["text"]) for r in rows}, "ga2": {r["clip"]: parse_list(r["text"], ("ingredients",)) for r in rows}}
        step(rdir, "pick_bl", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK"].format(items=", ".join(items["bl"][j["clip"]]))) for j in jobs], 64, rec)
        step(rdir, "pick_ga2", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK_ING"].format(items=", ".join(items["ga2"][j["clip"]]))) for j in jobs], 64, rec)
        for arm, free_key in (("nb", "FREE_ING"), ("nc", "FREE_TOOL")):
            fr = step(rdir, f"free_{arm}", jobs, [conv([img(1280, j["clip"], j["t"])], PR[free_key]) for j in jobs], 64, rec)
            by = CC.defaultdict(list)
            for r in sorted(fr, key=lambda r: (r["clip"], r["seg"])):
                by[r["clip"]].append(parse_obj(r["text"]))
            items[arm] = {c: na_list(by[c]) for c in J["clips"]}
            step(rdir, f"pick_{arm}", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK_ING"].format(items=", ".join(items[arm][j["clip"]]))) for j in jobs], 64, rec)
        (rdir / "lists.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        rec["empty_lists"] = {k: sum(1 for c in v if not v[c]) for k, v in items.items()}
        rec["wall_s"] = round(time.monotonic() - t1, 1); rec["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (rdir / "run.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        summ["runs"].append(rec)
        sfile.write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
        print(item, json.dumps(rec), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
