
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Check the local research report links, layout, and images."""
import json
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import sync_playwright

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT = ROOT / 'experiments' / 'methodology_review'


def main():
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        for width, height in [(1440, 1000), (390, 844)]:
            page = browser.new_page(viewport={'width': width, 'height': height})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((OUT / 'report.html').as_uri())
            assert page.evaluate('document.body.scrollWidth <= innerWidth')
            assert page.locator('img').evaluate_all(
                '(imgs) => imgs.every(i => i.complete && i.naturalWidth > 0)')
            for href in page.locator('a').evaluate_all(
                    '(links) => links.map(a => a.getAttribute("href"))'):
                if not href.startswith(('https:', '#')):
                    assert (OUT / unquote(href)).exists(), href
            assert not errors
            page.screenshot(path=str(OUT / f'qa_top_{width}.png'))
            page.screenshot(path=str(OUT / f'qa_full_{width}.png'), full_page=True)
            results.append({'width': width, 'height': height, 'overflow': False,
                            'images_loaded': True, 'errors': errors})
            page.close()
        browser.close()
    result = {'status': 'passed', 'browsers': results, 'new_vlm_calls': 0,
              'schema_changed': False,
              'not_validated': 'method performance on our videos; external source availability'}
    (OUT / 'check_result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
