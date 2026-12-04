"""Company history & development narrative for the report sidebar.

Primary source is Wikipedia (lead extract + History section). A curated
milestone set for the most-requested tickers guarantees the panel has real
content even when Wikipedia is unreachable from the host. Results are cached
in the shared database for 90 days.
"""

import json
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.services.asian_stock_service import _get_db_url, _is_postgres

STORY_TTL_DAYS = 90
_HTTP_TIMEOUT = 6.0

_lock = threading.Lock()
_memory: Dict[str, Dict[str, Any]] = {}

_YEAR_RE = re.compile(r"\b(18|19|20)\d{2}\b")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

CURATED: Dict[str, Dict[str, Any]] = {
    "AAPL": {
        "intro": "Apple designs and markets smartphones, personal computers, tablets, wearables and accessories, and sells a growing portfolio of services including the App Store, Apple Music, iCloud and Apple Pay.",
        "milestones": [
            (1976, "Founded in Cupertino by Steve Jobs, Steve Wozniak and Ronald Wayne; the Apple I ships as a bare board."),
            (1984, "Macintosh introduces the graphical interface to a mass audience."),
            (1997, "Steve Jobs returns as interim CEO and secures a Microsoft investment that stabilises the company."),
            (2001, "iPod launches alongside the first Apple retail stores."),
            (2007, "iPhone redefines the mobile phone and the company's revenue mix."),
            (2015, "Apple Watch opens the wearables category; services become a reported segment."),
            (2020, "Apple Silicon M1 begins the transition away from Intel processors."),
            (2024, "Apple Vision Pro ships, entering spatial computing."),
        ],
    },
    "MSFT": {
        "intro": "Microsoft develops and licenses software, cloud services and devices; its Azure platform, Office franchise and Windows ecosystem anchor enterprise and consumer computing.",
        "milestones": [
            (1975, "Founded by Bill Gates and Paul Allen in Albuquerque."),
            (1980, "IBM contracts Microsoft for MS-DOS, tying the company to the PC standard."),
            (1995, "Windows 95 launches with Internet Explorer at the height of the PC era."),
            (2001, "Xbox enters the console market; Office becomes a subscription-scale franchise."),
            (2010, "Azure general availability marks the shift to cloud computing."),
            (2014, "Satya Nadella becomes CEO and reorients the company around cloud and mobile."),
            (2016, "LinkedIn acquired for $26.2bn, the largest deal in company history at the time."),
            (2023, "Deepened OpenAI partnership brings Copilot assistants across the product line."),
        ],
    },
    "GOOGL": {
        "intro": "Alphabet, Google's parent, earns most revenue from search and network advertising, with YouTube, Android, Cloud and hardware as additional platforms.",
        "milestones": [
            (1998, "Founded by Larry Page and Sergey Brin in a Menlo Park garage."),
            (2004, "IPO completes alongside the launch of Gmail; AdWords scales search advertising."),
            (2005, "Android acquired, later becoming the dominant mobile OS."),
            (2006, "YouTube acquired for $1.65bn in stock."),
            (2008, "Chrome browser ships; Android 1.0 reaches consumers."),
            (2015, "Alphabet holding structure separates Google from moonshot bets."),
            (2023, "Gemini model family launches, consolidating DeepMind and Brain research."),
        ],
    },
    "AMZN": {
        "intro": "Amazon operates global e-commerce marketplaces, Amazon Web Services, advertising and subscription businesses including Prime.",
        "milestones": [
            (1994, "Founded by Jeff Bezos as an online bookstore."),
            (1997, "IPO on Nasdaq; expansion beyond books begins."),
            (2005, "Prime launches, anchoring the subscription flywheel."),
            (2006, "AWS opens cloud infrastructure to external customers."),
            (2007, "Kindle creates the mainstream e-book market."),
            (2017, "Whole Foods acquisition brings physical grocery retail."),
            (2022, "MGM studio acquisition closes, expanding Prime Video content."),
        ],
    },
    "TSLA": {
        "intro": "Tesla designs and manufactures electric vehicles, battery energy storage and solar products, with software and charging networks as differentiators.",
        "milestones": [
            (2003, "Founded by Martin Eberhard and Marc Tarpenning."),
            (2008, "Roadster ships as the first highway-legal serial EV using lithium-ion cells."),
            (2010, "IPO on Nasdaq; Toyota and Daimler take stakes."),
            (2012, "Model S launches and wins widespread industry acclaim."),
            (2017, "Model 3 begins the volume era; company renamed from Tesla Motors to Tesla."),
            (2020, "Shanghai Gigafactory reaches scale; joins the S&P 500."),
            (2022, "Berlin and Texas gigafactories open."),
        ],
    },
    "NVDA": {
        "intro": "NVIDIA designs graphics and accelerated-computing processors; its CUDA platform and data-centre GPUs underpin modern AI training and inference.",
        "milestones": [
            (1993, "Founded by Jensen Huang, Chris Malachowsky and Curtis Priem."),
            (1999, "IPO and GeForce 256, marketed as the first GPU."),
            (2006, "CUDA opens the GPU to general-purpose computing."),
            (2012, "AlexNet trained on GPUs ignites the deep-learning era."),
            (2016, "DGX-1 ships as the first purpose-built AI supercomputer."),
            (2023, "H100 demand surges as generative AI scales; data centre becomes the dominant segment."),
        ],
    },
    "JPM": {
        "intro": "JPMorgan Chase is a global universal bank operating consumer & community banking, corporate & investment bank, commercial banking and asset & wealth management segments.",
        "milestones": [
            (1799, "Bank of the Manhattan Company chartered, the oldest constituent of the firm."),
            (1871, "Drexel, Morgan & Co. founded, predecessor of J.P. Morgan & Co."),
            (2000, "J.P. Morgan & Co. merges with Chase Manhattan to form JPMorgan Chase."),
            (2004, "Bank One acquisition adds the Chase consumer franchise."),
            (2008, "Acquires Bear Stearns and Washington Mutual during the financial crisis."),
            (2023, "Acquires First Republic Bank, expanding wealth management."),
        ],
    },
    "AIG": {
        "intro": "American International Group is a global property-casualty and life insurer serving commercial and retail clients through General Insurance and Life & Retirement businesses.",
        "milestones": [
            (1919, "C.V. Starr founds the predecessor agencies in Shanghai."),
            (1967, "American International Group incorporated as the holding company."),
            (2008, "Federal rescue during the financial crisis leads to a multi-year restructuring."),
            (2012, "Treasury stake fully repaid; company returns to private ownership."),
            (2022, "Corebridge Financial life & retirement unit IPOs, sharpening the P&C focus."),
        ],
    },
    "0700.HK": {
        "intro": "Tencent operates China's largest social platforms (Weixin/WeChat and QQ), a global games portfolio, fintech and business services, and digital content businesses.",
        "milestones": [
            (1998, "Founded in Shenzhen by Ma Huateng and four co-founders."),
            (1999, "OICQ (later QQ) launches as a desktop messenger."),
            (2004, "Listing on the Hong Kong Stock Exchange."),
            (2011, "WeChat launches and becomes China's super-app."),
            (2018, "Cloud and fintech scale into reported growth engines; games resume approvals."),
            (2023, "Hunyuan large model launches across consumer and enterprise products."),
        ],
    },
    "600519.SS": {
        "intro": "Kweichow Moutai distills and sells sauce-aroma baijiu, the premium Chinese spirit, from Maotai town in Guizhou; the brand is a state-controlled listed company.",
        "milestones": [
            (1951, "State distillery established by merging the historic Chengyi and Ronghe workshops."),
            (2001, "Listing on the Shanghai Stock Exchange."),
            (2017, "Becomes the world's most valuable spirits company by market capitalisation."),
            (2022, "iMoutai direct-sales digital platform launches, reshaping distribution."),
            (2023, "Series liquor and international expansion become secondary growth pillars."),
        ],
    },
    "1299.HK": {
        "intro": "AIA Group is the largest independent publicly listed pan-Asian life insurance group, serving retail and corporate customers across 18 markets.",
        "milestones": [
            (1919, "Cornelius Vander Starr founds the predecessor agency in Shanghai."),
            (1992, "Re-enters mainland China as the first foreign life insurer after reform."),
            (2010, "Listing on the Hong Kong Stock Exchange, then the world's third-largest IPO."),
            (2020, "Completes conversion to a wholly foreign-owned enterprise in China."),
        ],
    },
    "2318.HK": {
        "intro": "Ping An Insurance is a Chinese integrated finance group spanning life and property-casualty insurance, banking (Ping An Bank) and technology-driven health services.",
        "milestones": [
            (1988, "Founded in Shekou, Shenzhen, as China's first joint-stock insurer."),
            (2004, "Listing on the Hong Kong Stock Exchange."),
            (2007, "Shanghai A-share listing completes the dual-listing structure."),
            (2016, "Ping An Good Doctor launches the online healthcare platform."),
            (2018, "Technology subsidiaries including OneConnect and Lufax scale toward separate listings."),
        ],
    },
    "9988.HK": {
        "intro": "Alibaba Group operates China commerce marketplaces (Taobao, Tmall), international commerce, cloud intelligence, digital media and logistics (Cainiao).",
        "milestones": [
            (1999, "Founded in Hangzhou by Jack Ma and 17 co-founders."),
            (2003, "Taobao launches against eBay in China consumer e-commerce."),
            (2004, "Alipay separates to solve online payment trust."),
            (2014, "NYSE IPO, then the largest in history."),
            (2019, "Secondary listing in Hong Kong."),
            (2023, "1+6+N reorganisation splits the group into independently run businesses."),
        ],
    },
    "3690.HK": {
        "intro": "Meituan operates China's largest local-services platform: food delivery, in-store dining, hotels & travel and new initiatives such as grocery retail.",
        "milestones": [
            (2010, "Founded by Wang Xing as a group-buying site."),
            (2015, "Merger with Dianping creates the local-services leader."),
            (2018, "Listing on the Hong Kong Stock Exchange."),
            (2021, "Regulatory fine closes the antitrust investigation; focus shifts to retail technology."),
        ],
    },
}


def _clamp_sentences(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return (cut[: stop + 1] if stop > limit // 2 else cut).strip()


def milestones_from_text(text: str, cap: int = 8) -> List[Dict[str, Any]]:
    """One milestone per year: the first sentence that opens with that year.

    The year must appear early in the sentence; a year buried in a comparison
    ("...the largest IPO since Ford's 1956 offering") dates someone else's event.
    """
    seen: Dict[int, str] = {}
    for sentence in _SENTENCE_SPLIT.split(text or ""):
        sentence = sentence.strip()
        if not 40 <= len(sentence) <= 260:
            continue
        match = _YEAR_RE.search(sentence[:100])
        if not match:
            continue
        year = int(match.group(0))
        if year not in seen:
            seen[year] = sentence
    return [{"year": y, "text": seen[y]} for y in sorted(seen)[:cap]]


def _wiki_get(client: httpx.Client, url: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        response = client.get(url, params=params)
        if response.status_code != 200:
            return None
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def _fetch_wikipedia(name: str) -> Dict[str, Any]:
    empty = {"source": None, "url": None, "intro": None, "paragraphs": [], "milestones": []}
    with httpx.Client(timeout=_HTTP_TIMEOUT, follow_redirects=True, headers={"User-Agent": "COMLB-Report/1.0 (financial research)"}) as client:
        title = None
        summary = _wiki_get(client, f"https://en.wikipedia.org/api/rest_v1/page/summary/{httpx.URL(name.replace(' ', '_'))}")
        if summary and summary.get("type") != "disambiguation":
            title = summary.get("title")
        if not title:
            search = _wiki_get(
                client,
                "https://en.wikipedia.org/w/api.php",
                {"action": "query", "list": "search", "srsearch": f"{name} company", "srlimit": 1, "format": "json"},
            )
            hits = ((search or {}).get("query") or {}).get("search") or []
            if hits:
                title = hits[0]["title"]
        if not title:
            return empty

        intro = None
        if summary and summary.get("title") == title:
            intro = _clamp_sentences(summary.get("extract") or "", 600) or None

        history_text = ""
        sections = _wiki_get(
            client,
            "https://en.wikipedia.org/w/api.php",
            {"action": "parse", "page": title, "prop": "sections", "format": "json"},
        )
        wanted = ("history", "development", "corporate history", "company history", "background")
        chosen = None
        for section in ((sections or {}).get("parse") or {}).get("sections") or []:
            line = str(section.get("line") or "").strip().lower()
            if line in wanted:
                chosen = section.get("index")
                if line == "history":
                    break
        if chosen is not None:
            extract = _wiki_get(
                client,
                "https://en.wikipedia.org/w/api.php",
                {"action": "query", "prop": "extracts", "explaintext": 1, "exsection": chosen, "titles": title, "format": "json"},
            )
            pages = ((extract or {}).get("query") or {}).get("pages") or {}
            for page in pages.values():
                history_text = page.get("extract") or ""

        history_text = re.sub(r"={2,}[^=\n]+={2,}", "", history_text)
        paragraphs = [
            _clamp_sentences(part, 420)
            for part in (history_text or "").split("\n\n")
            if len(part.strip()) > 80
        ][:3]
        return {
            "source": "Wikipedia",
            "url": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
            "intro": intro,
            "paragraphs": paragraphs,
            "milestones": milestones_from_text(history_text),
        }


def _init_table(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS company_story ("
        "ticker TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TIMESTAMP NOT NULL)"
    )


def _db_read(ticker: str) -> Optional[Dict[str, Any]]:
    url = _get_db_url()
    if not url:
        return None
    try:
        if _is_postgres():
            import psycopg

            conn = psycopg.connect(url)
        else:
            import sqlite3

            conn = sqlite3.connect(url.replace("sqlite:///", ""))
        try:
            _init_table(conn)
            row = conn.execute(
                "SELECT payload, fetched_at FROM company_story WHERE ticker = %s"
                if _is_postgres()
                else "SELECT payload, fetched_at FROM company_story WHERE ticker = ?",
                (ticker,),
            ).fetchone()
            conn.commit()
        finally:
            conn.close()
        if not row:
            return None
        payload, fetched = row
        fetched_dt = fetched if isinstance(fetched, datetime) else datetime.fromisoformat(str(fetched))
        if fetched_dt.tzinfo is not None:
            fetched_dt = fetched_dt.replace(tzinfo=None)
        if datetime.now(timezone.utc).replace(tzinfo=None) - fetched_dt > timedelta(days=STORY_TTL_DAYS):
            return None
        return json.loads(payload)
    except Exception:
        return None


def _db_write(ticker: str, payload: Dict[str, Any]) -> None:
    url = _get_db_url()
    if not url:
        return
    try:
        if _is_postgres():
            import psycopg

            conn = psycopg.connect(url)
        else:
            import sqlite3

            conn = sqlite3.connect(url.replace("sqlite:///", ""))
        try:
            _init_table(conn)
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if _is_postgres():
                conn.execute(
                    "INSERT INTO company_story (ticker, payload, fetched_at) VALUES (%s, %s, %s) "
                    "ON CONFLICT (ticker) DO UPDATE SET payload = EXCLUDED.payload, fetched_at = EXCLUDED.fetched_at",
                    (ticker, json.dumps(payload), now),
                )
            else:
                conn.execute(
                    "INSERT OR REPLACE INTO company_story (ticker, payload, fetched_at) VALUES (?, ?, ?)",
                    (ticker, json.dumps(payload), now),
                )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def get_company_story(ticker: str, name: str) -> Dict[str, Any]:
    with _lock:
        cached = _memory.get(ticker)
    if cached:
        return cached

    payload = _db_read(ticker)
    if payload is None:
        curated = CURATED.get(ticker) or {}
        wiki: Dict[str, Any] = {}
        try:
            wiki = _fetch_wikipedia(name)
        except Exception:
            wiki = {}
        curated_items = [{"year": y, "text": t} for y, t in (curated.get("milestones") or [])]
        seen_years = {item["year"] for item in curated_items}
        extra = sorted(
            (item for item in (wiki.get("milestones") or []) if item.get("year") not in seen_years),
            key=lambda item: item["year"],
        )
        milestones = sorted(curated_items[:8] + extra[: 8 - len(curated_items[:8])], key=lambda item: item["year"])
        payload = {
            "source": wiki.get("source") or ("COMLB research notes" if curated else None),
            "url": wiki.get("url"),
            "intro": wiki.get("intro") or curated.get("intro"),
            "paragraphs": wiki.get("paragraphs") or [],
            "milestones": milestones[:8],
        }
        _db_write(ticker, payload)

    with _lock:
        _memory[ticker] = payload
        if len(_memory) > 200:
            _memory.pop(next(iter(_memory)))
    return payload