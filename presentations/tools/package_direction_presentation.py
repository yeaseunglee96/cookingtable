
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Build and verify a portable, offline copy of the HTML presentation."""

import argparse
import base64
import html
from html.parser import HTMLParser
import json
import mimetypes
from pathlib import Path
import zipfile


ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
SOURCE = ROOT / "presentations" / "robotable_direction"


class PortableHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []
        self.scripts = []
        self.skip_script = False
        self.assets = set()

    def data_uri(self, name):
        path = (SOURCE / name).resolve()
        if not path.is_relative_to(SOURCE.resolve()):
            raise ValueError(f"Asset outside presentation: {name}")
        self.assets.add(name)
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "link" and values.get("rel") == "preload":
            return
        if tag == "link" and values.get("rel") == "stylesheet":
            css = (SOURCE / values["href"]).read_text(encoding="utf-8")
            css = css.replace('url("assets/PretendardVariable.woff2")',
                              'url("' + self.data_uri("assets/PretendardVariable.woff2") + '")')
            self.parts.append("<style>" + css + "</style>")
            return
        if tag == "script" and "src" in values:
            self.scripts.append((SOURCE / values["src"]).read_text(encoding="utf-8"))
            self.skip_script = True
            return
        if tag in {"img", "video", "source"}:
            attrs = [(key, self.data_uri(value) if key in {"src", "poster"} else value)
                     for key, value in attrs]
            self.parts.append("<" + tag + "".join(
                " " + key if value is None else ' ' + key + '="' + html.escape(value, quote=True) + '"'
                for key, value in attrs) + ">")
            return
        self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == "script" and self.skip_script:
            self.skip_script = False
            return
        if tag == "body":
            for script in self.scripts:
                self.parts.append("<script>" + script.replace("</script", "<\\/script") + "</script>")
            for name in ("lucide-LICENSE.txt", "Pretendard-LICENSE.txt"):
                license_text = (SOURCE / "assets" / name).read_text(encoding="utf-8")
                self.parts.append("<!-- " + name + "\n" + license_text.replace("--", "- -") + " -->")
        self.parts.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.skip_script:
            self.parts.append(data)

    def handle_entityref(self, name):
        self.parts.append("&" + name + ";")

    def handle_charref(self, name):
        self.parts.append("&#" + name + ";")

    def handle_comment(self, data):
        self.parts.append("<!--" + data + "-->")

    def handle_decl(self, decl):
        self.parts.append("<!" + decl + ">")


def verify(path):
    from playwright.sync_api import sync_playwright

    errors = []
    requests = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path="C:/Program Files/Google/Chrome/Application/chrome.exe", headless=True)
        context = browser.new_context(viewport={"width": 1920, "height": 1080}, offline=True)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests.append(request.url))
        page.goto(path.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        page.wait_for_function("document.querySelectorAll('.rank-bars > *').length === 431")
        assert page.title().endswith("\uB85C\uBCF4\uD130\uBE14 \uAE30\uC5C5\uC5F0\uACC4")
        assert page.locator(".slide").count() == 15
        assert page.evaluate("Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)")
        assert page.evaluate("document.fonts.check('16px Pretendard')")
        assert page.locator(".toolbar svg").count() >= 5
        page.locator("#slideSelect").select_option(index=2)
        page.wait_for_function("document.querySelector('#samplingVideo').currentTime > 0.1")
        page.wait_for_timeout(1600)
        durations = page.evaluate("Array.from(document.querySelectorAll('video')).map(v => v.duration)")
        assert all(abs(value - expected) < 0.1 for value, expected in zip(durations, (3, 10, 3)))
        page.locator("#slideSelect").select_option(index=7)
        page.wait_for_function("document.querySelector('#missedVideo').currentTime > 0.1")
        page.locator("#slideSelect").select_option(index=14)
        assert not page.locator("#thanks").get_attribute("hidden")
        assert page.locator("#priorityMarkers .rank-marker").count() == 4
        page.wait_for_timeout(900)
        assert page.locator('#thanks header').evaluate('el => Number(getComputedStyle(el).opacity)') == 0
        page.screenshot(path=str(SOURCE / "qa" / "portable-thanks-images.png"))
        page.wait_for_timeout(5900)
        assert page.locator('#thanks header').evaluate('el => Number(getComputedStyle(el).opacity)') == 1
        assert page.locator('#thanks .company-card').evaluate_all('els => els.every(el => Number(getComputedStyle(el).opacity) === 0)')
        page.screenshot(path=str(SOURCE / "qa" / "portable-thanks.png"))
        page.locator("#slideSelect").select_option(index=8)
        page.wait_for_timeout(1300)
        page.screenshot(path=str(SOURCE / "qa" / "portable-ranks.png"))
        assert not errors, errors
        assert all(url == path.as_uri() or url.startswith("data:") for url in requests), requests
        browser.close()
    return {"slides": 15, "offline": True, "video_durations_seconds": durations,
            "page_errors": errors, "external_asset_requests": 0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--desktop", type=Path, required=True)
    parser.add_argument("--replace-generated", action="store_true")
    args = parser.parse_args()
    name = "\uB85C\uBCF4\uD130\uBE14 \uAE30\uC5C5\uC5F0\uACC4 \uBC1C\uD45C"
    target = args.desktop / (name + ".html")
    archive = target.with_suffix(".zip")
    suffix = 2
    while not args.replace_generated and (target.exists() or archive.exists()):
        target = args.desktop / (name + f" ({suffix}).html")
        archive = target.with_suffix(".zip")
        suffix += 1
    portable = PortableHTML()
    portable.feed((SOURCE / "index.html").read_text(encoding="utf-8"))
    target.write_text("".join(portable.parts), encoding="utf-8")
    result = verify(target)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        zipped.write(target, target.name)
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.namelist() == [target.name]
        assert zipped.read(target.name) == target.read_bytes()
        assert zipped.testzip() is None
    print(json.dumps({"html": str(target), "zip": str(archive),
                      "html_bytes": target.stat().st_size, "zip_bytes": archive.stat().st_size,
                      "embedded_assets": len(portable.assets), "verification": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
