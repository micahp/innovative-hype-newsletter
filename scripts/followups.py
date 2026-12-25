#!/usr/bin/env python3
"""followups.py — keep looking for news on stories the desk already kept.

Why this exists (2026-12-13). The desk kept the Tidal AI-music ban in 8 runs
from Nov 25 to Nov 28. On Dec 7 a songwriter sued to keep about 400 of his
songs out of that ban. The suit ran in one outlet, AllHipHop, which no feed
in feed_aggregator.FEEDS carries, and none of the big music feeds picked it
up. So the next chapter of a story the desk had already chosen never reached
the pool.

Adding outlets one at a time does not fix that shape of miss. The fix is to
treat a kept story as a standing search: for a few weeks after the desk keeps
a story, search the news for it by its key terms and put whatever is new into
the same pool the ranker reads, marked as a follow-up of the kept story.

How it works:

  1. KEPT STORIES. Read runs/decisions.jsonl (narrative_desk.py appends one
     row per card verdict) and take the `kept` rows from the last
     IH_FOLLOWUP_WINDOW_DAYS. For each one, join back to that run's
     cards.json + input.json and resolve the card's source headlines with
     card_store.resolve_sources, the same resolver production keys cards by.
     A run dir that is gone leaves the desk headline alone, and that is
     counted.
  2. QUERY. Derive 3 or 4 search terms per story from the desk headline plus
     the source headlines: one or two named things that appear across them
     (the anchor, e.g. "Tidal") plus two topic words they share (e.g. "ban",
     "AI"). Deterministic, no LLM. Stories that derive the same
     query are one story (the Tidal ban was kept 8 times; it is one search).
  3. SEARCH. Google News RSS search, the same free no-key surface the
     Reuters/Axios/Bloomberg feeds already use. At most
     IH_FOLLOWUP_MAX_QUERIES queries per run, newest-kept first, and a query
     is not repeated within IH_FOLLOWUP_RECHECK_HOURS (runs/followups_state.json
     remembers when each ran), so a 2-hour cron does not hammer Google.
  4. FILTER. An item must name the anchor and at least one topic word in its
     title, be published after the desk first kept the story, be no older
     than IH_FOLLOWUP_MAX_ITEM_AGE_H, and not already be in the pool (same
     normalized title the aggregator dedupes on) or be one of the story's own
     source headlines.
  5. OUTPUT. Article dicts shaped like feed_aggregator's gnews items
     (headline-only, `gnews: True`) plus `followup: True` and a `followup_of`
     block naming the kept story. feed_aggregator.main() appends them to the
     pool before scoring, so they rank like everything else. Nothing here
     changes the score formula.

Fail loudly (.claude/skills/fail-loudly). A missing or corrupt
runs/decisions.jsonl or state file RAISES FollowupError; it does not return
an empty list, because an empty follow-up pass looks exactly like a week with
no follow-up news. Every run prints and records every count, including the
zeros, in the `followups` block of web/articles.json, and gates.py G13 reads
that block.

CLI (developer tool; the pipeline calls collect() from feed_aggregator):

    python3 scripts/followups.py --dry-run                 # what would run now
    python3 scripts/followups.py --dry-run --all --match tidal --max-age-h 720
    python3 scripts/followups.py --dry-run --since 2026-11-25 --max-age-h 720 \\
        --story "Tidal bans AI-generated music from its platform" \\
        --source "Tidal Becomes First Streaming Service to Ban AI Music From Its Platform" \\
        --source "Tidal will start banning AI-generated music next month"

--dry-run fetches and prints but writes no state and touches no pool.
"""

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(REPO, "runs")
DECISIONS_PATH = os.path.join(RUNS, "decisions.jsonl")
STATE_PATH = os.path.join(RUNS, "followups_state.json")

# How long after the desk last kept a story we keep searching for it.
WINDOW_DAYS = float(os.environ.get("IH_FOLLOWUP_WINDOW_DAYS", "21"))
# Searches per run. The aggregator runs every 2h; 20 x 12 = 240 a day at most.
MAX_QUERIES = int(os.environ.get("IH_FOLLOWUP_MAX_QUERIES", "20"))
# Do not re-run the same search sooner than this.
RECHECK_HOURS = float(os.environ.get("IH_FOLLOWUP_RECHECK_HOURS", "8"))
# Oldest item we add. Matches feed_aggregator's RETENTION_HOURS: anything
# older would be dropped by the very next persistence merge anyway.
MAX_ITEM_AGE_H = float(os.environ.get("IH_FOLLOWUP_MAX_ITEM_AGE_H", "72"))
# Most follow-ups one story may add per run.
MAX_ITEMS_PER_STORY = int(os.environ.get("IH_FOLLOWUP_MAX_ITEMS", "5"))
# Polite gap between searches.
QUERY_SLEEP_S = float(os.environ.get("IH_FOLLOWUP_SLEEP_S", "1.0"))

GNEWS_SEARCH = ("https://news.google.com/rss/search?q={q}+when:{d}d"
                "&hl=en-US&gl=US&ceid=US:en")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0.0.0 Safari/537.36")

NAME = "followups_v1_gnews"


class FollowupError(RuntimeError):
    """An input the follow-up pass cannot run without is missing or corrupt."""


# ------------------------------------------------------------ the query

# Words that never make a story searchable: function words, headline filler,
# and time words. A query built from these finds everything.
STOPWORDS = set("""
a an and are as at be been being but by can could did do does for from had has
have he her hers him his how i if in into is it its just may me might more most
my no nor not now of off on once only or our out over own she should so some
such than that the their them then there these they this those through to too
under until up very was we were what when where which while who whom why will
with would you your yours yet also amid after again against all any because
before below between both during each few further here about above across
says said say saying new first last next week weeks month months year years
day days today tonight yesterday tomorrow time times start starts started
make makes made get gets got take takes took go goes going gone come comes
came one two three four five six seven eight nine ten per via still even
ever much many way ways back down report reports reported according
becomes become became plans plan planned set sets amid among vs versus
inside behind big biggest small major latest top early late lot lots
while whose own another other others every than then there's it's here's
call calls ask asks want wants need needs use uses push pushes keep keeps
least end ongoing notes note something nothing anyone everyone whether
january february march april june july august september october november
december monday tuesday wednesday thursday friday saturday sunday
""".split())


def _norm_title(t):
    """The aggregator's dedupe key, exactly (feed_aggregator.main)."""
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def _stem(w):
    """Crude, on purpose: ban/bans/banned/banning -> ban, music -> music."""
    w = w.lower()
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            if len(w) >= 3 and w[-1] == w[-2] and w[-1] not in "lsz":
                w = w[:-1]  # bann -> ban, plann -> plan
            return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:['’][A-Za-z]+)?")


def _words(text):
    """Surface words, split on hyphens, possessive 's dropped."""
    out = []
    for m in _WORD.finditer((text or "").replace("-", " ")):
        w = re.sub(r"['’]s$", "", m.group(0))
        w = re.sub(r"['’]", "", w)
        if w:
            out.append(w)
    return out


def _is_acronym(w):
    return 2 <= len(w) <= 5 and w.isupper() and w.isalpha()


def _content(text):
    """[(surface word, stem, word index)] for the non-stopwords of a text."""
    out = []
    for wi, w in enumerate(_words(text)):
        low = w.lower()
        if low in STOPWORDS or (len(low) < 3 and not _is_acronym(w)):
            continue
        s = _stem(low)
        if s in STOPWORDS or s.isdigit():
            continue
        out.append((w, s, wi))
    return out


def derive_query(headline, sources=()):
    """Search terms for one kept story.

    headline: the desk's headline for the card. It is what the desk KEPT, so
      every search term must appear in it.
    sources: the card's source headlines. A source counts only if it shares
      two or more content words with the desk headline: production source
      resolution is loose (a card about AI labs can resolve to a ScreenAI
      paper), and a wrong source must not steer the search.

    Returns {"terms": [...], "anchors": [stem...], "topics": [stem...],
    "context": [stem...], "sources_used": N} with one or two anchors and up
    to two topic words (one when no source agrees), or
    None when the headline names nothing to anchor a search on (a query with
    no named thing in it matches the whole news cycle).

    ANCHOR: a named thing. Capitalized mid-sentence in the desk headline
    (sentence case, written by the desk), not an acronym. A capitalized word
    that only ever LEADS the headline ("Tidal will...") counts when an
    agreeing source also has it capitalized, or when there is no agreeing
    source at all.

    TOPIC: any other content word of the headline. With agreeing sources,
    only words they share with it: what the coverage has in common is the
    story; a word only the desk used is the desk's phrasing. Ranked by how
    many texts carry it, then by length (longer words are more specific;
    acronyms like AI count as long).
    """
    head = _content(headline)
    if not head:
        return None
    head_stems = {s for _, s, _ in head}
    agreeing = []
    for src in sources or ():
        st = {s for _, s, _ in _content(src)}
        if len(st & head_stems) >= 2:
            agreeing.append(src)

    df = {s: 1 for s in head_stems}
    cap_in_source = set()
    surfaces = {}
    for src in agreeing:
        words = _content(src)
        for s in {s for _, s, _ in words}:
            if s in df:
                df[s] += 1
        for w, s, _ in words:
            if w[0].isupper():
                cap_in_source.add(s)
            if s in df:
                surfaces.setdefault(s, []).append(w.lower())

    first, acronym = {}, set()
    lowered, midcap = set(), set()
    for w, s, wi in head:
        first.setdefault(s, wi)
        surfaces.setdefault(s, []).append(w.lower())
        if _is_acronym(w):
            acronym.add(s)
        if not w[0].isupper():
            lowered.add(s)
        elif wi > 0:
            midcap.add(s)

    def is_anchor(s):
        if s in acronym or s in lowered:
            return False
        if s in midcap:
            return True
        return s in cap_in_source or not agreeing

    anchor_set = {s for s in head_stems if is_anchor(s)}
    # A capitalized word followed straight away by another named word is
    # usually a first name ("David Ellison", "Lane Kiffin"); the surname is
    # the better search term, so first names rank after it.
    given = set()
    for (w, s, wi), (w2, s2, wi2) in zip(head, head[1:]):
        if wi2 == wi + 1 and s in anchor_set and s2 in anchor_set:
            given.add(s)
    anchors = sorted(anchor_set,
                     key=lambda s: (-df[s], s in given, first[s]))
    if not anchors:
        return None
    picked = anchors[:1]
    # A second name only when it is as well attested as the first (two weak
    # names AND-ed together find nothing), or when no source agrees, where a
    # second name beats any of the desk's own verbs.
    if len(anchors) > 1 and (not agreeing
                             or df[anchors[1]] >= max(2, df[anchors[0]])):
        picked.append(anchors[1])

    def spec(s):
        return 6 if s in acronym else len(s)

    # Adverbs ("reportedly", "confidentially") are never the story.
    topics = [s for s in head_stems if s not in picked and s not in anchor_set
              and not (s.endswith("ly") and len(s) > 4)
              and (df[s] >= 2 or not agreeing)]
    topics = sorted(topics, key=lambda s: (-df[s], -spec(s), first[s]))
    # Without an agreeing source the topic words are the desk's own choice of
    # words, so search on fewer of them.
    topics = topics[: (2 if agreeing else 1)]
    if not topics:
        return None
    # Shortest surface form seen: "ban" over "banning", "music" over "music's".
    surface = {s: min(v, key=len) for s, v in surfaces.items()}
    terms = [s.upper() if s in acronym else surface[s] for s in picked + topics]
    # What a result must share with the story besides the anchor: any content
    # word of the desk headline. Wider than the search terms on purpose; the
    # search finds candidates, this keeps the ones about the story.
    context = sorted(head_stems - set(picked))
    return {"terms": terms, "anchors": picked, "topics": topics,
            "context": context, "sources_used": len(agreeing)}


def query_string(q):
    return " ".join(q["terms"])


def is_relevant(title, q):
    """The item names the anchor(s) and at least one other word of the desk
    headline ("Tidal" + "AI"/"music"/"ban"...). A title that only names the
    anchor ("Tidal adds lossless tier") is news about the company, not about
    the story."""
    stems = {_stem(w) for w in _words(title)}
    if not all(a in stems for a in q["anchors"]):
        return False
    return any(t in stems for t in q.get("context") or q["topics"])


# ------------------------------------------------------------ kept stories

def _parse_ts(v):
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _read_decisions(path):
    """Every row of runs/decisions.jsonl. Missing or corrupt RAISES."""
    if not os.path.exists(path):
        raise FollowupError(
            f"{path} does not exist. The follow-up pass reads the desk's kept "
            f"stories from it; without it there is nothing to follow.")
    rows = []
    ln = 0
    try:
        with open(path, encoding="utf-8") as f:
            for ln, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    except (OSError, json.JSONDecodeError) as e:
        raise FollowupError(f"{path} is unreadable at line {ln}: {e}") from e
    return rows


_RUN_CACHE = {}


def _run_sources(runs_dir, run, cluster):
    """Source headlines for card `cluster` of run `run`, resolved the way
    production resolves them. None when the run dir or the card is gone."""
    key = (runs_dir, run)
    if key not in _RUN_CACHE:
        try:
            with open(os.path.join(runs_dir, run, "cards.json"), encoding="utf-8") as f:
                cards = json.load(f).get("cards", [])
            with open(os.path.join(runs_dir, run, "input.json"), encoding="utf-8") as f:
                clusters = json.load(f).get("clusters", [])
            _RUN_CACHE[key] = (cards, clusters)
        except (OSError, ValueError):
            _RUN_CACHE[key] = None
    got = _RUN_CACHE[key]
    if got is None:
        return None
    cards, clusters = got
    if not isinstance(cluster, int) or cluster >= len(cards):
        return None
    card = cards[cluster]
    ci = card.get("_cluster_idx")
    if ci is None or ci >= len(clusters):
        return None
    import card_store  # stdlib-only by contract (see its docstring)
    items = clusters[ci].get("items", [])
    picks = card_store.resolve_sources(card, items)
    # Take each pick's headline from its own item, by URL. resolve_sources
    # labels every pick with the title of the LAST item it scored (its
    # `title` variable is left over from the scoring loop), so its headlines
    # are wrong whenever a cluster has more than one item. The URLs, which
    # are what story_key is built from, are right.
    by_url = {it.get("link") or "#": it.get("title") or "" for it in items}
    return [dict(p, headline=by_url.get(p.get("url"), p.get("headline", "")))
            for p in picks]


def load_kept_stories(now, runs_dir=RUNS, window_days=WINDOW_DAYS, match=None):
    """Kept stories from the last `window_days`, grouped by derived query.

    Returns (stories, counts). counts says how many rows were read, kept, in
    the window, joined to their sources, headline-only, and unsearchable."""
    rows = _read_decisions(os.path.join(runs_dir, "decisions.jsonl"))
    cutoff = now - timedelta(days=window_days)
    counts = {"decision_rows": len(rows), "kept_rows": 0, "kept_in_window": 0,
              "joined_sources": 0, "headline_only": 0, "unsearchable": 0,
              "merged_queries": 0}
    by_query = {}
    for r in rows:
        if r.get("verdict") != "kept" or not r.get("headline"):
            continue
        counts["kept_rows"] += 1
        ts = _parse_ts(r.get("timestamp"))
        if ts is None or ts < cutoff or ts > now:
            continue
        sources = _run_sources(runs_dir, r.get("run") or "", r.get("cluster"))
        src_heads = [s.get("headline", "") for s in (sources or []) if s.get("headline")]
        blob = " ".join([r["headline"]] + src_heads).lower()
        if match and match.lower() not in blob:
            continue
        counts["kept_in_window"] += 1
        if src_heads:
            counts["joined_sources"] += 1
        else:
            counts["headline_only"] += 1
        q = derive_query(r["headline"], src_heads)
        if q is None:
            counts["unsearchable"] += 1
            continue
        qs = query_string(q)
        st = by_query.get(qs)
        if st is None:
            st = by_query[qs] = {"query": qs, "q": q, "headline": r["headline"],
                                 "first_kept": ts, "last_kept": ts,
                                 "kept_runs": set(), "source_headlines": [],
                                 "source_names": []}
        st["first_kept"] = min(st["first_kept"], ts)
        if ts >= st["last_kept"]:
            st["last_kept"] = ts
            st["headline"] = r["headline"]
        st["kept_runs"].add(r.get("run"))
        for s in sources or []:
            h = s.get("headline")
            if h and h not in st["source_headlines"]:
                st["source_headlines"].append(h)
            n = s.get("source")
            if n and n not in st["source_names"]:
                st["source_names"].append(n)
    stories = merge_stories(by_query.values())
    counts["merged_queries"] = len(by_query) - len(stories)
    return stories, counts


def merge_stories(groups):
    """One search per story, not per wording. The desk rewrites its headline
    every run, so one story derives several queries ('cathy engelbert retire',
    'commissioner cathy engelbert WNBA'...). Two queries are the same story
    when they share an anchor and at least two terms in all; the
    merged story searches with the query of whichever wording the desk kept
    most often."""
    groups = sorted(groups, key=lambda g: (-len(g["kept_runs"]), -g["last_kept"].timestamp()))
    out = []
    for g in groups:
        home = None
        ga, gt = set(g["q"]["anchors"]), set(g["q"]["topics"])
        for h in out:
            ha, ht = set(h["q"]["anchors"]), set(h["q"]["topics"])
            if ga & ha and len((ga | gt) & (ha | ht)) >= 2:
                home = h
                break
        if home is None:
            out.append(g)
            continue
        home["first_kept"] = min(home["first_kept"], g["first_kept"])
        if g["last_kept"] > home["last_kept"]:
            home["last_kept"] = g["last_kept"]
            home["headline"] = g["headline"]
        home["kept_runs"] |= g["kept_runs"]
        for k in ("source_headlines", "source_names"):
            for v in g[k]:
                if v not in home[k]:
                    home[k].append(v)
    out.sort(key=lambda s: s["last_kept"], reverse=True)
    for s in out:
        s["kept_runs"] = len(s["kept_runs"])
    return out


def adhoc_story(headline, sources, since):
    """One story built by hand, for testing a search without the desk."""
    q = derive_query(headline, sources)
    if q is None:
        raise FollowupError("could not derive a query from the given text")
    return {"query": query_string(q), "q": q, "headline": headline,
            "first_kept": since, "last_kept": since, "kept_runs": 0,
            "source_headlines": list(sources), "source_names": []}


# ------------------------------------------------------------ search

def gnews_url(query, days):
    return GNEWS_SEARCH.format(q=urllib.parse.quote_plus(query), d=int(days))


def http_fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/rss+xml, application/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_gnews_rss(data):
    """Google News RSS -> [{title, link, published, source, _ts}].
    Titles carry " - Outlet"; it is stripped so the title dedupes against the
    same story from a direct feed. Malformed XML RAISES (ParseError)."""
    root = ET.fromstring(data)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = (it.findtext("pubDate") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None and src_el.text else ""
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)].strip()
        if not title:
            continue
        try:
            ts = parsedate_to_datetime(pub).timestamp() if pub else 0
        except (TypeError, ValueError):
            ts = 0
        out.append({"title": title, "link": link, "published": pub,
                    "source": source or "Google News", "_ts": ts})
    return out


# ------------------------------------------------------------ state

def load_state(path=STATE_PATH):
    if not os.path.exists(path):
        return {"queries": {}}
    try:
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError) as e:
        raise FollowupError(
            f"{path} is unreadable ({e}). Refusing to start from empty state, "
            f"which would re-run every search at once. Fix or delete it.") from e
    if not isinstance(st, dict) or not isinstance(st.get("queries"), dict):
        raise FollowupError(f"{path} has no 'queries' map")
    return st


def save_state(state, path=STATE_PATH):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


def due_stories(stories, state, now, recheck_hours=RECHECK_HOURS,
                max_queries=MAX_QUERIES):
    """Newest-kept first, skipping searches run within recheck_hours."""
    due = []
    for s in stories:
        last = _parse_ts((state["queries"].get(s["query"]) or {}).get("last_checked"))
        if last is not None and now - last < timedelta(hours=recheck_hours):
            continue
        due.append(s)
    return due[:max_queries], len(due)


# ------------------------------------------------------------ the pass

def search_story(story, pool_titles, now, fetch=http_fetch,
                 max_item_age_h=MAX_ITEM_AGE_H,
                 max_items=MAX_ITEMS_PER_STORY):
    """Run one story's search. Returns (new_items, tally). Raises on fetch or
    parse failure; the caller counts it."""
    days = max(1, math.ceil(max_item_age_h / 24.0))
    items = parse_gnews_rss(fetch(gnews_url(story["query"], days)))
    tally = {"results": len(items), "off_topic": 0, "before_kept": 0,
             "too_old": 0, "in_pool": 0, "own_source": 0, "over_cap": 0,
             "added": 0}
    own = {_norm_title(h) for h in story["source_headlines"]}
    kept_ts = story["first_kept"].timestamp()
    oldest_ts = now.timestamp() - max_item_age_h * 3600
    out = []
    for it in items:
        n = _norm_title(it["title"])
        if not is_relevant(it["title"], story["q"]):
            tally["off_topic"] += 1
        elif not it["_ts"] or it["_ts"] <= kept_ts:
            tally["before_kept"] += 1
        elif it["_ts"] < oldest_ts:
            tally["too_old"] += 1
        elif n in own:
            tally["own_source"] += 1
        elif n in pool_titles:
            tally["in_pool"] += 1
        elif len(out) >= max_items:
            tally["over_cap"] += 1
        else:
            pool_titles.add(n)
            out.append(it)
    tally["added"] = len(out)
    return out, tally


def to_article(it, story, source_categories):
    cat = "followup"
    for name in story["source_names"]:
        if name in (source_categories or {}):
            cat = source_categories[name]
            break
    return {
        "title": it["title"],
        "link": it["link"],
        "summary": "",
        "gnews": True,  # headline-only: aggregator skips the body fetch
        "source": it["source"],
        "category": cat,
        "published": it["published"],
        "_ts": it["_ts"],
        "_body": "",
        "followup": True,
        "followup_of": {
            "query": story["query"],
            "headline": story["headline"],
            "first_kept": story["first_kept"].isoformat(),
            "last_kept": story["last_kept"].isoformat(),
            "kept_runs": story["kept_runs"],
            "source_headlines": story["source_headlines"][:3],
        },
    }


def collect(pool_titles, source_categories=None, now=None, runs_dir=RUNS,
            state_path=STATE_PATH, fetch=http_fetch, sleep=time.sleep,
            write_state=True, stories=None, ignore_schedule=False,
            match=None, max_item_age_h=MAX_ITEM_AGE_H, verbose=False):
    """The follow-up pass. Returns (articles, meta).

    pool_titles: normalized titles already in the pool (mutated: added items
    join it so two stories cannot add the same article). Raises FollowupError
    when decisions.jsonl or the state file cannot be read."""
    now = now or datetime.now(timezone.utc)
    if stories is None:
        stories, counts = load_kept_stories(now, runs_dir, match=match)
    else:
        counts = {"decision_rows": 0, "kept_rows": 0,
                  "kept_in_window": len(stories), "joined_sources": 0,
                  "headline_only": 0, "unsearchable": 0, "merged_queries": 0}
    state = load_state(state_path) if write_state or not ignore_schedule else {"queries": {}}
    if ignore_schedule:
        due, n_due = stories, len(stories)
    else:
        due, n_due = due_stories(stories, state, now)

    meta = {
        "name": NAME,
        "status": "ok",
        "window_days": WINDOW_DAYS,
        "recheck_hours": RECHECK_HOURS,
        "max_queries": MAX_QUERIES,
        "max_item_age_h": max_item_age_h,
        **counts,
        "stories": len(stories),
        "queries_due": n_due,
        "queries_run": 0,
        "queries_failed": 0,
        "failures": [],
        "results": 0, "off_topic": 0, "before_kept": 0, "too_old": 0,
        "in_pool": 0, "own_source": 0, "over_cap": 0, "added": 0,
        "added_by_query": {},
    }
    articles = []
    for i, story in enumerate(due):
        if i:
            sleep(QUERY_SLEEP_S)
        meta["queries_run"] += 1
        rec = state["queries"].setdefault(story["query"], {})
        try:
            items, tally = search_story(story, pool_titles, now, fetch=fetch,
                                        max_item_age_h=max_item_age_h)
        except (urllib.error.URLError, OSError, ET.ParseError, ValueError) as e:
            meta["queries_failed"] += 1
            reason = f"{type(e).__name__}: {e}"
            meta["failures"].append({"query": story["query"], "error": reason[:200]})
            rec.update({"last_error": reason[:200], "last_attempt": now.isoformat()})
            print(f"  FOLLOWUP XX  '{story['query']}' FAILED: {reason[:120]}")
            continue
        rec.update({"last_checked": now.isoformat(), "last_error": None,
                    "last_results": tally["results"], "last_added": tally["added"]})
        for k, v in tally.items():
            meta[k] += v
        if items:
            meta["added_by_query"][story["query"]] = len(items)
        for it in items:
            articles.append(to_article(it, story, source_categories))
        if verbose or items:
            print(f"  FOLLOWUP OK  '{story['query']}': {tally['results']} results, "
                  f"{tally['added']} added ({tally['off_topic']} off-topic, "
                  f"{tally['before_kept']} before kept, {tally['too_old']} too old, "
                  f"{tally['own_source']} own source, {tally['in_pool']} already in pool)")
            for it in items:
                print(f"      + {it['source']}: {it['title'][:90]}")

    # Forget searches for stories that left the window (only when we looked at
    # every kept story; a --match or ad-hoc pass sees a subset).
    if not match and not ignore_schedule:
        live = {s["query"] for s in stories}
        for qs in list(state["queries"]):
            if qs not in live:
                del state["queries"][qs]
    if write_state:
        save_state(state, state_path)

    if meta["queries_run"] and meta["queries_failed"] == meta["queries_run"]:
        meta["status"] = "all_queries_failed"
    elif not stories:
        meta["status"] = "no_kept_stories"

    print("Follow-ups: %d kept rows in %gd -> %d stories (%d with sources, "
          "%d headline-only, %d unsearchable); %d due, %d run, %d failed; "
          "%d results, %d added (%d off-topic, %d before kept, %d too old, "
          "%d already in pool, %d own source, %d over cap) [%s]"
          % (meta["kept_in_window"], WINDOW_DAYS, meta["stories"],
             meta["joined_sources"], meta["headline_only"], meta["unsearchable"],
             meta["queries_due"], meta["queries_run"], meta["queries_failed"],
             meta["results"], meta["added"], meta["off_topic"],
             meta["before_kept"], meta["too_old"], meta["in_pool"],
             meta["own_source"], meta["over_cap"], meta["status"]))
    return articles, meta


# ------------------------------------------------------------ CLI

def _pool_titles(path):
    try:
        with open(path, encoding="utf-8") as f:
            return {_norm_title(a.get("title")) for a in json.load(f).get("articles", [])}
    except (OSError, ValueError) as e:
        print(f"  (pool not read: {e}; dedupe against the pool is OFF)")
        return set()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="fetch and print; write no state")
    ap.add_argument("--all", action="store_true",
                    help="ignore the recheck interval and query cap")
    ap.add_argument("--match", help="only stories whose text contains this")
    ap.add_argument("--max-age-h", type=float, default=MAX_ITEM_AGE_H)
    ap.add_argument("--story", help="ad-hoc: a desk headline to follow")
    ap.add_argument("--source", action="append", default=[],
                    help="ad-hoc: a source headline (repeatable)")
    ap.add_argument("--since", help="ad-hoc: when the story was kept (ISO date)")
    ap.add_argument("--queries-only", action="store_true",
                    help="print the derived searches and stop (no network)")
    a = ap.parse_args(argv)

    now = datetime.now(timezone.utc)
    stories = None
    if a.story:
        since = _parse_ts(a.since) if a.since else now - timedelta(days=7)
        if since is None:
            ap.error("--since must be an ISO date")
        stories = [adhoc_story(a.story, a.source, since)]
    if a.queries_only:
        if stories is None:
            stories, counts = load_kept_stories(now, match=a.match)
            print(json.dumps(counts))
        for s in stories:
            print(f"{s['last_kept'].date()}  x{s['kept_runs']:<3} {s['query']!r:40} "
                  f"<- {s['headline'][:80]}")
        return 0
    pool = _pool_titles(os.path.join(REPO, "web", "articles.json"))
    arts, meta = collect(pool, now=now, write_state=not a.dry_run,
                         stories=stories, ignore_schedule=a.all or bool(a.story),
                         match=a.match, max_item_age_h=a.max_age_h, verbose=True)
    if a.dry_run:
        for x in arts:
            print(json.dumps({k: x[k] for k in ("title", "source", "published")}))
    return 0 if meta["status"] in ("ok", "no_kept_stories") else 1


if __name__ == "__main__":
    sys.exit(main())
