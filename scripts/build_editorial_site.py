#!/usr/bin/env python3
"""Build the authored publication. No network requests or runtime CMS."""
import argparse
import hashlib
import html
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PAPER, BLUE, RED, GOLD, INK = "#f1eadb", "#234a9c", "#c74733", "#e9ad35", "#202020"
SUBSTACK = "https://innovativehype.substack.com"
TYPES = ("Article", "Research", "Announcement", "Podcast")
e = html.escape

def url(value):
    if not value:
        return ""
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Expected HTTPS URL: " + value)
    return e(value, quote=True)

def circle(x, y, r, fill, extra=""):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" {extra}/>'

def svg(w, h, content, cls="art"):
    return f'<svg class="{cls}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false">{content}</svg>'

def hero_art():
    shapes = "".join(circle(x, 84, 56, c) + circle(x, 84, 28, PAPER) for x,c in zip((95,245,395,545),(BLUE,RED,GOLD,INK)))
    return svg(640,168, f'<rect width="640" height="168" fill="{PAPER}"/>'+shapes,"brand-art")

def cover(post):
    seed = int(hashlib.sha256(post["slug"].encode()).hexdigest()[:8], 16)
    typ = post["type"]
    motif = post.get("motif") or ({"Article":("overlap","orbit","rings"),"Research":("grid","cluster","rings"),"Announcement":("cluster","rings"),"Podcast":("rings","orbit","grid")}[typ][seed%({"Article":3,"Research":3,"Announcement":2,"Podcast":3}[typ])])
    bg = {"Article":(GOLD,INK,BLUE),"Research":(BLUE,INK),"Announcement":(RED,BLUE),"Podcast":(INK,GOLD)}[typ][seed%({"Article":3,"Research":2,"Announcement":2,"Podcast":2}[typ])]
    if post["slug"] == "ai-agents-learning-cohort": bg=BLUE
    if post["slug"] == "wild-ai-austin": bg=RED
    fg = INK if bg == GOLD else PAPER
    accent = BLUE if bg == GOLD else GOLD
    body = f'<rect width="600" height="400" fill="{bg}"/>'
    if motif == "overlap":
        body += circle(250,200,120,fg)+circle(350,200,120,PAPER if bg==GOLD else accent,'opacity=".88"')
    elif motif == "rings":
        for r in (145,105,65,25):
            body += circle(300,200,r,"none",f'stroke="{fg}" stroke-width="19"')
    elif motif == "cluster":
        for x,y in ((300,65),(425,155),(380,295),(220,295),(175,155)):
            body += circle(x,y,42,fg)
        body += circle(300,200,57,accent)
    elif motif == "grid":
        for i,(x,y) in enumerate(((232,132),(368,132),(232,268),(368,268))):
            body += circle(x,y,55, (fg,accent,fg,fg)[i])
    else:
        body += circle(300,200,142,"none",f'stroke="{fg}" stroke-width="20"')+circle(300,200,73,fg)+circle(300,58,30,accent)
    return svg(600,400,body)

def load_posts(root=ROOT):
    path = root/"corpus/substack_posts.jsonl"
    archive = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not archive: raise ValueError("Substack archive is empty")
    rows = []
    for p in archive:
        body = p["text"].strip()
        if not body: raise ValueError("Missing body: "+p["slug"])
        summary = re.sub(r"\s+", " ",body)
        summary = summary[:220].rsplit(" ",1)[0]+"…" if len(summary)>220 else summary
        typ = "Podcast" if "podcast" in p["title"].lower() else "Article"
        rows.append(dict(slug=p["slug"],title=p["title"].strip(),date=p["date"][:10],type=typ,summary=summary,body=body,source=p["link"]))
    rows += [p for p in json.loads((root/"editorial/announcements.json").read_text()) if p.get("published") is True]
    seen=set()
    for p in rows:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",p["slug"]) or p["slug"] in seen: raise ValueError("Invalid or duplicate slug: "+p["slug"])
        seen.add(p["slug"]); date.fromisoformat(p["date"])
        if p["type"] not in TYPES or not all(p[k].strip() for k in ("title","summary","body")): raise ValueError("Invalid post: "+p["slug"])
        url(p.get("source"))
    return sorted(rows,key=lambda p:p["date"],reverse=True)

def layout(title,body,active="",prefix="",description="Research, ideas, experiments and a community of builders."):
    nav = "".join(f'<a href="{prefix}{path}"'+(' aria-current="page"' if label==active else '')+f'>{label}</a>' for label,path in (("Latest","index.html"),("Community","community.html"),("Labs","labs.html"),("News","news.html"),("About","about.html")))
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | Innovative Hype</title><meta name="description" content="{e(description)}"><link rel="icon" href="{prefix}assets/images/favicon.ico"><link rel="stylesheet" href="{prefix}assets/editorial.css"><script defer src="{prefix}assets/editorial.js"></script></head>
<body><div class="wrap"><header class="masthead"><a class="brand" href="{prefix}index.html">innovative hype.</a><nav class="nav" aria-label="Main navigation">{nav}</nav><button class="theme" type="button" aria-label="Change color theme">◐</button></header>
<main>{body}</main><footer class="footer"><a class="brand" href="{prefix}index.html">innovative hype.</a><div><a href="{SUBSTACK}/subscribe">Newsletter</a> · <a href="{prefix}newsletter.html#podcast">Podcast</a> · <a href="{prefix}brief.html">The Brief</a> · <a href="https://studio.innovativehype.xyz/">Studio</a></div></footer></div></body></html>'''

def metadata(p):
    d=date.fromisoformat(p["date"])
    return f'{e(p["type"])} · {d.strftime("%b")} {d.day}, {d.year}'

def href(p): return f'posts/{p["slug"]}.html'

def card(p,lead=False):
    return f'<article class="entry{" lead" if lead else ""}" data-type="{e(p["type"])}"><a href="{href(p)}" tabindex="-1" aria-hidden="true">{cover(p)}</a><div><p class="meta">{metadata(p)}</p><h2><a href="{href(p)}">{e(p["title"])}</a></h2><p class="dek">{e(p["summary"])}</p></div></article>'

def write(path, text):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text,encoding="utf-8")

def build(root=ROOT,out=None):
    out=out or root/"web"
    posts=load_posts(root)
    settings=json.loads((root/"editorial/settings.json").read_text())
    signup=url(settings.get("cohort_signup_url")); discord=url(settings.get("discord_invite_url"))
    filters="".join(f'<button type="button" data-filter="{t}" aria-pressed="{str(t=="All").lower()}">{t if t=="All" else t+"s" if t!="Research" else t}</button>' for t in ("All",*TYPES))
    hero=f'<section class="hero">{hero_art()}<h1>Exploring the future of technology.</h1><p>Research, ideas, experiments and a community of builders.</p><div class="actions"><a class="button" href="{SUBSTACK}/subscribe">Subscribe to the newsletter</a><a class="text-link" href="community.html">Join the community</a></div></section>'
    feed=f'<section aria-label="Latest publications"><div class="section-head"><h2>Latest</h2><div class="filters" aria-label="Filter publications">{filters}</div></div><p class="meta" id="feed-status" aria-live="polite">{len(posts)} posts</p><div class="feed">'+''.join(card(p,i==0) for i,p in enumerate(posts))+'</div></section>'
    write(out/"index.html",layout("Latest",hero+feed,"Latest"))
    for p in posts:
        paragraphs="".join(f"<p>{e(para.strip())}</p>" for para in re.split(r"\n\s*\n",p["body"]) if para.strip())
        source=f'<p class="source">Originally published on Substack. <a class="text-link" href="{url(p["source"])}">View the original with its media and links.</a></p>' if p.get("source") else ""
        action=""
        if p["slug"]=="ai-agents-learning-cohort":
            action=f'<p><a class="button" href="{signup}">Sign up for the cohort</a></p>' if signup else f'<p><a class="text-link" href="{SUBSTACK}/subscribe">Subscribe for registration updates</a></p>'
        body=f'<article class="reading"><a class="text-link" href="../index.html">← Latest</a><p class="meta">{metadata(p)}</p><h1>{e(p["title"])}</h1>{cover(p)}<div class="body">{paragraphs}{action}</div>{source}</article>'
        write(out/href(p),layout(p["title"],body,prefix="../",description=p["summary"]))
    announcements=[p for p in posts if p["type"]=="Announcement"]
    community='<section class="reading"><h1>Community</h1><p>Learn, build and share with people exploring technology.</p><div class="directory">'+''.join(f'<article>{cover(p)}<h2><a href="{href(p)}">{e(p["title"])}</a></h2><p>{e(p["summary"])}</p><a class="text-link" href="{href(p)}">Details</a></article>' for p in announcements)+'</div>'
    community+=(f'<p><a class="button" href="{signup}">Sign up for the AI agents cohort</a></p>' if signup else f'<p>Registration details are coming soon. <a class="text-link" href="{SUBSTACK}/subscribe">Get updates by email.</a></p>')
    if discord: community+=f'<p><a class="button" href="{discord}">Join the Discord</a></p>'
    write(out/"community.html",layout("Community",community+"</section>","Community"))
    write(out/"labs.html",layout("Labs",'<section class="reading"><h1>Labs</h1><p>Explore the products and experiments behind Innovative Hype.</p><div class="directory"><article><h2><a href="https://studio.innovativehype.xyz/">Innovative Hype Studio</a></h2><p>Digital products and media experiments.</p><a class="text-link" href="https://studio.innovativehype.xyz/">Visit the studio</a></article></div></section>',"Labs"))
    write(out/"about.html",layout("About",f'<section class="reading"><h1>About Innovative Hype</h1><div class="body"><p>Innovative Hype is an independent technology publication, digital product and media studio, and community for exploring and building the future.</p><p>Read the latest writing, join community initiatives, or <a class="text-link" href="{SUBSTACK}/subscribe">subscribe to the newsletter</a>.</p></div></section>',"About"))
    print(f"Built {len(posts)} posts ({sum(bool(p.get('source')) for p in posts)} Substack originals) in {out}")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"web")
    args=parser.parse_args()
    build(out=args.out)
