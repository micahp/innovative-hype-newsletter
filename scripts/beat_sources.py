"""Direct publisher feeds, with publisher-scoped discovery for missing RSS."""
from urllib.parse import quote_plus

# (category, domain or path scope, optional direct RSS)
ADDITIONS = {
    "Houston Chronicle": ("business", "houstonchronicle.com", ""),
    "ABC13 Houston": ("business", "abc13.com", "https://abc13.com/feed/"),
    "Community Impact": ("business", "communityimpact.com", ""),
    "KXAN": ("business", "kxan.com", "https://www.kxan.com/feed/"),
    "Houston Public Media": ("business", "houstonpublicmedia.org", "https://www.houstonpublicmedia.org/feed/"),
    "Texas Comptroller": ("business", "comptroller.texas.gov/about/media-center/news", ""),
    "San Antonio Express-News": ("business", "expressnews.com", ""),
    "The Eagle": ("business", "theeagle.com", ""),
    "Texas Observer": ("business", "texasobserver.org", "https://www.texasobserver.org/feed/"),
    "FOIAball": ("sports", "foiaball.com", ""),
    "ProPublica": ("business", "propublica.org", "https://feeds.propublica.org/propublica/main"),
    "Sportico": ("sports", "sportico.com", "https://www.sportico.com/feed/"),
    "FBSchedules": ("sports", "fbschedules.com", "https://fbschedules.com/feed/"),
    "theScore": ("sports", "thescore.com", ""),
    "Chronicle Sports": ("sports", "dukechronicle.com sports", ""),
    "Daily Texan Sports": ("sports", "thedailytexan.com sports", "https://thedailytexan.com/category/sports/feed/"),
    "Office Magazine": ("culture", "officemagazine.net", ""),
    "Channel 5": ("culture", "", "https://www.youtube.com/feeds/videos.xml?channel_id=UC-AQKm7HUNMmxjdS371MSwg"),
    "Texas Historical Commission": ("culture", "thc.texas.gov", ""),
    "National Security Archive": ("culture", "nsarchive.gwu.edu", ""),
    "FreightWaves": ("technology", "freightwaves.com", "https://www.freightwaves.com/feed"),
    "Institute for Justice": ("business", "ij.org", "https://ij.org/press-release/feed/"),
    "Kodiak AI": ("technology", "kodiak.ai/news", ""),
    "College Station": ("business", "cstx.gov", ""),
    "DOJ Press Releases": ("business", "justice.gov/opa/pr", ""),
}

REPAIR = {
    "Texas Tribune": "texastribune.org",
    "Winsidr": "winsidr.com",
    "NYT Business": "nytimes.com/business", "Fox Business": "foxbusiness.com",
    "VentureBeat AI": "venturebeat.com AI", "Import AI": "importai.substack.com",
    "Economist": "economist.com/business",
    "CoinDesk": "coindesk.com", "CoinDesk Markets": "coindesk.com/markets",
    "DeepMind Blog": "deepmind.google/blog", "Anthropic Research": "anthropic.com/research",
    "Meta AI Blog": "about.fb.com AI", "ESPN": "espn.com",
    "Sports Business Journal": "sportsbusinessjournal.com", "The Athletic": "nytimes.com/athletic",
    "Bleacher Report": "bleacherreport.com", "Hypebeast": "hypebeast.com",
    "Complex": "complex.com", "AP": "apnews.com", "Indie Hackers": "indiehackers.com",
    "Texas Monthly": "texasmonthly.com", "Austin Chronicle": "austinchronicle.com",
}
HN = {
    "Hacker News (AI)": r"ai|ml|llms?|gpt|claude|gemini|artificial intelligence",
    "HN (Business)": r"business|startups?|ipo|acquisitions?|founders?|acquires|funding",
    "HN (Sports)": r"sports?|nba|nfl|mlb|ufc|football|basketball|baseball|soccer",
}


def discovery(scope):
    return ("https://news.google.com/rss/search?q=" + quote_plus("site:" + scope + " when:30d")
            + "&hl=en-US&gl=US&ceid=US:en")


def configure(feeds):
    for name, (category, scope, url) in ADDITIONS.items():
        feeds.append(dict(name=name, category=category, url=url or discovery(scope),
                          scope=scope, gnews=not url))
    corrected = {
        "Austin Chronicle": "https://www.austinchronicle.com/feed/",
        "DeepMind Blog": "https://deepmind.google/blog/rss.xml",
        "ESPN": "https://www.espn.com/espn/rss/news?section=news",
        "CoinDesk Markets": "https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml",
    }
    for feed in feeds:
        name = feed["name"]
        if name in REPAIR:
            feed["scope"] = REPAIR[name]
            feed.pop("fallback", None)
        if name in ("Daily Texan Sports", "Chronicle Sports"):
            feed["pattern"] = r"sports?|blue devils?|longhorns?|basketball|football|soccer|baseball|bowl|ncaa|coach|athletics?"
        if name == "Meta AI Blog":
            feed["pattern"] = r"AI|artificial intelligence|llama"
        if name in HN:
            query = {"Hacker News (AI)": "AI", "HN (Business)": "startup", "HN (Sports)": "football"}[name]
            feed.update(url="https://hnrss.org/newest?count=100", pattern=HN[name],
                        search="https://hn.algolia.com/api/v1/search_by_date?tags=story&query=" + query + "&hitsPerPage=50",
                        fallback="https://hnrss.org/frontpage?count=100")
        if name in corrected:
            feed["url"] = corrected[name]
        if name == "CoinDesk Markets":
            feed["section"] = "/markets/"
