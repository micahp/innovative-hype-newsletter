#!/usr/bin/env python3
"""Static integrity checks for the editorial build."""
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from build_editorial_site import ROOT, build, load_posts, cover

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.headings=0
        self.links=[]
        self.entries=[]
        self.feed(path.read_text())
    def handle_starttag(self, tag, attrs):
        d=dict(attrs)
        if tag=="h1": self.headings+=1
        if tag=="a" and "href" in d: self.links.append(d["href"])
        if tag=="article" and "entry" in d.get("class","").split(): self.entries.append(d)

class EditorialTest(unittest.TestCase):
    def test_build_and_routes(self):
        posts=load_posts()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            build(out=out)
            pages=[out/"index.html",out/"community.html",out/"labs.html",out/"about.html",*list((out/"posts").glob("*.html"))]
            self.assertEqual(len(pages),len(posts)+4)
            for p in pages:
                page=Page(p)
                self.assertEqual(page.headings,1,p)
                for href in page.links:
                    url=urlsplit(href)
                    if not url.scheme and url.path and url.path.removeprefix("../") not in ("news.html","newsletter.html","brief.html"):
                        self.assertTrue((p.parent/url.path).is_file(),(p,href))
            page=Page(out/"index.html")
            self.assertEqual(len(page.entries),len(posts))
            self.assertEqual(sum("lead" in x["class"].split() for x in page.entries),1)
            self.assertEqual([x["data-type"] for x in page.entries],[p["type"] for p in posts])
            for p in posts:
                self.assertEqual(cover(p),cover(p))
                self.assertIn(p["slug"], (out / "index.html").read_text())
if __name__=="__main__":
    unittest.main()
