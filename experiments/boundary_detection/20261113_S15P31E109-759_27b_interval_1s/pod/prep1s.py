"""마디 4-24(S15P31E109-759): 701 prep_frames.py를 고치지 않고 불러, 간격만 1초로 바꿔 사진·묶음 사진을 만든다.
바꾸는 것은 모듈 값 둘뿐이다: EVERY 3 → 1, MAX_FRAMES 160 → 한도 없음(가장 긴 영상 430장). 뽑는 법(정확 탐색, 긴 변 1280 LANCZOS, JPEG 품질 15),
묶음 사진(app_flow.sheets: 12장, 칸 가로 448, 초 표시)은 그대로다. manifest.json의 "rule" 문자열은 prep_frames.py 원문 그대로라 "0,3,6"으로 적혀 있지만
실제 시각은 각 영상의 "times"(0,1,2,…)와 "every"=1이 맞다.

python prep1s.py <영상 폴더> <selection.json> <출력 폴더> [<701 manifest.json>]
네 번째 인자를 주면, 1초 사진 가운데 3초마다의 것(t % 3 == 0)을 이어 붙인 SHA-256을 701(3초 간격, 731 입력)의 frames_sha256과 대조해
<출력>/check_vs_701.json에 적는다(같은 뽑는 법이면 같은 바이트가 나와야 한다). 그리고 <출력>/every3/manifest.json에 3초 간격 부분집합을 만든다(길 (다)).
"""
import hashlib, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prep_frames as P  # noqa: E402

P.EVERY = 1
P.MAX_FRAMES = 10 ** 9


def check(out, m701_path):
    m1 = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["videos"]
    m3 = json.loads(pathlib.Path(m701_path).read_text(encoding="utf-8"))["videos"]
    rep, sub = {}, dict(rule="t % 3 == 0 subset of 1s frames", videos={})
    for v, x in m1.items():
        times3 = [t for t in x["times"] if t % 3 == 0]
        b = b"".join((out / "frames" / v / f"{t}.jpg").read_bytes() for t in times3)
        sha = hashlib.sha256(b).hexdigest()
        y = m3.get(v) or {}
        rep[v] = dict(n1=len(x["times"]), seconds=x["seconds"], n3=len(times3), n3_701=len(y.get("times") or []),
                      same_times=times3 == (y.get("times") or []), same_bytes=sha == y.get("frames_sha256"))
        sub["videos"][v] = dict(x, every=3, times=times3, n_sheets=(len(times3) + 11) // 12, frames_sha256=sha)
    (out / "check_vs_701.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    e3 = out / "every3"; e3.mkdir(exist_ok=True)
    (e3 / "manifest.json").write_text(json.dumps(sub, indent=1), encoding="utf-8")
    (e3 / "frames").exists() or (e3 / "frames").symlink_to(out / "frames")
    print("701 대조: 시각 같음", sum(r["same_times"] for r in rep.values()), "바이트 같음", sum(r["same_bytes"] for r in rep.values()), "/", len(rep), flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    m701 = args.pop() if len(args) == 4 else None
    sys.argv = [sys.argv[0]] + args
    P.main()
    if m701:
        check(pathlib.Path(args[2]), m701)
