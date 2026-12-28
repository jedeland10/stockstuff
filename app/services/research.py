"""Public Swedish listing sources. Keep venue IDs and currencies separate."""

import asyncio
import json
import math
import re
import time
from collections import defaultdict
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from statistics import median
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from defusedxml.ElementTree import fromstring

SCAN = "https://scanner.tradingview.com/sweden/scan"
SPOT = "https://spotlightstockmarket.com"
RSS = "https://news.google.com/rss/search"
_cache = {}
_pending = {}
_limit = asyncio.Semaphore(8)


async def cached(key, ttl, load):
    now = time.monotonic()
    if key in _cache and _cache[key][0] > now:
        return _cache[key][1]

    async def refresh():
        try:
            result = await load()
            if len(_cache) >= 512:
                _cache.pop(next(iter(_cache)))
            _cache[key] = (time.monotonic() + ttl, result)
            return result
        finally:
            _pending.pop(key, None)

    if key not in _pending:
        _pending[key] = asyncio.create_task(refresh())
    return await asyncio.shield(_pending[key])


async def request(url, **kwargs):
    async with _limit, httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        response = await client.request(
            "POST" if "json" in kwargs else "GET", url, **kwargs
        )
        response.raise_for_status()
        return response


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


BENCHMARKS = [
    "change",
    "Perf.W",
    "Perf.1M",
    "Perf.Y",
    "price_earnings_ttm",
    "price_book_fq",
    "price_sales_current",
    "enterprise_value_ebitda_ttm",
    "price_free_cash_flow_ttm",
    "dividends_yield_current",
    "return_on_invested_capital",
    "return_on_equity",
    "return_on_assets",
    "gross_margin_ttm",
    "operating_margin_ttm",
    "net_margin_ttm",
    "total_revenue_yoy_growth_ttm",
    "current_ratio",
    "quick_ratio",
    "debt_to_equity",
    "beta_1_year",
]


def sector_medians(groups):
    # Listing-weighted, including separate share classes. Avoid tiny samples.
    return {
        sector: {
            k: {"value": median(v), "n": len(v)}
            for k, v in fields.items()
            if len(v) >= 5
        }
        for sector, fields in groups.items()
    }


async def markets():
    fields = [
        "description",
        "type",
        "sector",
        "industry",
        "currency",
        "market_cap_basic",
    ]
    payload = (
        await request(SCAN, json={"columns": fields + BENCHMARKS, "range": [0, 10000]})
    ).json()
    if len(payload["data"]) < payload["totalCount"]:
        raise ValueError("Incomplete Swedish scanner response")
    rows = []
    samples = defaultdict(lambda: defaultdict(list))
    for row in payload["data"]:
        venue, symbol = row["s"].split(":", 1)
        name, kind, sector, industry, currency, cap, *benchmarks = row["d"]
        if kind in ("stock", "dr") and venue in ("OMXSTO", "NGM"):
            if sector:
                for key, raw in zip(BENCHMARKS, benchmarks, strict=True):
                    value = number(raw)
                    if value is not None:
                        samples[sector][key].append(value)
            rows.append(
                {
                    "id": row["s"],
                    "symbol": symbol.replace("_", "."),
                    "venue": venue,
                    "name": name or symbol,
                    "sector": sector,
                    "industry": industry,
                    "currency": currency,
                    "cap": number(cap),
                }
            )
    if not rows:
        raise ValueError("No market listings")
    medians = sector_medians(samples)
    for row in rows:
        row["benchmarks"] = medians.get(row["sector"], {})
    return rows


async def spotlight():
    page = await request(SPOT + "/en/market-overview/our-companies/")
    soup = BeautifulSoup(page.text, "html.parser")
    entries = json.loads(soup.select_one("script[data-initial]").string)["results"]
    rows = []
    for item in entries:
        match = re.search(r"InstrumentId=(XSAT\w+)", item["url"])
        if not match:
            continue
        symbol = match[1]
        cap = re.fullmatch(r"([\d\s]+)([A-Z]{3})", item.get("mcap") or "")
        rows.append(
            {
                "id": "XSAT:" + symbol,
                "symbol": symbol,
                "venue": "XSAT",
                "name": item["heading"],
                "sector": item.get("industry"),
                "industry": None,
                "currency": cap[2] if cap else None,
                "cap": number("".join(cap[1].split())) if cap else None,
            }
        )
    if not rows:
        raise ValueError("No Spotlight listings")
    return rows


CURRENT = [
    *BENCHMARKS,
    "close",
    "market_cap_basic",
    "enterprise_value_current",
    "total_shares_outstanding",
    "earnings_per_share_diluted_ttm",
    "total_revenue_ttm",
    "book_value_per_share_fq",
]
ANNUAL = [
    "receivables_turnover",
    "return_on_invested_capital",
    "total_liabilities",
    "research_and_dev",
    "total_cash_dividends_paid",
    "total_revenue",
    "gross_profit",
    "oper_income",
    "ebitda",
    "net_income",
    "earnings_per_share_diluted",
    "total_assets",
    "total_debt",
    "net_debt",
    "cash_n_equivalents",
    "total_equity",
    "goodwill",
    "total_current_assets",
    "total_current_liabilities",
    "cash_f_operating_activities",
    "capital_expenditures",
    "free_cash_flow",
]
HISTORY = [
    "total_revenue",
    "gross_profit",
    "ebitda",
    "net_income",
    "earnings_per_share_diluted",
    "total_assets",
    "total_debt",
    "free_cash_flow",
]
QUARTER_HISTORY = [
    "total_revenue",
    "net_income",
    "free_cash_flow",
    "earnings_per_share_diluted",
    "total_debt",
    "total_assets",
    "ebitda",
]
QUARTER = [*ANNUAL, "total_revenue_yoy_growth"]


def scan_detail(row, values):
    years = values.get("fiscal_period_fy_h") or []
    latest = values.get("fiscal_period_fy")
    annual = {}
    for i, year in enumerate(years):
        if not year:
            continue
        annual[str(year)] = {}
        for key in HISTORY:
            series = values.get(key + "_fy_h") or []
            if i < len(series):
                annual[str(year)][key] = number(series[i])
    if latest:
        record = annual.setdefault(str(latest), {})
        for key in ANNUAL:
            val = number(values.get(key + "_fy"))
            if val is not None:
                record[key] = val

    def day(field):
        stamp = number(values.get(field))
        return datetime.fromtimestamp(stamp, UTC).date().isoformat() if stamp else None

    # The scanner reports one quarter-end date and reverse-ordered series.
    # Preserve offsets rather than guessing fiscal dates from calendar quarters.
    quarters = []
    for i in range(len(values.get("total_revenue_fq_h") or [])):
        q = {"period": day("fiscal_period_end_fq") if i == 0 else f"Q−{i}"}
        for field in QUARTER_HISTORY:
            series = values.get(field + "_fq_h") or []
            if i < len(series):
                q[field] = number(series[i])
        quarters.append(q)
    return dict(
        **row,
        quarters=quarters,
        fiscalEnd=day("fiscal_period_end_fy"),
        earningsDate=day("earnings_release_date"),
        current={k: number(values.get(k)) for k in CURRENT},
        annual=annual,
        quarter={k: number(values.get(k + "_fq")) for k in QUARTER},
        quarterEnd=day("fiscal_period_end_fq"),
        asOf=day("time"),
        source="https://www.tradingview.com/symbols/"
        + row["id"].replace(":", "-")
        + "/",
    )


SPOT_FIELDS = {
    "Total revenue": "total_revenue",
    "Earnings before interest and tax": "oper_income",
    "Profit before tax": "pretax",
    "Net profit": "net_income",
    "Earnings per share": "earnings_per_share_diluted",
    "Dividend per share": "dividend",
    "Equity": "total_equity",
    "Fixed assets": "fixed",
    "Intangible assets": "intangibles",
    "Current assets": "total_current_assets",
    "Total asset": "total_assets",
    "Long term liabilities": "long_term",
    "Current liabilities": "total_current_liabilities",
    "Number of shares": "shares",
}


def spot_detail(row, html, url):
    soup = BeautifulSoup(html, "html.parser")
    intro = soup.select_one(".ir-intro__body")
    quote = re.search(
        r"\(([A-Z0-9. -]+)\)\s*\|", soup.title.get_text() if soup.title else ""
    )
    dates = [th.get_text(strip=True) for th in soup.select(".sl-kn__table th")][1:]
    table = [
        [td.get_text(strip=True) for td in tr.select("td")]
        for tr in soup.select(".sl-kn__table tbody tr")
    ]
    annual, quarter, end = {}, {}, None
    quarters = []
    fiscal_end = None
    currency = row["currency"]
    current = {"market_cap_basic": row["cap"]}
    for index, period in enumerate(table[0][1:] if table else [], 1):
        if re.fullmatch(r"\d{4}", period):
            record = annual.setdefault(period, {})
            if index <= len(dates) and period == max(annual):
                fiscal_end = dates[index - 1]
        elif re.fullmatch(r"Q[1-4] 3 Months", period) and index <= len(dates):
            record = {}
            if end is None:
                end = dates[index - 1]
                quarter = record
            quarters.append((dates[index - 1], record))
        else:
            continue
        for cells in table[1:]:
            if len(cells) <= index:
                continue
            label, _, unit = cells[0].rpartition(" ")
            key = SPOT_FIELDS.get(label)
            value = number(cells[index].replace(" ", "").replace(",", "."))
            if not key or value is None or not re.fullmatch("M?[A-Z]{3}", unit):
                continue
            currency = currency or unit[-3:]
            if currency == unit[-3:]:
                record[key] = value * (1000000 if len(unit) == 4 else 1)
    return dict(
        row,
        currency=currency,
        quoteSymbol=quote[1].replace(" ", ".") if quote else None,
        current=current,
        annual=annual,
        quarter=quarter,
        quarterEnd=end,
        quarters=[dict(period=d, **v) for d, v in quarters],
        fiscalEnd=fiscal_end,
        asOf=None,
        source=url,
        description=intro.get_text(" ", strip=True) if intro else None,
    )


async def detail(row):
    if row["venue"] == "XSAT":
        url = SPOT + "/en/companies/irabout/?InstrumentId=" + row["symbol"]
        return spot_detail(row, (await request(url)).text, url)
    results = await scan_many([row])
    return results[row["id"]]


async def scan_many(rows):
    by_id = {r["id"]: r for r in rows}
    fields = CURRENT + [
        "time",
        "fiscal_period_fy",
        "fiscal_period_fy_h",
        "fiscal_period_end_fq",
        "fiscal_period_end_fy",
        "earnings_release_date",
    ]
    fields += [k + "_fy" for k in ANNUAL] + [k + "_fy_h" for k in HISTORY]
    fields += [k + "_fq" for k in QUARTER]
    fields += [k + "_fq_h" for k in QUARTER_HISTORY]
    query = {
        "symbols": {"tickers": list(by_id)},
        "columns": fields,
        "range": [0, len(rows)],
    }
    data = (await request(SCAN, json=query)).json()["data"]
    return {
        r["s"]: scan_detail(by_id[r["s"]], dict(zip(fields, r["d"], strict=True)))
        for r in data
        if r["s"] in by_id
    }


def parse_news(xml, name="", exclude=""):
    items, seen = [], set()
    channel = fromstring(xml).find("channel")
    if channel is None:
        raise ValueError("Invalid news feed")
    for item in channel.findall("item"):
        url = item.findtext("link", "").strip()
        title = item.findtext("title", "").strip()
        source = item.findtext("source", "")
        if urlparse(url).netloc != "news.google.com" or not url.startswith("https://"):
            continue
        title = title.removesuffix(" - " + source)
        if name.casefold() not in title.casefold() or (
            exclude and exclude in title.casefold()
        ):
            continue
        if not title or title in seen:
            continue
        try:
            date = parsedate_to_datetime(item.findtext("pubDate", "")).astimezone(UTC)
        except (ValueError, TypeError, OverflowError):
            continue
        seen.add(title)
        items.append(
            {"title": title, "url": url, "source": source, "date": date.isoformat()}
        )
    return sorted(items, key=lambda x: x["date"], reverse=True)[:12]


async def news(row):
    aliases = {
        "ERIC": "Ericsson",
        "HM": "H&M",
        "SCA": "SCA",
        "SEB": "SEB",
        "SHB": "Handelsbanken",
        "VOLCAR": "Volvo Cars",
        "NDA": "Nordea",
    }
    name = re.sub(
        r"(?i)(?: class [a-z]| \(publ\)| abp?| plc| ltd\.?| asa)+$", "", row["name"]
    ).strip()
    if row["venue"] == "OMXSTO":
        name = aliases.get(row["symbol"].split(".")[0], name)
    name = re.sub(r"^AB\s+", "", name) or row["name"]
    exclude = "volvo cars" if name.casefold() == "volvo" else ""
    query = f'"{name}"'
    if exclude:
        query += f' -"{exclude}"'
    if len(name) < 6:
        query += " (aktie OR rapport OR börs OR bolag)"
    response = await request(
        RSS, params={"q": query, "hl": "sv", "gl": "SE", "ceid": "SE:sv"}
    )
    return parse_news(response.content, name, exclude)


async def profile(row):
    exchange = "sto" if row["venue"] == "OMXSTO" else "ngm"
    url = f"https://stockanalysis.com/quote/{exchange}/{row['symbol']}/company/"
    try:
        page = await request(url)
    except httpx.HTTPStatusError as exc:
        # Some issuers only have a profile on their other share class.
        if exc.response.status_code != 404 or not row["symbol"].endswith((".A", ".B")):
            raise
        sibling_id = row["id"][:-1] + ("A" if row["symbol"].endswith("B") else "B")
        rows = await cached("markets", 3600, markets)
        sibling = next((r for r in rows if r["id"] == sibling_id), None)
        if not sibling or sibling["name"][:-1] != row["name"][:-1]:
            raise
        url = f"https://stockanalysis.com/quote/{exchange}/{sibling['symbol']}/company/"
        page = await request(url)
    soup = BeautifulSoup(page.text, "html.parser")
    facts = {}
    for tr in soup.select("table tr"):
        cells = [c.get_text(strip=True) for c in tr.select("td")]
        if len(cells) == 2 and cells[0] in (
            "Founded",
            "IPO Date",
            "Employees",
            "CEO",
            "Country",
        ):
            facts[cells[0]] = cells[1]
    paragraphs = [
        p.get_text(" ", strip=True)
        for p in soup.select("main p")
        if "[&>p]:mb-5" in p.parent.get("class", [])
    ]
    return {"facts": facts, "description": " ".join(paragraphs), "source": url}
