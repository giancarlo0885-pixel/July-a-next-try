from __future__ import annotations
import re, requests, feedparser
from dataclasses import dataclass
from config import ENABLE_NEWS
from api_manager import get_api_settings

POSITIVE = {"beat","growth","surge","rally","gain","record","approval","partnership","profit","upgrade","bullish","strong","breakthrough"}
NEGATIVE = {"miss","loss","fall","drop","lawsuit","probe","fraud","downgrade","bearish","weak","risk","ban","hack","recession","warning"}

@dataclass
class NewsResult:
    sentiment: float
    headlines: list[str]
    source: str

def _score(text):
    words=set(re.findall(r"[a-zA-Z]+",text.lower()))
    p,n=len(words&POSITIVE),len(words&NEGATIVE)
    return 0.0 if p+n==0 else (p-n)/(p+n)

def get_news_sentiment(query: str) -> NewsResult:
    if not ENABLE_NEWS:
        return NewsResult(0.0,[],"Disabled")
    settings=get_api_settings()
    key=settings.values.get("NEWS_API_KEY")
    if key:
        try:
            r=requests.get("https://newsapi.org/v2/everything",
                params={"q":query,"language":"en","sortBy":"publishedAt","pageSize":8,"apiKey":key},timeout=10)
            r.raise_for_status()
            h=[a["title"] for a in r.json().get("articles",[]) if a.get("title")]
            return NewsResult(sum(map(_score,h))/max(1,len(h)),h,"NewsAPI")
        except Exception:
            pass
    try:
        url=f"https://news.google.com/rss/search?q={requests.utils.quote(query)}&hl=en-US&gl=US&ceid=US:en"
        feed=feedparser.parse(url)
        h=[e.title for e in feed.entries[:8]]
        return NewsResult(sum(map(_score,h))/max(1,len(h)),h,"Google News RSS")
    except Exception:
        return NewsResult(0.0,[],"Unavailable")
