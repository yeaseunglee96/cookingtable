"""Measure the 11/6 app and the 5060 mock on Galaxy S / iPhone / Galaxy Z Fold8 viewport sizes.
Sizes: see DEVICES (source and whether the dp value is published or computed). Read-only: local builds only.
Also simulates the phone's 'larger text' setting (fontScale) by scaling every font-size after layout."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import capture_app as c

HERE = Path(__file__).parent
OUT = HERE / "devices"; OUT.mkdir(exist_ok=True)
# name, width, height, dpr, note
DEVICES = [
    ("galaxy_s26",        360, 780, 3.0,   "S26 6.3in 1080x2340 / 3.0 (computed)"),
    ("galaxy_s26u_fhd",   384, 832, 2.8125,"S26+/Ultra at default FHD+ 1080x2340 / 2.8125 (computed)"),
    ("galaxy_s26u_qhd",   412, 891, 3.5,   "S26 Ultra QHD+ 1440x3120, viewport 412x891 (yesviz)"),
    ("iphone_16e",        390, 844, 3.0,   "iPhone 13/14/16e class (Apple point size)"),
    ("iphone_17",         402, 874, 3.0,   "iPhone 17 / 17 Pro (Apple point size)"),
    ("iphone_17_promax",  440, 956, 3.0,   "iPhone 17 Pro Max (Apple point size)"),
    ("fold8_cover",       475, 751, 2.625, "Z Fold8 cover 1248x1972 (10:16) / 2.625 (computed, density assumed)"),
    ("fold8_inner",       704, 933, 2.625, "Z Fold8 inner 1848x2448 (4:3) / 2.625 (computed, density assumed)"),
    ("fold8_inner_land",  933, 704, 2.625, "Z Fold8 inner, landscape"),
]
APP = "http://localhost:8801/app"
SCREENS = [("home", APP + "/"), ("explore", APP + "/explore"), ("me", APP + "/me"),
           ("mock", (HERE / "mock/home_5060.html").resolve().as_uri())]

EXTRA = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < vh; };
  // widest visible block that holds text: how much of the screen width the content column uses
  let colW = 0;
  for (const el of document.querySelectorAll('div,section,main,nav')) {
    if (!vis(el)) continue; const r = el.getBoundingClientRect();
    if (r.height > 40 && r.width < vw - 1 && el.innerText && el.innerText.trim().length > 20) colW = Math.max(colW, r.width);
  }
  const hOverflow = document.documentElement.scrollWidth > vw + 1;
  // text cut off: a text holder whose content is wider than its box, with clipping
  let clipped = 0;
  for (const el of document.querySelectorAll('*')) {
    if (el.childElementCount || !el.textContent.trim() || !vis(el)) continue;
    const cs = getComputedStyle(el);
    if ((cs.overflow === 'hidden' || cs.textOverflow === 'ellipsis' || cs.webkitLineClamp !== 'none') &&
        (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 2)) clipped++;
  }
  // is the main record button above the fold?
  const cta = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0 && /촬영 시작하기|요리 찍기 시작/.test(e.textContent));
  const ctaTop = cta ? Math.round(cta.getBoundingClientRect().top) : null;
  return { colW: Math.round(colW), colPct: Math.round(100 * (colW || vw) / vw), hOverflow, clipped, ctaTop };
}"""
SCALE = r"""(k) => { const els = [...document.querySelectorAll('body *')];
  const orig = els.map(el => { const cs = getComputedStyle(el); return [parseFloat(cs.fontSize), cs.lineHeight]; });
  els.forEach((el, i) => { const [fs, lh] = orig[i]; el.style.fontSize = (fs * k) + 'px';
    if (lh.endsWith('px')) el.style.lineHeight = (parseFloat(lh) * k) + 'px'; }); }"""

def main(only=None):
    res = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for name, w, h, dpr, note in DEVICES:
            res[name] = {"viewport": [w, h], "note": note}
            for scr, url in SCREENS:
                for scale in (1.0, 1.3):
                    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=1.5, locale="ko-KR")
                    ctx.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-login-offered','1');localStorage.setItem('cooking-app-v1',%s)"
                                        % json.dumps(json.dumps(c.SEED, ensure_ascii=False)))
                    pg = ctx.new_page(); pg.goto(url); pg.wait_for_timeout(2200)
                    if scale != 1.0: pg.evaluate(SCALE, scale); pg.wait_for_timeout(300)
                    m = pg.evaluate(c.MEASURE) | pg.evaluate(EXTRA)
                    tag = f"{name}_{scr}" + ("_x13" if scale != 1.0 else "")
                    pg.screenshot(path=str(OUT / f"{tag}.jpg"), type="jpeg", quality=78)
                    res[name][scr + ("_x13" if scale != 1.0 else "")] = m
                    ctx.close()
            print(name, {k: (v["smallCharsPct"], v["colPct"], v["clipped"], v["ctaTop"]) for k, v in res[name].items() if isinstance(v, dict) and "colPct" in v}, flush=True)
        b.close()
    (OUT / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main()
