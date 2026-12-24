"""Stage the two Studio routes in a separate document root."""
from pathlib import Path
from shutil import copy2
import argparse

ROOT = Path(__file__).resolve().parents[1]


def build(out):
    out = Path(out).resolve()
    src = ROOT / "studio"
    if out in (ROOT, ROOT / "web", src):
        raise ValueError("Use a separate Studio staging directory")
    (out / "assets").mkdir(parents=True, exist_ok=True)
    (out / "ai-audit").mkdir(exist_ok=True)
    for name in ("identity.css", "mark.webp", "paper.webp", "dots.svg",
                 "inter-latin-700-normal.woff2", "inter-latin-900-normal.woff2", "OFL.txt"):
        copy2(ROOT / "web/assets" / name, out / "assets" / name)
    for name in ("orbits.webp", "mobile.webp", "blue.webp"):
        copy2(src / name, out / name)
    page = (src / "index.html").read_text()
    (out / "index.html").write_text(page)
    (out / "ai-audit/index.html").write_text(page.replace('"assets/', '"../assets/')
        .replace('"guides.html', '"../guides.html'))
    # The production installer retains the existing signup form when available.
    if not (out / "guides.html").exists():
        copy2(src / "guides.html", out / "guides.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
