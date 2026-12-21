"""Crude-oil news fetcher and simple directional sentiment summary.

The classifier is headline-based and indicative only; it is not a price forecast.
The public fetch_crude_news() interface is kept compatible with the dashboard.
"""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote
import re
import xml.etree.ElementTree as ET

import requests

QUERIES = (
    "crude oil price OPEC production supply demand",
    "crude oil EIA inventory stocks draw build",
    "Middle East oil supply disruption shipping Strait of Hormuz",
    "Russia crude oil exports production sanctions",
    "China crude oil demand refinery imports",
)

# Positive for crude prices (potential upward pressure).
BULLISH = {
    "supply cut": 3, "production cut": 3, "output cut": 3,
    "opec+ cuts": 3, "opec cuts": 3, "supply disruption": 3,
    "production outage": 3, "oil outage": 3, "shipping disruption": 3,
    "strait of hormuz": 3, "oil export halt": 3, "supply shortage": 3,
    "sanctions": 2, "geopolitical tension": 2, "escalation": 2,
    "inventory draw": 3, "crude stocks fall": 3, "stockpiles fall": 3,
    "inventories decline": 3, "inventories fall": 3, "demand rises": 2,
    "demand growth": 2, "strong demand": 2, "refinery runs rise": 2,
    "imports rise": 2,
}

# Negative for crude prices (potential downward pressure).
BEARISH = {
    "production increase": 3, "output increase": 3, "supply increase": 3,
    "opec+ raises": 3, "opec raises": 3, "production boost": 3,
    "oil exports resume": 2, "inventory build": 3, "crude stocks rise": 3,
    "stockpiles rise": 3, "inventories increase": 3, "inventories rise": 3,
    "demand falls": 3, "demand slump": 3, "weak demand": 2,
    "demand slowdown": 2, "china slowdown": 2, "refinery runs fall": 2,
    "imports fall": 2,
}


def _published_datetime(value):
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _classify(title):
    text = re.sub(r"\s+", " ", (title or "").lower())
    bullish_score = sum(weight for phrase, weight in BULLISH.items() if phrase in text)
    bearish_score = sum(weight for phrase, weight in BEARISH.items() if phrase in text)

    if bullish_score > bearish_score and bullish_score >= 2:
        return (
            "Bullish", bullish_score,
            "News suggests tighter supply or stronger demand, which may support crude prices.",
        )
    if bearish_score > bullish_score and bearish_score >= 2:
        return (
            "Bearish", -bearish_score,
            "News suggests higher supply or weaker demand, which may pressure crude prices.",
        )
    if bullish_score or bearish_score:
        return (
            "Neutral / Mixed", bullish_score - bearish_score,
            "The headline has mixed or insufficient directional signals.",
        )
    return (
        "Neutral / Mixed", 0,
        "No clear crude-oil direction could be identified from the headline.",
    )


def fetch_crude_news(limit=15, max_age_hours=72):
    """Fetch recent, deduplicated crude-oil headlines with indicative impact labels."""
    items = []
    seen = set()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max(1, int(max_age_hours)))
    headers = {"User-Agent": "Mozilla/5.0 (compatible; CrudeOilNews/1.0)"}

    for query in QUERIES:
        url = (
            "https://news.google.com/rss/search?q="
            + quote(query + " when:3d")
            + "&hl=en-IN&gl=IN&ceid=IN:en"
        )
        try:
            response = requests.get(url, timeout=10, headers=headers)
            response.raise_for_status()
            root = ET.fromstring(response.content)
        except (requests.RequestException, ET.ParseError):
            continue

        for node in root.findall(".//item"):
            title = (node.findtext("title") or "").strip()
            link = (node.findtext("link") or "").strip()
            published = (node.findtext("pubDate") or "").strip()
            if not title or not link:
                continue

            published_dt = _published_datetime(published)
            # Exclude dated stories outside the requested window. Keep undated stories
            # because some RSS feeds omit pubDate.
            if published_dt is not None and published_dt < cutoff:
                continue

            dedup_title = re.sub(r"\s+-\s+[^-]+$", "", title).lower()
            dedup_title = re.sub(r"[^a-z0-9]+", " ", dedup_title).strip()
            if not dedup_title or dedup_title in seen:
                continue
            seen.add(dedup_title)

            impact, score, reason = _classify(title)
            items.append({
                "title": title,
                "link": link,
                "published": published,
                "published_dt": published_dt,
                "source": "Google News",
                "impact": impact,
                "impact_score": score,
                "reason": reason,
            })

    oldest = datetime.min.replace(tzinfo=timezone.utc)
    items.sort(key=lambda item: item["published_dt"] or oldest, reverse=True)
    try:
        safe_limit = max(1, min(100, int(limit)))
    except (TypeError, ValueError):
        safe_limit = 15
    return items[:safe_limit]


def get_crude_news_sentiment(limit=15, max_age_hours=72):
    """Return one dashboard-friendly aggregate status, without exposing headlines.

    GREEN = bullish crude-price pressure; RED = bearish pressure;
    YELLOW = neutral/mixed or no usable news.
    """
    items = fetch_crude_news(limit=limit, max_age_hours=max_age_hours)
    bullish = sum(max(0, item["impact_score"]) for item in items)
    bearish = sum(abs(min(0, item["impact_score"])) for item in items)
    net = bullish - bearish

    if len(items) < 2 or abs(net) < 3 or max(bullish, bearish) < 4:
        status = "YELLOW"
        direction = "Neutral / Mixed"
        message = "News sentiment is neutral or unclear"
    elif net > 0:
        status = "GREEN"
        direction = "Bullish"
        message = "News sentiment supports crude-oil prices"
    else:
        status = "RED"
        direction = "Bearish"
        message = "News sentiment pressures crude-oil prices"

    return {
        "status": status,
        "direction": direction,
        "message": message,
        "bullish_score": bullish,
        "bearish_score": bearish,
        "net_score": net,
        "news_count": len(items),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
