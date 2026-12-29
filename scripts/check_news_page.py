"""Optional Playwright smoke test against a local, unpublished build."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("pool", type=Path)
parser.add_argument("--brief", type=Path)
parser.add_argument("--chromium")
args = parser.parse_args()
pool = json.loads(args.pool.read_text())
brief = args.brief.read_text() if args.brief else '{"cards":[]}'
page_path = Path(__file__).resolve().parents[1] / "web" / "index.html"
ranked = sorted([a for a in pool["articles"] if not a["_noise"]], key=lambda x: -x["_score"])
top = [a["link"] for a in ranked if a["top"]]
assert len(set(top)) == len(top) == pool["ranking"]["top_n"]
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=args.chromium)
    for width in (390, 1440):
        page = browser.new_page(viewport={"width": width, "height": 900})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.route("**/*", lambda route: route.abort())
        page.route("https://test.invalid/", lambda r: r.fulfill(path=page_path, content_type="text/html"))
        page.route("**/articles.json", lambda r: r.fulfill(json=pool))
        page.route("**/brief-cards.json*", lambda r: r.fulfill(body=brief, content_type="application/json"))
        page.goto("https://test.invalid/")
        page.wait_for_selector(".top-card")
        links = "els => els.map(a => a.getAttribute('href'))"
        assert page.locator(".top-card a").evaluate_all(links) == top
        for cat in ("sports", "business", "technology", "culture"):
            page.locator(f'[data-cat="{cat}"]').click()
            expected = [a["link"] for a in ranked if a["category"] == cat]
            assert not errors, errors
            actual = page.locator("#contentSections .card a").evaluate_all(links)
            assert actual == expected, cat
        assert not errors, errors
        print(width, "Top News and all four tab orders match")
        page.close()
    browser.close()
