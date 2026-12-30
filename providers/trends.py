"""Fetch public topics without sending post content. Match locally after media analysis."""

import html, re, time, threading, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
import httpx
from . import accounts

REGIONS = {
    "PK": "Pakistan",
    "US": "United States",
    "GB": "United Kingdom",
    "IN": "India",
    "CA": "Canada",
    "AU": "Australia",
    "AE": "United Arab Emirates",
    "SA": "Saudi Arabia",
    "DE": "Germany",
    "FR": "France",
    "BR": "Brazil",
    "JP": "Japan",
}
LIMITS = dict(
    instagram=5, facebook=3, twitter=2, linkedin=4, youtube=3, threads=1, tiktok=5
)
_cache = {}
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=4)


def fetch(kind, region):
    if kind == "google":
        r = httpx.get(
            "https://trends.google.com/trending/rss", params={"geo": region}, timeout=5
        )
        r.raise_for_status()
        return [
            item.findtext("title", "")
            for item in ET.fromstring(r.content).findall("./channel/item")
            if not item.findtext("pubDate")
            or time.time() - parsedate_to_datetime(item.findtext("pubDate")).timestamp()
            < 86400
        ]
    if kind == "twitter":
        slug = REGIONS[region].lower().replace(" ", "-")
        r = httpx.get(f"https://trends24.in/{slug}/", timeout=5)
        r.raise_for_status()
        section = re.search(r"<ol[^>]*trend-card__list[^>]*>(.*?)</ol>", r.text, re.S)
        if not section:
            return []
        return [
            html.unescape(x)
            for x in re.findall(r"<a [^>]*trend-link[^>]*>([^<]+)</a>", section[1])
        ]
    a = next(
        (
            a
            for a in accounts._all()
            if a["platform"] == "youtube" and (a.get("via") or "direct") == "direct"
        ),
        None,
    )
    if not a:
        return []
    r = httpx.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params=dict(
            part="snippet", chart="mostPopular", regionCode=region, maxResults=50
        ),
        headers={"Authorization": "Bearer " + accounts._yt_token(a)},
        timeout=5,
    )
    r.raise_for_status()
    tags = []
    for row in r.json()["items"]:
        s = row["snippet"]
        tags.extend(
            re.findall(r"#\w+", s["title"] + " " + s.get("description", ""))[:8]
        )
    return tags


def cached(kind, region):
    key = (kind, region)
    with _lock:
        rows, at = _cache.get(key, ([], 0))
        if time.time() - at < (600 if rows else 60):
            return rows, at
    try:
        rows = fetch(kind, region)[:500]
    except Exception:
        rows = []  # Provider outages must never discard the written post.
    with _lock:
        _cache[key] = (rows, int(time.time()))
        return _cache[key]


def tag(s):
    return re.sub(r"[^\w]", "", s).lower() if isinstance(s, str) else ""


def relevant(topic, text):
    words = re.findall(r"\w+", topic.lower())
    key = tag(topic)
    if (
        not words
        or len(key) < 3
        or len(key) > 45
        or key.isdigit()
        or key
        in {
            "news",
            "trending",
            "viral",
            "video",
            "shorts",
            "fyp",
            "explore",
            "reels",
            "gaming",
            "youtube",
            "tiktok",
            "today",
            "live",
            "game",
            "funny",
            "music",
            "instagram",
        }
    ):
        return False
    return bool(
        re.search(r"(?<!\w)" + r"[\s_-]*".join(map(re.escape, words)) + r"(?!\w)", text)
        or key in re.findall(r"\w+", text)
    )


def suggest(platforms, region, live, context, ranked, per):
    names = {
        "twitter": "Trends24 · X",
        "youtube": "YouTube popular videos",
        "google": "Google Trends · regional searches",
    }
    jobs = {
        k: _pool.submit(cached, k, region)
        for k in names
        if live and (k == "google" or k in platforms)
    }
    out = {}
    for p in platforms:
        if p not in LIMITS:
            continue
        proposed = per.get(p, []) if isinstance(per, dict) else []
        candidates = (
            [tag(x) for x in proposed[:8]] if isinstance(proposed, list) else []
        )
        candidates = [
            t
            for t in candidates
            if 1 < len(t) <= 45 and t not in {"viral", "trending", "fyp", "explorepage"}
        ]
        text = (context + " " + " ".join(ranked + candidates)).lower()
        matches = {}
        checked = []
        for k in (p, "google"):
            if k not in jobs:
                continue
            rows, at = jobs[k].result()
            found = []
            for topic in rows:
                key = tag(topic)
                if (
                    len(matches) < min(2, LIMITS[p])
                    and key not in matches
                    and relevant(topic, text)
                ):
                    matches[key] = True
                    found.append(key)
            checked.append(
                dict(source=names[k], at=at, available=bool(rows), matched=found)
            )
        tags = list(dict.fromkeys([*matches, *candidates, *ranked]))[: LIMITS[p]]
        out[p] = dict(tags=tags, checked=checked)
    return out
