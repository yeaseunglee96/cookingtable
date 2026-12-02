"""Render the responsive 5060 home mock on every device size (and both inner-screen variants), measure it."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import capture_app as c
import capture_devices as d

HERE = Path(__file__).parent
OUT = HERE / "devices"
BASE = (HERE / "mock/home_5060_r.html").resolve().as_uri()
VARIANTS = {"": [""], "fold8_inner": ["?wide=one", "?wide=two"], "fold8_inner_land": ["?wide=one", "?wide=two", "?wide=two&nav=rail"]}

def main():
    res = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for name, w, h, dpr, note in d.DEVICES:
            for v in VARIANTS.get(name, [""]):
                for scale in (1.0, 1.3):
                    pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1.5)
                    pg.goto(BASE + v); pg.wait_for_timeout(600)
                    if scale != 1.0: pg.evaluate(d.SCALE, scale); pg.wait_for_timeout(200)
                    m = pg.evaluate(c.MEASURE) | pg.evaluate(d.EXTRA)
                    tag = f"r_{name}{v.replace('?','_').replace('&','_').replace('=','-')}" + ("_x13" if scale != 1.0 else "")
                    pg.screenshot(path=str(OUT / f"{tag}.jpg"), type="jpeg", quality=80)
                    res[tag] = m; pg.close()
                    print(tag, m["smallCharsPct"], m["colPct"], m["clipped"], m["ctaTop"], m["smallTaps"], flush=True)
        b.close()
    (OUT / "responsive_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main()
