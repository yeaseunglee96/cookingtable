"""Breakfast 선택용·확인용 영상을 고르고 사람 주석을 경계 정답으로 바꾼다(모델 호출·점수 계산 없음).

python make_selection.py <압축을 푼 BreakfastII_15fps_qvga_sync 폴더(.labels 포함)>
→ selection.json(영상별 분할·정답 경계), label_map.json(행위 이름 → 대상)

- 카메라: 같은 (참가자, 요리)에서 cam01 > webcam01 > cam02 > webcam02 순으로 한 대. stereo는 쓰지 않는다.
- 조건: 주석 있음, SIL 뺀 구간 3개 이상, 길이 45초 이상.
- 나눔: 참가자를 seed 20261108로 섞어 13명 선택용, 나머지 확인용. 같은 참가자는 한쪽에만.
- 수: 요리 10종마다 선택용 2편·확인용 6편(합 20·60), 같은 seed로 뽑는다.
- 정답: 행위 경계 = SIL이 아닌 구간의 시작. 대상 경계 = 대상이 직전 SIL 아닌 구간과 달라지는 구간의 시작.
  대상 = 행위 이름의 첫 '_' 뒤, '2'가 있으면 그 앞(put_fruit2bowl → fruit). 시각은 프레임/15초. 1초 안 중복은 합치고 영상 앞뒤 1초는 뺀다.
"""
import collections, json, pathlib, random, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(sys.argv[1])
FPS = 15.0
CAMS = ("cam01", "webcam01", "cam02", "webcam02")
SEED, N_SEL, K_SEL, K_CONF = 20261108, 13, 2, 6


FIX = {"eggs": "egg", "bunTogether": "bun", "toppingOnTop": "topping"}   # 같은 물건의 다른 표기. walk_in·walk_out은 대상이 없어 None


def obj(name):
    if name.startswith("walk_"):
        return None
    o = name.split("_", 1)[1].split("2")[0] if "_" in name else name
    return FIX.get(o, o)


def dedupe(ts):
    out = []
    for t in sorted(ts):
        if not out or t - out[-1] >= 1.0:
            out.append(t)
    return out


def parse(p):
    seg = []
    for line in p.read_text(errors="replace").splitlines():
        if line.strip():
            a, b = line.split()[:2]
            s, e = a.split("-")
            seg.append((int(s), int(e), b))
    return seg


def main():
    best = {}
    for p in ROOT.glob("P*/*/*.avi.labels"):
        part, cam = p.parts[-3], p.parts[-2]
        if cam not in CAMS:
            continue
        dish = p.name[:-len(".avi.labels")].split("_", 1)[1]
        k = (part, dish)
        if k not in best or CAMS.index(cam) < CAMS.index(best[k][1]):
            best[k] = (p, cam)
    items, names = [], collections.Counter()
    for (part, dish), (p, cam) in sorted(best.items()):
        seg = parse(p)
        work = [s for s in seg if s[2] != "SIL"]
        dur = seg[-1][1] / FPS
        if len(work) < 3 or dur < 45:
            continue
        names.update(s[2] for s in work)
        act, ob, last = [], [], None
        for s, _, n in work:
            t = (s - 1) / FPS
            act.append(t)
            if obj(n) is None:   # 대상 없는 구간은 대상 경계를 만들지 않고 직전 대상을 유지
                continue
            if last is not None and obj(n) != last:
                ob.append(t)
            last = obj(n)
        edge = lambda xs: [round(t, 3) for t in dedupe(xs) if 1.0 < t < dur - 1.0]
        items.append(dict(id=f"{part}_{cam}_{dish}", participant=part, cam=cam, dish=dish, video=str(p.relative_to(ROOT))[:-len(".labels")],
                          duration=round(dur, 3), refs=dict(action=edge(act), object=edge(ob))))
    parts = sorted({x["participant"] for x in items})
    rng = random.Random(SEED); rng.shuffle(parts)
    sel_parts = set(parts[:N_SEL])
    out, short = [], {}
    for split, k, cond in (("select", K_SEL, lambda x: x["participant"] in sel_parts), ("confirm", K_CONF, lambda x: x["participant"] not in sel_parts)):
        for dish in sorted({x["dish"] for x in items}):
            pool = sorted((x for x in items if cond(x) and x["dish"] == dish), key=lambda x: x["id"])
            rng.shuffle(pool)
            if len(pool) < k:
                short[f"{split}/{dish}"] = len(pool)
            out += [dict(x, split=split) for x in pool[:k]]
    (HERE / "selection.json").write_text(json.dumps(dict(seed=SEED, fps=FPS, select_participants=sorted(sel_parts), videos=out), ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "label_map.json").write_text(json.dumps({n: obj(n) for n in sorted(names)}, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in ("select", "confirm"):
        v = [x for x in out if x["split"] == s]; m = sum(x["duration"] for x in v) / 60
        print(s, len(v), "videos", round(m, 1), "min", "participants", len({x["participant"] for x in v}),
              "action/min", round(sum(len(x["refs"]["action"]) for x in v) / m, 2), "object/min", round(sum(len(x["refs"]["object"]) for x in v) / m, 2))
    print("candidates", len(items), "participants", len(parts), "short", short)
    print(json.dumps({n: obj(n) for n in sorted(names)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
