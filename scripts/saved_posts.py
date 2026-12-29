"""Offline, fixed-clock diagnostic. Patterns are leads for review, not truth labels."""
import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from copy import deepcopy
if __package__:
    from . import feed_aggregator as engine
else:
    import feed_aggregator as engine

# Recording number and playback seconds, event anchor, distinguishing detail.
# Never import this list into ranking. Each pair must occur in ONE document.
CASES = [
    ("1.00 MKUltra", r"mk.?ultra", r"john marks|foia|destroyed"),
    ("1.50 Kings", r"\bkings\b", r"spongebob|bikini bottom"),
    ("1.54 Fredericksburg", "fredericksburg", "gentrif|short.term rental|displacement"),
    ("1.60 Rose Bowl", "rose bowl", "2006|town lake|last time texas"),
    ("1.70 Sheppard", "nate sheppard", "man of my word|signed a contract|honor.{0,20}commitment"),
    ("1.78 Punkandyo", "punkandyo|anthony asfour", r"\bye\b|kanye"),
    ("1.80 Dallas cemetery", "freedman.?s cemetery", "expressway|highway|central"),
    ("1.85 interview", "gornoski", "zionism|ancestry"),
    ("2.00 mascot joke", "swinney", "toaster|mascot"),
    ("2.10 Heisman", "heisman", "israel|idf|donat.{0,25}soldier"),
    ("2.53 Palestinian player", "musa khaled|mousa khaled", "basketball|nba"),
    ("2.57 GTA hospitals", r"gta (vi|6)|grand theft auto", "hospital|emergency physicians"),
    ("2.65 ownership taxes", "nba|sports owners", "amortiz|avoid.{0,30}tax|tax break"),
    ("2.98 poultry", "wingstop", "tyson"),
    ("2.100 Tulsa", "brent moss", r"\bice\b|immigration|detain"),
    ("2.110 SDSU", "san diego state|sdsu|aztecs", "cancel.{0,65}games|games.{0,60}cancel"),
    ("2.123 Hawaii Bowl", "dan mullen", "santa|hawaii bowl"),
    ("2.151 bowl format", "bowl games|bowl season", "eliminat|non.playoff|24.team"),
    ("2.127 passing records", "passing yards", "single.season.{0,25}leaders|all.time leaders"),
    ("2.163 portal joke", "joseph smith", "byu|portal"),
    ("2.170 Stroud", r"c\.?\s?j\.? stroud", "storage|evict"),
    ("2.177 Kodiak", "kodiak|interstate 2.0", "driverless|autonomous|i.45"),
    ("2.191 owners", "dundon", "herb simon|sell it|safe walking"),
    ("2.200 Vandegrift", "vandegrift|drew sanders", "tcu|college job|christian university"),
    ("2.205 cultivated meat", "cultivated meat|lab.grown|wildtype", "texas"),
    ("2.210 Texas State", r"\btexas state\b", "kinne|coach.{0,25}stay"),
    ("3.00 AOC vote", r"\baoc\b|ocasio.cortez", "israel"),
    ("3.07 Tech losses", "texas tech|mcguire", r"99\.9|97\.9|win probability"),
    ("3.14 TSMC", "tsmc|taiwan semiconductor", "brazos|college station|22.6 billion"),
    ("3.20 recapture", r"\bhisd\b|houston isd|houston school", "recapture|school taxes"),
    ("3.26 Sugar Land", "sugar land", "world cup"),
    ("3.30 Houston suit", "houston", r"(sues?|sued|suit against) (the city of )?houston.{0,160}(\bice\b|immigration)|hpd.{0,80}\bice\b"),
    ("4.02 Cuba", r"\bcuba\b", "israel"),
    ("4.12 Texas bonds", r"\btexas\b|huffines", r"israel.{0,55}bond|bond.{0,55}israel"),
]


def matches(text, pattern):
    return bool(re.search(pattern, text, re.I))


def report(rows, cards):
    ranked = sorted(rows, key=lambda x: -x["_score"])
    top = [x for x in ranked if x["top"]]
    top_positions = {id(a): i for i, a in enumerate(top, 1)}
    texts = [" ".join(a.get(k) or "" for k in ("source", "title", "summary", "_body")) for a in ranked]
    cases = {}
    for name, anchor, detail in CASES:
        events = [i for i, s in enumerate(texts) if matches(s, anchor)]
        leads = [i for i in events if matches(texts[i], detail)]
        def result(i):
            a = ranked[i]
            return dict(rank=i+1, title=a["title"], source=a["source"], url=a["link"],
                        hidden=a["_noise"], slot=top_positions.get(id(a)), signal=a.get("_editorial"))
        cases[name] = dict(anchor_count=len(events), best_anchor=result(events[0]) if events else None,
                           candidates=[result(i) for i in leads[:5]])
        if cards is not None:
            cases[name]["brief_positions"] = [
                i for i, card in enumerate(cards, 1)
                if all(matches(card.get("paragraph", ""), p) for p in (anchor, detail))]
    return dict(rows=len(rows), top=[x["title"] for x in top],
                detail_candidates=sum(bool(v["candidates"]) for v in cases.values()),
                cases=cases)


def replay(snapshot, cards=None):
    now = datetime.fromisoformat(snapshot["updated"].replace("Z", "+00:00")).timestamp()
    rows = deepcopy(snapshot["articles"])
    result = dict(updated=snapshot["updated"], observed=report(rows, cards))
    for a in rows:
        engine.score_article(a, now=now)
    engine.select_top(rows)
    result["rescored"] = report(rows, None)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("--brief", type=Path)
    args = parser.parse_args()
    cards = json.loads(args.brief.read_text())["cards"] if args.brief else None
    print(json.dumps(replay(json.loads(args.pool.read_text()), cards), indent=2))
