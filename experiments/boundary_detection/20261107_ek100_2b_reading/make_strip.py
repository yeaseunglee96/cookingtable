"""사례 장면 띠: P06_10 24~45초, 3초마다 8장 + 사람 정답 대상 경계 + 판독기별 대상 이름 → README_figures/strip.svg (호출 없음)"""
import base64, io, json, pathlib, sys
from PIL import Image
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_2b  # noqa: E402,F401
import lab  # noqa: E402
V, T0 = sys.argv[1] if len(sys.argv) > 1 else "P06_10", int(sys.argv[2]) if len(sys.argv) > 2 else 24
FR = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work/frames_1fps_448")
ts = list(range(T0, T0 + 24, 3))
refs = [r for r in lab.dataset("dev")[V]["refs"]["object"] if T0 - 1.5 <= r < T0 + 22.5]
rows = [("Luna", "luna_e3"), ("2B LoRA", "lora_e3"), ("앱 Sonnet", "sonnet_app")]
lab_ = {k: {int(r["t"]): r for r in lab.luna_rows(V, k)} for _, k in rows}
W, TW, TH, X0 = 1000, 200, 112, 150
out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 560" role="img" aria-labelledby="s-t s-d"><title id="s-t">같은 장면, 판독기별 대상 이름</title>'
       f'<desc id="s-d">EK100 {V} {T0}~{T0 + 21}초. 사람 정답 대상 경계와 Luna·2B·앱 Sonnet의 대상 이름.</desc><g font-family="Pretendard,sans-serif" font-size="13" fill="#17121b">']
for i, t in enumerate(ts):
    im = Image.open(FR / V / f"{t:05d}.jpg").convert("RGB"); im.thumbnail((224, 224)); b = io.BytesIO(); im.save(b, "JPEG", quality=70)
    x = X0 + (i % 4) * (TW + 8); yo = (i // 4) * 260
    out.append(f'<image x="{x}" y="{10 + yo}" width="{TW}" height="{TH}" href="data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}"/>')
    out.append(f'<text x="{x + TW / 2}" y="{TH + 34 + yo}" text-anchor="middle" font-size="18" fill="#6b6170">{t}초</text>')
    for k, (name, kind) in enumerate(rows):
        o = lab_[kind].get(t, {}).get("object") or "–"
        prev = lab_[kind].get(t - 3, {}).get("object") or "–" if i else None
        col = "#8050b9" if (prev is not None and o != prev) else "#17121b"
        out.append(f'<text x="{x + TW / 2}" y="{TH + 66 + 30 * k + yo}" text-anchor="middle" font-size="19" fill="{col}" font-weight="{700 if col != "#17121b" else 400}">{o[:14]}</text>')
for yo in (0, 260):
    for k, (name, _) in enumerate(rows):
        out.append(f'<text x="10" y="{TH + 66 + 30 * k + yo}" font-size="19" font-weight="700">{name}</text>')
for r in refs:
    j = (r - T0) / 3; row = 0 if j < 3.5 else 1; jj = max(-0.5, j - 4 * row)
    x = X0 + jj * (TW + 8) + TW / 2
    out.append(f'<line x1="{x:.1f}" y1="{4 + 260 * row}" x2="{x:.1f}" y2="{TH + 150 + 260 * row}" stroke="#e0457b" stroke-width="3" stroke-dasharray="6 4"/>')
out.append(f'<text x="{W - 10}" y="552" text-anchor="end" font-size="17" fill="#6b6170">분홍 점선 = 사람 정답 대상 경계 · 보라 = 앞 장면과 이름이 바뀐 곳</text></g></svg>')
(HERE / "README_figures" / "strip.svg").write_text("\n".join(out), encoding="utf-8")
print(V, T0, refs)
