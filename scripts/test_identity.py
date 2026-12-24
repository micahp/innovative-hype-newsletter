"""Run after building the publication. Chromium tests require Playwright."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
from playwright.sync_api import sync_playwright
from build_studio import ROOT, build

with TemporaryDirectory() as tmp, sync_playwright() as p:
    studio = Path(tmp)
    build(studio)
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def serve(route):
        from urllib.parse import urlparse
        url = urlparse(route.request.url)
        base = studio if url.hostname == "studio.innovativehype.xyz" else ROOT / "web"
        path = base / url.path.lstrip("/")
        if path.is_dir():
            path = path / "index.html"
        if not path.is_file():
            errors.append(str(path))
            return route.abort()
        route.fulfill(path=path)

    page.route("**/*", serve)
    home = "https://innovativehype.xyz/"
    for width in (320, 390, 760, 761, 1122, 1440, 1920):
        page.set_viewport_size({"width":width, "height":900})
        for address in (home, home+"community.html", home+"labs.html",
                        "https://studio.innovativehype.xyz/", "https://studio.innovativehype.xyz/ai-audit/"):
            page.goto(address)
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, address)
            assert page.evaluate("Array.from(document.images).every(img => img.naturalWidth)")
    page.goto(home)
    page.locator('[data-filter="Research"]').click()
    assert page.locator(".entry:visible").count() == 1
    page.locator(".check").click()
    assert page.url.endswith("remember-a-correction.html")
    page.locator(".button").click()
    assert page.url.endswith("/ai-audit/")
    page.locator(".check").click()
    assert page.url.endswith("#sample")
    assert page.locator(".choices .cta").get_attribute("href") == "https://calendly.com/geoppls"
    page.goto(home)
    page.locator(".ribbon").click()
    assert page.url.endswith("/ai-audit/")
    page.get_by_text("Get the field guides").click()
    assert page.url.endswith("guides.html#start")
    page.goto(home)
    page.locator(".notices a").last.click()
    assert page.locator(".button").get_attribute("href").startswith("https://docs.google.com/forms/")
    assert not errors, errors
    print("35 layout checks and navigation checks passed")
    browser.close()
