"""Crude-oil focused news fetcher and rule-based market-impact classifier."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote
import re
import xml.etree.ElementTree as ET

import requests

# Keep queries tightly focused on factors that can move crude-oil prices.
QUERIES = [
    'crude oil OPEC production supply demand',
    'crude oil EIA inventory stocks API inventory',
    'Middle East oil supply disruption shipping sanctions',
    'Russia oil exports production sanctions',
    'China crude oil demand refinery imports',
]

BULLISH = {
    'supply cut': 3, 'production cut': 3, 'output cut': 3, 'opec+ cuts': 3,
    'supply disruption': 3, 'production outage': 3, 'oil outage': 3,
    'shipping disruption': 3, 'strait of hormuz': 3, 'oil export halt': 3,
    'sanctions': 2, 'geopolitical tension': 2, 'escalation': 2,
    'inventory draw': 3, 'crude stocks fall': 3, 'stockpiles fall': 3,
    'inventories decline': 3, 'demand rises': 2, 'demand growth': 2,
    'strong demand': 2, 'refinery runs rise': 2,
}

BEARISH = {
    'production increase': 3, 'output increase': 3, 'supply increase': 3,
    'opec+ raises': 3, 'production boost': 3, 'oil exports resume': 2,
    'inventory build': 3, 'crude stocks rise': 3, 'stockpiles rise': 3,
    'inventories increase': 3, 'demand falls': 3, 'demand slump': 3,
    'weak demand': 2, 'demand slowdown': 2, 'china slowdown': 2,
    'refinery runs fall': 2,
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
    text = re.sub(r'\s+', ' ', title.lower())
    bullish_score = sum(weight for phrase, weight in BULLISH.items() if phrase in text)
    bearish_score = sum(weight for phrase, weight in BEARISH.items() if phrase in text)

    # Explicit inventory wording is interpreted directionally only when the headline says
    # stocks rose/fell; generic inventory headlines remain neutral.
    if bullish_score > bearish_score and bullish_score >= 2:
        return 'Bullish', bullish_score, 'Headline suggests tighter supply or stronger demand; this can put upward pressure on crude oil.'
    if bearish_score > bullish_score and bearish_score >= 2:
        return 'Bearish', -bearish_score, 'Headline suggests higher supply or weaker demand; this can put downward pressure on crude oil.'
    if bullish_score and bearish_score:
        return 'Neutral / Mixed', bullish_score - bearish_score, 'Headline contains conflicting price drivers; direction is not clear from the headline alone.'
    return 'Neutral / Mixed', 0, 'No clear directional crude-oil impact could be established from the headline alone.'


def fetch_crude_news(limit=15, max_age_hours=72):
    """Return newest deduplicated crude-oil headlines with an indicative impact label."""
    items, seen = [], set()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max_age_hours)
    headers = {'User-Agent': 'Mozilla/5.0 COMMODEX crude-oil news reader'}

    for query in QUERIES:
        url = (
            'https://news.google.com/rss/search?q='
            + quote(query + ' when:3d')
            + '&hl=en-IN&gl=IN&ceid=IN:en'
        )
        try:
            response = requests.get(url, timeout=12, headers=headers)
            response.raise_for_status()
            root = ET.fromstring(response.content)
        except (requests.RequestException, ET.ParseError):
            continue

        for node in root.findall('.//item'):
            title = (node.findtext('title') or '').strip()
            link = (node.findtext('link') or '').strip()
            published = (node.findtext('pubDate') or '').strip()
            source_node = node.find('source')
            source = (source_node.text or '').strip() if source_node is not None else 'Google News'
            if not title or not link:
                continue

            published_dt = _published_datetime(published)
            if published_dt and published_dt < cutoff:
                continue

            # Google RSS often appends " - Publisher" to the title; use the headline
            # portion for deduplication while preserving the original display title.
            dedup_title = re.sub(r'\s+-\s+[^-]+$', '', title).lower()
            dedup_title = re.sub(r'[^a-z0-9]+', ' ', dedup_title).strip()
            if dedup_title in seen:
                continue
            seen.add(dedup_title)

            impact, score, reason = _classify(title)
            items.append({
                'title': title,
                'link': link,
                'published': published,
                'published_dt': published_dt,
                'source': source or 'Google News',
                'impact': impact,
                'impact_score': score,
                'reason': reason,
            })

    # Newest first; undated results are placed after dated results.
    items.sort(key=lambda x: x['published_dt'] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items[:max(1, int(limit))]
