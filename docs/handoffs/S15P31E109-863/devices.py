"""Three-device browser check for S15P31E109-863 (local stand-in or production).
usage: python devices.py BASE OUTDIR [--receipt] [--gap SECONDS]
PC 1280x800 (mouse), Android 412x915 (touch, Android UA), iPhone 390x844 (touch, iPhone UA) on
/app/, /app/explore, /app/login, /participate/: screenshot, console errors, page errors, failed/4xx/5xx requests,
which notice shows, whether closing it sticks after a reload, and (with --receipt, local only) the participate receipt buttons."""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, OUT = sys.argv[1].rstrip("/"), Path(sys.argv[2])
RECEIPT = "--receipt" in sys.argv
GAP = float(sys.argv[sys.argv.index("--gap") + 1]) if "--gap" in sys.argv else 0.5
OUT.mkdir(parents=True, exist_ok=True)
CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
DEVICES = {
    "pc": dict(viewport={"width": 1280, "height": 800}, user_agent=CHROME_WIN, is_mobile=False, has_touch=False, device_scale_factor=1),
    "android": dict(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True, device_scale_factor=2.625,
                    user_agent="Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36"),
    "iphone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=3,
                   user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"),
}
EXPECT = {"pc": "device-guide-pc", "android": "device-guide-android", "iphone": None}
PAGES = ["/app/", "/app/explore", "/app/login", "/participate/"]
report = {"base": BASE, "devices": {}}

CUR = {"log": {"console": [], "pageerror": [], "failed": [], "status": []}}
def watch(page):
    page.on("console", lambda m: CUR["log"]["console"].append({"type": m.type, "text": m.text[:300]}) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: CUR["log"]["pageerror"].append(str(e)[:300]))
    page.on("requestfailed", lambda r: CUR["log"]["failed"].append({"url": r.url, "why": r.failure}))
    page.on("response", lambda r: CUR["log"]["status"].append({"url": r.url, "status": r.status}) if r.status >= 400 else None)

def banner(page):
    for tid in ("device-guide-pc", "device-guide-android"):
        if page.locator(f'[data-testid="{tid}"]').count(): return tid
    return None

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    for name, opts in DEVICES.items():
        ctx = browser.new_context(locale="ko-KR", **opts)
        page = ctx.new_page()
        watch(page)
        dev = report["devices"][name] = {"pages": {}}
        for path in PAGES:
            log = CUR["log"] = {"console": [], "pageerror": [], "failed": [], "status": []}
            page.goto(BASE + path, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(1500)
            info = page.evaluate("""() => ({ pointerFine: matchMedia('(pointer: fine)').matches, hover: matchMedia('(hover: hover)').matches,
                touch: navigator.maxTouchPoints, width: innerWidth, scrollW: document.documentElement.scrollWidth,
                ionicons: document.fonts ? document.fonts.check('16px ionicons') : null, title: document.title })""")
            info["banner"] = banner(page) if path.startswith("/app/") else None
            if path.startswith("/app/"): info["banner_ok"] = info["banner"] == EXPECT[name]
            page.screenshot(path=str(OUT / f"{name}{path.replace('/', '_')}.png"))
            if info["banner"] == "device-guide-pc" and path == "/app/":
                page.locator('[data-testid="device-guide-pc"] svg').first.screenshot(path=str(OUT / f"{name}_qr.png"))
                info["qr_expected"] = page.evaluate("location.origin + location.pathname")
            info.update(log)
            dev["pages"][path] = info
            time.sleep(GAP)
        CUR["log"] = {"console": [], "pageerror": [], "failed": [], "status": []}
        # closing the notice sticks on this device (localStorage) after a reload
        page.goto(BASE + "/app/", wait_until="networkidle"); page.wait_for_timeout(1200)
        if EXPECT[name] and banner(page):
            page.locator('[data-testid="device-guide-close"]').click(); page.wait_for_timeout(400)
            after_click = banner(page)
            time.sleep(GAP)
            page.reload(wait_until="networkidle"); page.wait_for_timeout(1200)
            dev["close"] = {"after_click": after_click, "after_reload": banner(page),
                            "stored": page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('cooking-device-guide'))")}
            page.screenshot(path=str(OUT / f"{name}_app_after_close.png"))
        if RECEIPT:
            ctx.add_cookies([{"name": "testlogin", "value": "1", "url": BASE}])
            page.goto(BASE + "/participate/", wait_until="networkidle"); page.wait_for_timeout(800)
            page.locator("#participation-open").click()
            page.wait_for_selector(".participation-download-wide", timeout=15000)
            page.wait_for_timeout(1500)
            dev["receipt"] = page.evaluate("""() => { const main = document.querySelector('.participation-download-wide');
                const alt = document.querySelector('.participation-alt-link'); const qr = document.querySelector('.participation-phone-qr svg');
                return { main: main && { text: main.textContent, href: main.getAttribute('href') }, alt: alt && { text: alt.textContent, href: alt.getAttribute('href') },
                         qr: !!qr, notice: document.querySelector('.participation-service-notice')?.textContent }; }""")
            sec = page.locator("#participation")
            sec.scroll_into_view_if_needed(); page.wait_for_timeout(400)
            page.locator("#participation-form").screenshot(path=str(OUT / f"{name}_participate_receipt.png"))
            if dev["receipt"]["qr"]:
                page.locator(".participation-phone-qr svg").screenshot(path=str(OUT / f"{name}_participate_qr.png"))
                dev["receipt"]["qr_expected"] = page.evaluate("location.origin + location.pathname")
        ctx.close()
    browser.close()
(OUT / "devices.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf8")
for name, dev in report["devices"].items():
    for path, i in dev["pages"].items():
        st = [s for s in i["status"]]
        print(f"{name:8}{path:14} banner={i['banner']!s:22} ok={i.get('banner_ok')!s:5} fine={i['pointerFine']!s:5} touch={i['touch']} "
              f"console_err={sum(1 for c in i['console'] if c['type']=='error')} pageerr={len(i['pageerror'])} failed={len(i['failed'])} "
              f"4xx5xx={[(s['url'].split('/',3)[-1][:40], s['status']) for s in st]} ionicons={i['ionicons']} scrollW={i['scrollW']}/{i['width']}")
    print(name, "close:", dev.get("close"), "receipt:", dev.get("receipt"))
