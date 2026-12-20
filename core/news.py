from urllib.parse import quote
import xml.etree.ElementTree as ET
import requests

QUERIES = [
    "crude oil prices OPEC supply",
    "crude oil inventory EIA",
    "Middle East oil supply geopolitical",
]

def fetch_crude_news(limit=12):
    items, seen = [], set()
    for query in QUERIES:
        url = "https://news.google.com/rss/search?q=" + quote(query + " when:7d") + "&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            response = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0 COMMODEX news reader"})
            response.raise_for_status()
            root = ET.fromstring(response.content)
            for item in root.findall(".//item"):
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                source_el = item.find("source")
                source = (source_el.text or "").strip() if source_el is not None else ""
                key = title.lower()
                if title and key not in seen:
                    seen.add(key)
                    items.append({"title": title, "link": link, "published": pub, "source": source})
        except Exception:
            continue
    return items[:limit]
