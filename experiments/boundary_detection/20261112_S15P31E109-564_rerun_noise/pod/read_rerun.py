"""마디 1-마: 기준선(1-잠-1의 채택했던 방식 = 1-라의 bl)을 같은 포드에서 여러 번 판독한다. 두 조건(묶음/하나씩)의 차이는 '요청을 보내는 방식'뿐이다. 정의는 ../PREREG.md 2절.

python read_rerun.py --model <합친 모델> --ds locked=<jobs.json>,<frames> --ds ek11=<jobs.json>,<frames> --seq locked:b:1,locked:o:1,... --out <출력 폴더>

  한 실행 = LIST(448 최대 25장, 클립마다 1회) → 목록 전체(ingredients+tools) → PICK(1280 1장, 구간마다 1회).
  1-라 pod/read_fix.py의 list·pick_bl과 같은 호출(LLM 설정, SamplingParams, 대화 형식, 사진 여는 법, 지시문)이다.
  b(묶음): 한 단계의 요청 전체를 llm.chat 한 번에 넘긴다(read_fix.py와 같음. vLLM이 최대 32개를 함께 처리).
  o(하나씩): 같은 요청을 순서대로 llm.chat([요청 하나])로 넘긴다. 앞 요청이 끝나야 다음 요청을 보낸다(동시 요청 1).
  실행마다 시작 전에 llm.reset_prefix_cache()로 앞 실행의 접두 캐시를 비운다(모든 실행을 같은 '빈 캐시' 상태에서 시작하게).
  read_fix.py에서 바꾼 줄: (1) 세 방식 중 기준선만 남김 (2) --mode에 따라 llm.chat에 넘기는 묶음 크기만 바꿈 (3) 실행 전 reset_prefix_cache (4) 출력 폴더를 실행마다 나눔.

출력: <out>/<ds>/<b|o><번호>/{list.jsonl, pick_bl.jsonl, run.json}, <out>/summary_<시각>.json
"""
import argparse, json, pathlib, re, time

HERE = pathlib.Path(__file__).resolve().parent


def parse_list(text, keys=("ingredients", "tools")):
    """read_fix.py parse_list와 같다."""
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--ds", action="append", required=True); ap.add_argument("--seq", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    PR = json.loads(next(q for q in (HERE / "prompts_524.json", HERE.parent / "prompts_524.json") if q.exists()).read_text(encoding="utf-8"))
    DS = {}
    for s in a.ds:
        name, rest = s.split("=", 1); jp, fp = rest.split(",", 1)
        J = json.loads(pathlib.Path(jp).read_text(encoding="utf-8"))
        for k in ("LIST", "PICK"):
            assert J.get(k, PR[k]) == PR[k], f"{name} {k}가 prompts_524.json과 다르다"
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

    def chat(convs, max_tokens, mode):
        sp = SamplingParams(temperature=0, max_tokens=max_tokens)
        kw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
        if mode == "b":
            return llm.chat(convs, sp, **kw)
        res = []
        for c in convs:
            res += llm.chat([c], sp, **kw)
        return res

    def step(rdir, name, jobs, convs, max_tokens, mode, rec):
        t1 = time.monotonic()
        res = chat(convs, max_tokens, mode)
        wall = time.monotonic() - t1
        rows = [dict(j, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids)) for j, r in zip(jobs, res)]
        (rdir / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        rec[name] = dict(calls=len(rows), wall_s=round(wall, 1), in_tokens=sum(r["in_tokens"] for r in rows), out_tokens=sum(r["out_tokens"] for r in rows))
        return rows

    for item in a.seq.split(","):
        ds, mode, n = item.split(":")
        assert mode in ("b", "o")
        J, FR = DS[ds]
        rdir = out / ds / f"{mode}{n}"
        if (rdir / "run.json").exists():
            print("건너뜀(이미 있음)", item, flush=True); continue
        rdir.mkdir(parents=True, exist_ok=True)
        rec = dict(ds=ds, mode=mode, n=int(n), tag=a.tag, started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        try:
            llm.reset_prefix_cache(); rec["prefix_cache_reset"] = True
        except Exception as e:  # noqa: BLE001
            rec["prefix_cache_reset"] = f"실패: {e!r}"[:200]

        def img(w, c, t):
            return Image.open(FR / str(w) / c / f"{t:05d}.jpg").convert("RGB")
        t1 = time.monotonic()
        lj = [dict(clip=c, seg=-1) for c in J["clips"]]
        rows = step(rdir, "list", lj, [conv([img(448, c, t) for t in J["clips"][c]], PR["LIST"].format(n=len(J["clips"][c]))) for c in J["clips"]], 256, mode, rec)
        items = {r["clip"]: parse_list(r["text"]) for r in rows}
        jobs = J["jobs"]
        step(rdir, "pick_bl", jobs, [conv([img(1280, j["clip"], j["t"])], PR["PICK"].format(items=", ".join(items[j["clip"]]))) for j in jobs], 64, mode, rec)
        rec["wall_s"] = round(time.monotonic() - t1, 1); rec["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (rdir / "run.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        summ["runs"].append(rec)
        sfile.write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
        print(item, json.dumps(rec), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
