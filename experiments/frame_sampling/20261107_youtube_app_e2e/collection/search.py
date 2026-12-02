"""무작위 YouTube 요리 영상 후보 검색 (메타데이터만, 다운로드 없음).

python search.py <out_dir>
- 가정 요리 이름 목록(한국·외국) x 평범한 검색어 형태로 yt-dlp 공개 검색을 한다. ASMR·탑뷰처럼 고정 카메라를
  미리 고르는 검색어는 쓰지 않는다(무작위성 유지).
- AI100·AI200의 원본(source_key)과 채널(source_group)은 뺀다. 이미 본 영상으로 시험하지 않기 위해서다.
- 길이 3~60분, 쇼츠 제외. 결과를 seed 고정으로 섞어 candidates.jsonl에 순서대로 쓴다.
"""
import json, pathlib, random, subprocess, sys

OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
REPO = pathlib.Path(__file__).resolve().parents[3] / "S15P31E109"
SEED = 20261107
DISHES_KO = ["김치찌개", "된장찌개", "제육볶음", "계란말이", "떡볶이", "잡채", "불고기", "카레", "볶음밥", "미역국",
             "닭볶음탕", "감자조림", "오므라이스", "파스타", "짜장면", "순두부찌개", "부대찌개", "김밥", "어묵볶음", "스테이크"]
DISHES_EN = ["fried rice", "pasta carbonara", "chicken curry", "omelette", "stir fry noodles", "beef stew",
             "pancakes", "tomato soup", "ramen", "shakshuka"]
POOL = __import__("os").environ.get("POOL", "plain")
if POOL == "plain":
    QUERIES = [f"{d} 만들기" for d in DISHES_KO] + [f"{d} recipe" for d in DISHES_EN]
elif POOL == "street":  # D11: asmr·탑뷰 묶음도 먹방이 대부분. 노점 조리 영상은 고정 카메라로 길게 찍는 경우가 많다
    QUERIES = ([f"길거리 음식 {d}" for d in DISHES_KO] + [f"{d} street food" for d in DISHES_EN])
elif POOL == "view":  # D7: asmr 노토킹은 먹방이 대부분. AI200처럼 조리 구도(탑뷰·팬 클로즈업)를 묻는 검색어
    QUERIES = ([f"{d} 만들기 asmr 탑뷰" for d in DISHES_KO] + [f"{d} cooking asmr top view" for d in DISHES_EN])
elif POOL == "asmr":  # D6: AI200(-291)에서 긴 고정 장면을 가장 많이 준 검색 형태. AI200 채널은 known()으로 제외
    QUERIES = ([f"{d} asmr 노토킹" for d in DISHES_KO] + [f"{d} cooking asmr no talking" for d in DISHES_EN])
else:  # "take": 편집 없이 찍은 영상을 고르는 검색어(1차 plain 묶음에서 컷이 1.7~2.7초마다 있어 고정 장면 2분 이상이 없었음)
    QUERIES = ([f"{d} 실시간 요리 노컷" for d in DISHES_KO[:10]] + [f"{d} 원테이크 요리" for d in DISHES_KO[10:]]
               + [f"{d} real time cooking one take" for d in DISHES_EN[:5]] + [f"{d} cooking no cuts fixed camera" for d in DISHES_EN[5:]])


def known():
    keys, groups = set(), set()
    for rel in ("data/ai_training_100_20261021/manifest.json", "data/ai_training_200_20261028/manifest.json"):
        r = subprocess.run(["git", "-C", str(REPO), "show", f"origin/master:{rel}"], capture_output=True, text=True, encoding="utf-8")
        m = json.loads(r.stdout)
        for c in m.get("clips", []) + m.get("sources", []) + m.get("excluded", []):
            if c.get("source_key"): keys.add(c["source_key"])
            if c.get("source_group"): groups.add(c["source_group"])
    return keys, groups


def main():
    keys, groups = known()
    rows, seen = [], set()
    for q in QUERIES:
        r = subprocess.run(["yt-dlp", "--flat-playlist", "--dump-single-json", "--no-warnings", f"ytsearch15:{q}"],
                           capture_output=True, text=True, encoding="utf-8", timeout=180)
        if r.returncode:
            print("search failed", q, r.stderr[:200], flush=True); continue
        for e in json.loads(r.stdout).get("entries", []):
            vid, dur = e.get("id"), e.get("duration") or 0
            if not vid or vid in seen: continue
            seen.add(vid)
            ch = e.get("channel_id")
            why = ("seen_source" if f"youtube:{vid}" in keys else "seen_channel" if ch and f"youtube-channel:{ch}" in groups
                   else "too_short" if dur < 180 else "too_long" if dur > 3600 else "shorts" if "/shorts/" in str(e.get("url")) else "")
            rows.append({"id": vid, "query": q, "title": e.get("title"), "channel": e.get("channel"), "channel_id": ch,
                         "duration": dur, "excluded": why})
    pool = [x for x in rows if not x["excluded"]]
    random.Random(SEED).shuffle(pool)
    with (OUT / f"candidates_{POOL}.jsonl").open("w", encoding="utf-8") as f:
        for i, x in enumerate(pool):
            f.write(json.dumps({"order": i, **x}, ensure_ascii=False) + "\n")
    (OUT / f"search_summary_{POOL}.json").write_text(json.dumps({
        "seed": SEED, "queries": QUERIES, "found": len(rows), "eligible": len(pool),
        "excluded": {k: sum(1 for x in rows if x["excluded"] == k) for k in {x["excluded"] for x in rows if x["excluded"]}},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("found", len(rows), "eligible", len(pool))


if __name__ == "__main__":
    main()
