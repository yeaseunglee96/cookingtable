"""보고서 그림 1(사례 8칸)을 만든다: 시험 클립의 실제 3초 장면(pod 입력 frames.tar와 같은 640px 장면)을 16:9로 잘라 SVG에 내장.

python make_cases_svg.py <frames_dir>   → report/figures/cases.svg
장면 원본은 저장소 밖(Runpod 볼륨 s15p31e109-yte2e*/frames.tar). 글자는 SVG <text>(Pretendard), 외부 리소스 없음.
"""
import base64, io, json, pathlib, sys
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
F = pathlib.Path(sys.argv[1])
S = json.loads((HERE.parent / "runs" / "summary.json").read_text(encoding="utf-8"))
A = S["runs"]["a_sonnet"]
K = {"steps": "단계", "not_cooking": "요리 아님", "unread": "읽지 못했어요"}
# (id, frame second, caption, focus y in 0..1 for 16:9 crop)
CASES = [("6cTxW9PzU80", 60, "팬케이크 234초", 0.5), ("NhaT4RQPyGI", 48, "오믈렛 96초", 0.5),
         ("AvO8UPbIH30", 30, "까르보나라 72초", 0.5), ("q1Ndm1RwCk0", 63, "먹방(스테이크) 300초", 0.6),
         ("cbeUddQ1LKs", 99, "감자조림 손질 257초", 0.5), ("M8AG2ZRCzfA", 201, "노점 볶음밥 600초", 0.72),
         ("M4Zj2nZvIYs", 60, "김밥 170초", 0.5), ("VeDut2SIIlg", 60, "먹방(라면) 214초", 0.55)]
W, H, PAD, TXT, HEAD = 290, 150, 8, 58, 34   # print width ~186 mm: 20 px text ≈ 7.6 pt (template floor 7 pt)


def tile(vid, t, fy):
    im = Image.open(F / vid / f"{t:05d}.jpg").convert("RGB")
    tw = im.width; th = round(tw * H / W)
    if th > im.height: th = im.height; tw = round(th * W / H)
    y0 = max(0, min(im.height - th, round(fy * im.height - th / 2))); x0 = (im.width - tw) // 2
    im = im.crop((x0, y0, x0 + tw, y0 + th)).resize((W * 2, H * 2), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=72)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def label(vid):
    r = A[vid]; now = K[r["outcome"]] + (f" {len(r['steps'])}개" if r["outcome"] == "steps" else "")
    p = r["proposed"]; prop = K[p["outcome"]] + (f" {len(p['steps'])}개" if p["outcome"] == "steps" else "")
    ok_now = (r["outcome"] == "not_cooking") if S["videos"][vid]["control"] else (r["outcome"] == "steps")
    rule = p.get("rule") or ("R1" if r["outcome"] == "not_cooking" and p["outcome"] == "steps" else None)   # R1 passes the share gate without a tag
    return now, prop, rule, ok_now


cols, rows = 4, 2   # 윗줄: 현재 앱이 틀린 4편, 아랫줄: 맞힌 4편
vw, vh = cols * (W + PAD) + PAD, rows * (HEAD + H + TXT + PAD) + 4
out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {vw} {vh}" role="img" aria-labelledby="yte2e-cases-title yte2e-cases-desc">',
       '<title id="yte2e-cases-title">시험 클립 8편의 실제 장면과 앱 결과</title>',
       '<desc id="yte2e-cases-desc">윗줄은 현재 앱이 잘못 판정한 4편과 제안 규칙 적용 결과, 아랫줄은 현재 앱이 바르게 판정한 4편이다. 장면은 시험에 쓴 클립의 실제 프레임이다.</desc>',
       '<g font-family="Pretendard,sans-serif" fill="#17121b">']
ROWS = ["현재 앱이 틀린 4편 — 빨강: 지금 결과, 보라: 제안 규칙 적용 결과", "현재 앱이 맞힌 4편 — 초록: 지금 결과, 아래: Luna가 맞다고 본 단계 수"]
for r_, txt in enumerate(ROWS):
    out.append(f'<text x="{PAD}" y="{r_ * (HEAD + H + TXT + PAD) + 24}" font-size="21" font-weight="700">{txt}</text>')
for k, (vid, t, cap, fy) in enumerate(CASES[:cols * rows]):
    c, r_ = k % cols, k // cols
    x = PAD + c * (W + PAD); y = r_ * (HEAD + H + TXT + PAD) + HEAD
    now, prop, rule, ok = label(vid)
    out.append(f'<image x="{x}" y="{y}" width="{W}" height="{H}" preserveAspectRatio="xMidYMid slice" href="{tile(vid, t, fy)}"/>')
    out.append(f'<rect x="{x}" y="{y}" width="{W}" height="{H}" fill="none" stroke="#302638" stroke-width="1"/>')
    color = "#b3261e" if not ok else "#1b5e20"
    out.append(f'<text x="{x + 2}" y="{y + H + 24}" font-size="20"><tspan font-weight="700">{cap.split(" ")[0]}</tspan><tspan fill="{color}"> 지금 {now}</tspan></text>')
    if not ok:
        out.append(f'<text x="{x + 2}" y="{y + H + 50}" font-size="20" fill="#8050b9" font-weight="700">제안 {prop} ({rule or "앱 규칙"})</text>')
    else:
        luna = A[vid]["luna"]; tot = sum(luna.values())
        out.append(f'<text x="{x + 2}" y="{y + H + 50}" font-size="20" fill="#4a4250">{"Luna 맞음 " + str(luna.get("match", 0)) + "/" + str(tot) + "단계" if tot else "제안 규칙에서도 그대로"}</text>')
out.append("</g></svg>")
(HERE / "figures" / "cases.svg").write_text("\n".join(out), encoding="utf-8")
print("wrote", HERE / "figures" / "cases.svg", round(sum(len(s) for s in out) / 1024), "KB")
