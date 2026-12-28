"""Comparable listings and historical multiples with explicit source boundaries."""

import asyncio
import json
import logging
import math
import re
from datetime import UTC, date, datetime, timedelta

import yfinance as yf

from app.database import get_pool
from app.services import research
from app.services.health import growth, model_for, ratio

log = logging.getLogger(__name__)
FORMAT = 4
MULTIPLES = {
    "pe": "price_earnings_ttm",
    "pb": "price_book_fq",
    "ps": "price_sales_current",
    "evebitda": "enterprise_value_ebitda_ttm",
    "pfcf": "price_free_cash_flow_ttm",
    "dividendyield": "dividends_yield_current",
}
_yahoo_limit = asyncio.Semaphore(2)


def peer_row(doc):
    years = sorted(doc["annual"], reverse=True)
    current = doc["current"]
    series = {}
    for year in years[:10]:
        v = doc["annual"][year]
        prev = doc["annual"].get(str(int(year) - 1), {})
        series[year] = {
            "growth": growth(v.get("total_revenue"), prev.get("total_revenue")),
            "epsGrowth": growth(
                v.get("earnings_per_share_diluted"),
                prev.get("earnings_per_share_diluted"),
            ),
            "margin": ratio(v.get("net_income"), v.get("total_revenue"), 100),
            "operating": ratio(v.get("oper_income"), v.get("total_revenue"), 100),
            "ebitda": ratio(v.get("ebitda"), v.get("total_revenue"), 100),
            "profitEquity": ratio(v.get("net_income"), v.get("total_equity"), 100),
            "cash": ratio(v.get("free_cash_flow"), v.get("total_revenue"), 100),
            "leverage": ratio(v.get("net_debt"), v.get("ebitda")),
            "debt": ratio(v.get("total_debt"), v.get("total_assets"), 100),
            "equity": ratio(v.get("total_equity"), v.get("total_assets"), 100),
            "roic": v.get("return_on_invested_capital"),
        }
    return {
        **{
            k: doc.get(k)
            for k in (
                "id",
                "symbol",
                "name",
                "industry",
                "sector",
                "currency",
                "asOf",
                "venue",
            )
        },
        "cap": current.get("market_cap_basic"),
        "model": model_for(doc),
        "observed": (doc.get("observedAt") or "")[:10] or None,
        "current": {k: current.get(field) for k, field in MULTIPLES.items()},
        "annual": series,
    }


async def universe():
    rows = await get_pool().fetch("""
      SELECT DISTINCT ON (listing) payload,observed_at FROM research_snapshots
      WHERE observed_at > now()-interval '30 days'
      ORDER BY listing,observed_at DESC,id DESC
    """)
    return [
        dict(
            peer_row(json.loads(row["payload"])),
            observed=row["observed_at"].date().isoformat(),
        )
        for row in rows
    ]


def issuer(row):
    return re.sub(r"\s+(?:class|series)\s+[a-z]$", "", row["name"].casefold()).strip()


def match_peers(target, rows):
    """Prefer the same industry, business model and then similar market value."""

    def distance(other):
        cap, other_cap = target["cap"], other["cap"]
        if (
            not cap
            or not other_cap
            or min(cap, other_cap) <= 0
            or not target["currency"]
            or target["currency"] != other["currency"]
        ):
            return math.inf
        return abs(math.log(other_cap / cap))

    candidates = []
    for row in rows:
        if row["id"] == target["id"] or issuer(row) == issuer(target):
            continue
        direct = bool(target["industry"] and row["industry"] == target["industry"])
        if not direct and not (target["sector"] and row["sector"] == target["sector"]):
            continue
        candidates.append(dict(row, direct=direct))
    candidates.sort(
        key=lambda r: (
            not r["direct"],
            r["model"] != target["model"],
            distance(r),
            r["id"],
        )
    )
    seen = set()
    peers = []
    for row in candidates:
        name = issuer(row)
        if name not in seen:
            peers.append(row)
            seen.add(name)
    return peers


async def peers(doc):
    me = peer_row(doc)
    rows = await research.cached("peer-universe", 900, universe)
    return {"target": me, "peers": match_peers(me, rows)}


def statement_listing(doc):
    """Map the listing to an exact exchange and share class, or skip it."""
    venue = doc["venue"]
    symbol = doc.get("quoteSymbol") if venue == "XSAT" else doc["symbol"]
    exchange = {"OMXSTO": "sto", "NGM": "ngm", "XSAT": "xsat"}.get(venue)
    if exchange and symbol and re.fullmatch(r"[A-Za-z0-9._-]+", symbol):
        return (
            exchange,
            symbol,
            f"https://stockanalysis.com/quote/{exchange}/{symbol}/financials/",
        )
    return None


def statement_arrays(
    text, exchange, symbol, currency, fields, monetary=False, *, quarterly=False
):
    """Read only explicitly named numeric arrays, never evaluate provider scripts."""
    if f'exchange_symbol:"{exchange.upper()}:{symbol}"' not in text:
        raise ValueError("Unexpected listing")
    if f'price:"{currency}"' not in text or (
        monetary and f'financial:"{currency}"' not in text
    ):
        raise ValueError("Currency mismatch")
    block = text.partition("financialData:{")[2].partition("},map:")[0]

    def array(key):
        # Some cells are quoted placeholders. Preserve their position even
        # when the placeholder itself contains a closing bracket.
        match = re.search(
            r"(?:^|,)" + re.escape(key) + r':\[((?:"[^"]*"|[^"\]])*)\]', block
        )
        if not match:
            return []
        return [v.strip().strip('"') for v in match[1].split(",")]

    dates = array("datekey")
    years = array("fiscalYear")
    quarters = array("fiscalQuarter")
    if quarterly and "TTM" in dates:
        raise ValueError("Expected quarterly statements")
    columns = {field: array(field) for field in fields}
    rows = {}
    for i, period in enumerate(dates):
        if period == "TTM":
            year = period
        elif (
            i < len(years)
            and re.fullmatch(r"\d{4}", years[i])
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}", period)
        ):
            try:
                date.fromisoformat(period)
            except ValueError:
                continue
            if quarterly:
                if i >= len(quarters) or not re.fullmatch(r"Q[1-4]", quarters[i]):
                    continue
                year = period
            else:
                year = years[i]
        else:
            continue
        if year in rows:
            raise ValueError("Ambiguous statement frequency or repeated period")
        values = {k: research.number(v[i]) for k, v in columns.items() if i < len(v)}
        if not monetary and f'financial:"{currency}"' not in text:
            # Ratios can be compared across currencies. Cash figures cannot.
            values.pop("marketcap", None)
            values.pop("ev", None)
        if values.get("dividendyield") is not None:
            values["dividendyield"] *= 100
        if not any(value is not None for value in values.values()):
            continue
        rows[year] = {
            "period": period,
            **{k: v for k, v in values.items() if v is not None},
        }
        if quarterly:
            rows[year].update(year=years[i], quarter=quarters[i])
    if not rows:
        raise ValueError("No fiscal data")
    ttm = rows.get("TTM", {})
    stamp = re.search(r'lastTrailingDate:"([A-Za-z]{3} \d{1,2}, \d{4})"', text)
    if ttm and stamp:
        try:
            ttm["end"] = datetime.strptime(stamp[1], "%b %d, %Y").date().isoformat()
        except ValueError:
            pass
    if "lastCloseRatios" in ttm:
        # A collection date is not a trading date. Only show a fallback quote
        # when both the quoted price and the date can be checked.
        quote = text.partition(f'exchange_symbol:"{exchange.upper()}:{symbol}"')[2]
        quote = quote.partition("quote:{")[2].partition("}")[0]
        price = re.search(r"(?:^|,)p:([.0-9]+)(?:,|$)", quote)
        stamp = re.search(r'(?:^|,)td:"(\d{4}-\d{2}-\d{2})"', quote)
        if price and stamp and research.number(price[1]) == ttm["lastCloseRatios"]:
            try:
                ttm["quoteDate"] = date.fromisoformat(stamp[1]).isoformat()
            except ValueError:
                pass
    return rows


def yahoo_months(ticker, currency):
    stock = yf.Ticker(ticker)
    data = stock.history(period="max", interval="1mo", auto_adjust=False, timeout=8)
    meta = stock.history_metadata
    if data.empty or meta.get("currency") != currency or meta.get("symbol") != ticker:
        raise ValueError("Unverified Yahoo listing")
    return {
        d.strftime("%Y-%m"): float(price)
        for d, price in data["Close"].items()
        if research.number(price) is not None and price > 0
    }


async def monthly(ticker, currency):
    async with _yahoo_limit:
        return await asyncio.wait_for(
            asyncio.to_thread(yahoo_months, ticker, currency), 15
        )


def combine(doc, ratios, income, prices):
    output = []
    end = doc.get("fiscalEnd")
    latest = max(doc["annual"], default=None)
    if not end or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
        end = None
    # Some fiscal years are labelled for the year before their Jan/Feb close.
    offset = int(end[:4]) - int(latest) if end and latest else 0
    if abs(offset) > 1:
        offset = 0
        latest = None
    for year in sorted(set(doc["annual"]) | set(ratios) | set(income), reverse=True):
        if year == "TTM":
            continue
        row = dict(ratios.get(year, {}))
        inc = income.get(year, {})
        if inc.get("period") == row.get("period", inc.get("period")):
            row.update(inc)
        period = row.get("period")
        annual = doc["annual"].get(year, {})
        if end and year in doc["annual"]:
            expected = str(int(year) + offset) + end[4:7]
            if period and period[:7] != expected:
                # The providers use different fiscal periods for the same
                # label. Do not combine a close with unrelated EPS or FCF.
                annual = {}
            elif not period and year == latest:
                period = end
            elif not period:
                period = expected
                row["inferredMonth"] = True
        if period:
            row["period"] = period
            row["price"] = prices.get(period[:7])
        # The ratios feed can adjust closes for distributions. Keep those
        # quotes separate from the price series used for the EPS breakdown.
        alt_close = row.pop("lastCloseRatios", None)
        if not row.get("price") and alt_close is not None and alt_close > 0:
            row["providerClose"] = alt_close
        for dest, key in (
            ("epsdil", "earnings_per_share_diluted"),
            ("fcf", "free_cash_flow"),
            ("netinc", "net_income"),
        ):
            if annual.get(key) is not None:
                row.setdefault(dest, annual[key])
        if (
            row.get("price")
            and row.get("epsdil") is not None
            and row["epsdil"] > 0
            and "pe" not in row
        ):
            row["pe"] = row["price"] / row["epsdil"]
            row["derivedPE"] = True
        if (
            row.get("price")
            and row.get("sharesDiluted")
            and row["sharesDiluted"] > 0
            and "marketcap" not in row
        ):
            row["marketcap"] = row["price"] * row["sharesDiluted"]
            row["estimatedCap"] = True
        for key in MULTIPLES:
            if key != "dividendyield" and row.get(key, 1) <= 0:
                row.pop(key, None)
        if any(
            row.get(k) is not None
            for k in [
                *MULTIPLES,
                "price",
                "providerClose",
                "sharesDiluted",
                "marketcap",
                "epsdil",
                "fcf",
            ]
        ):
            output.append(dict(row, year=year))
    return output[:20]


async def history(doc):
    listing = doc["id"]
    currency = doc.get("currency")
    if not currency:
        return {"rows": [], "sources": [], "ttm": {}, "warnings": ["Missing currency."]}
    pool = get_pool()
    old = await pool.fetchrow(
        """SELECT observed_at,payload FROM valuation_history
       WHERE listing=$1 AND currency=$2 ORDER BY observed_at DESC,id DESC LIMIT 1""",
        listing,
        currency,
    )
    prior = json.loads(old["payload"]) if old else {}
    if (
        old
        and prior.get("version") == FORMAT
        and old["observed_at"] > datetime.now(UTC) - timedelta(hours=12)
    ):
        return dict(prior, observed=old["observed_at"].isoformat())
    mapped = statement_listing(doc)
    requests = {}
    urls = {}
    if mapped:
        exchange, symbol, root = mapped

        async def fetch(url, fields, monetary):
            page = await research.request(url)
            return statement_arrays(
                page.text, exchange, symbol, currency, fields, monetary
            )

        urls["ratios"] = root + "ratios/"
        urls["income"] = root + "income-statement/"
        requests["ratios"] = fetch(
            urls["ratios"], [*MULTIPLES, "marketcap", "ev", "lastCloseRatios"], False
        )
        requests["income"] = fetch(
            urls["income"],
            ["epsdil", "sharesDiluted", "dps", "fcfps", "fcf", "netinc", "revenue"],
            True,
        )
        if doc["venue"] == "OMXSTO" and currency == "SEK":
            ticker = symbol.replace(".", "-") + ".ST"
            urls["close"] = f"https://finance.yahoo.com/quote/{ticker}/history/"
            requests["close"] = monthly(ticker, currency)
    results = await asyncio.gather(*requests.values(), return_exceptions=True)
    data = {}
    warnings = []
    for name, value in zip(requests, results):
        if isinstance(value, Exception):
            log.warning("Valuation %s %s: %s", listing, name, value)
            warnings.append(name + " feed unavailable or unmatched")
        else:
            data[name] = value
    if not requests:
        warnings.append("No verified external ticker for this listing")
    if old and warnings:
        previously_available = {source["name"] for source in prior["sources"]}
        # A partial outage should not replace a more complete recent report.
        # Keep a single collection timestamp instead of stitching stale prices
        # and newly revised statements together.
        if not data or (
            set(data) < previously_available
            and old["observed_at"] > datetime.now(UTC) - timedelta(days=7)
        ):
            return dict(
                prior,
                observed=old["observed_at"].isoformat(),
                stale=True,
                warnings=warnings,
            )
    rows = combine(
        doc, data.get("ratios", {}), data.get("income", {}), data.get("close", {})
    )
    latest = data.get("ratios", {}).get("TTM", {})
    quote = None
    if latest.get("quoteDate") and latest.get("lastCloseRatios", 0) > 0:
        quote = {
            "asOf": latest["quoteDate"],
            "price": latest["lastCloseRatios"],
            "current": {key: latest.get(key) for key in MULTIPLES},
        }
    payload = {
        "version": FORMAT,
        "quote": quote,
        "rows": rows,
        "sources": [{"name": k, "url": urls[k]} for k in data],
        "ttm": data.get("income", {}).get("TTM", {}),
        "warnings": warnings,
    }
    if data:
        observed = await pool.fetchval(
            """INSERT INTO valuation_history(listing,currency,payload)
            VALUES($1,$2,$3::jsonb) RETURNING observed_at""",
            listing,
            currency,
            json.dumps(payload, allow_nan=False),
        )
        payload["observed"] = observed.isoformat()
    return payload
