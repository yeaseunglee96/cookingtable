"""Capture the cooking app before (11/04, cc9e10407f) and after (11/06, 486 branch) the wireframe-v3 redo,
and measure density on each screen. Read-only: talks to two local static builds only."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / "shots"
OUT.mkdir(exist_ok=True)
BUILDS = {"before": "http://localhost:8802", "after": "http://localhost:8801"}
ROUTES = [("home", "/app/"), ("record", "/app/record"), ("explore", "/app/explore"), ("me", "/app/me")]

MEASURE = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const vis = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < vh && cs.visibility !== 'hidden' && cs.opacity !== '0'; };
  // text runs: elements that directly own a non-empty text node
  const runs = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = walker.nextNode())) {
    const t = n.textContent.replace(/\s+/g, ''); if (!t) continue;
    const el = n.parentElement; if (!el || !vis(el)) continue;
    const r = el.getBoundingClientRect(); if (r.top >= vh) continue;
    runs.push({ size: parseFloat(getComputedStyle(el).fontSize), chars: t.length });
  }
  const chars = runs.reduce((a, b) => a + b.chars, 0);
  const small = runs.filter(r => r.size < 16).reduce((a, b) => a + b.chars, 0);
  const sizes = runs.map(r => r.size);
  // tappables in the first screen
  const taps = [...document.querySelectorAll('[role=button],[role=link],[role=tab],a,button,input')].filter(vis)
    .filter(el => el.getBoundingClientRect().top < vh);
  const smallTaps = taps.filter(el => { const r = el.getBoundingClientRect(); return Math.min(r.width, r.height) < 44; });
  const scrollers = [...document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(e).overflowY));
  const longest = Math.max(document.documentElement.scrollHeight, ...scrollers.map(e => e.scrollHeight));
  return { chars, smallCharsPct: chars ? Math.round(100 * small / chars) : 0,
           minFont: sizes.length ? Math.min(...sizes) : null,
           medianFont: sizes.length ? sizes.sort((a, b) => a - b)[Math.floor(sizes.length / 2)] : null,
           taps: taps.length, smallTaps: smallTaps.length, screens: +(longest / vh).toFixed(1) };
}"""

SEED = {"records": [
  {"id": "r1", "dish": "된장찌개", "date": "2026-11-06", "duration": 412, "train": True, "mark": True, "mime": "video/mp4", "confirmMode": "all",
   "steps": [{"label": "애호박·두부 썰기", "start": 0, "end": 95}, {"label": "멸치 육수 끓이기", "start": 95, "end": 210}, {"label": "된장 풀기", "start": 210, "end": 300}, {"label": "채소 넣고 끓이기", "start": 300, "end": 412}]},
  {"id": "r2", "dish": "계란말이", "date": "2026-11-05", "duration": 245, "train": True, "mark": True, "mime": "video/mp4", "confirmMode": "all",
   "steps": [{"label": "계란 풀기", "start": 0, "end": 60}, {"label": "파 썰어 넣기", "start": 60, "end": 120}, {"label": "부쳐서 말기", "start": 120, "end": 245}]},
  {"id": "r3", "dish": "감자조림", "date": "2026-11-03", "duration": 530, "train": True, "mark": True, "mime": "video/mp4", "confirmMode": "step",
   "steps": [{"label": "감자 깎기", "start": 0, "end": 140}, {"label": "양념장 만들기", "start": 140, "end": 260}, {"label": "졸이기", "start": 260, "end": 530}]}],
 "points": 1250, "markDefault": True, "badges": [], "missions": [], "remind": {"on": False, "hour": 18}, "pending": []}

def run():
    res = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for name, base in BUILDS.items():
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            ctx.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-login-offered','1');if(!localStorage.getItem('cooking-app-v1'))localStorage.setItem('cooking-app-v1',%s)" % json.dumps(json.dumps(SEED, ensure_ascii=False)))
            pg = ctx.new_page()
            pg.goto(base + "/app/welcome"); pg.wait_for_timeout(3500)
            pg.screenshot(path=str(OUT / f"{name}_welcome.png"))
            # get past the splash and the onboarding if it exists
            pg.mouse.click(195, 700); pg.wait_for_timeout(1500)
            pg.screenshot(path=str(OUT / f"{name}_onboard.png"))
            for label in ["건너뛰기", "시작하기", "둘러보기"]:
                loc = pg.get_by_text(label, exact=True)
                if loc.count():
                    try: loc.first.click(timeout=1500); pg.wait_for_timeout(1200)
                    except Exception: pass
            res[name] = {}
            for key, path in ROUTES:
                pg.goto(base + path); pg.wait_for_timeout(2500)
                pg.screenshot(path=str(OUT / f"{name}_{key}.png"))
                pg.screenshot(path=str(OUT / f"{name}_{key}_full.png"), full_page=True)
                res[name][key] = pg.evaluate(MEASURE) | {"url": pg.url}
            ctx.close()
        b.close()
    (OUT / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    run()
