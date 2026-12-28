"""Reported cash flows, with trailing periods kept separate from fiscal years."""

import asyncio
import itertools
import json
import logging
from datetime import UTC, date, datetime, timedelta

from app.database import get_pool
from app.services import research, valuation
from app.services.health import growth, ratio

log = logging.getLogger(__name__)
FIELDS = ("ncfo", "capex", "ncfi", "ncff", "ncf", "fcf", "fcfps", "fcfMargin")
ARCHIVE_FIELDS = {
    "ncfo": "cash_f_operating_activities",
    "capex": "capital_expenditures",
    "fcf": "free_cash_flow",
}


def archived_row(values):
    row = {
        k: values[field]
        for k, field in ARCHIVE_FIELDS.items()
        if values.get(field) is not None
    }
    margin = ratio(row.get("fcf"), values.get("total_revenue"), 100)
    if margin is not None:
        row["fcfMargin"] = margin
    return row


def reported_row(raw):
    row = dict(raw, source="statement")
    if row.get("fcfMargin") is not None:
        row["fcfMargin"] *= 100
    return row


def archived_quarters(doc):
    rows = []
    for i, figures in enumerate(doc.get("quarters") or [doc.get("quarter", {})]):
        # A scanner offset is useful for a chart but is not a calendar date.
        if i == 0:
            figures = {**doc.get("quarter", {}), **figures}
        row = archived_row(figures)
        if row:
            rows.append(
                dict(
                    row,
                    source="archive",
                    offset=i,
                    period=figures.get("period")
                    or (doc.get("quarterEnd") if i == 0 else None),
                )
            )
    return rows


def consecutive(rows):
    """Only align dated quarters or an unbroken run of scanner offsets."""
    try:
        if not rows or len({r.get("source") for r in rows}) != 1:
            return False
        date.fromisoformat(rows[0].get("period"))
        if rows[0].get("source") == "archive":
            return rows[0].get("offset") == 0 and all(
                row.get("offset") == i and row.get("period") == f"Q−{i}"
                for i, row in enumerate(rows[1:], 1)
            )
        periods = [date.fromisoformat(row.get("period")) for row in rows]
        return all(75 <= (a - b).days <= 106 for a, b in itertools.pairwise(periods))
    except (TypeError, ValueError):
        return False


def rolling_year(rows):
    """Sum only complete, consecutive quarters. Per-share values cannot be added."""
    recent = rows[:4]
    if len(recent) < 4 or not consecutive(recent):
        return None
    sums = {
        key: sum(r[key] for r in recent)
        for key in ("ncfo", "capex", "ncfi", "ncff", "ncf", "fcf")
        if all(r.get(key) is not None for r in recent)
    }
    return (
        dict(sums, source=recent[0]["source"], period=recent[0]["period"], summed=True)
        if sums
        else None
    )


def assemble(doc, annual, quarterly):
    """Use one source per period. Never splice a capex series from another feed."""
    years = {
        year: dict(reported_row(raw), year=year)
        for year, raw in annual.items()
        if year != "TTM"
    }
    last_year = max(doc["annual"], default=None)
    for year, values in doc["annual"].items():
        if year not in years and (row := archived_row(values)):
            years[year] = dict(
                row,
                year=year,
                source="archive",
                period=doc.get("fiscalEnd") if year == last_year else None,
            )
    quarters = [reported_row(quarterly[key]) for key in sorted(quarterly, reverse=True)]
    if not quarters:
        quarters = archived_quarters(doc)
    trailing = annual.get("TTM")
    if trailing:
        ttm = dict(reported_row(trailing), period=trailing.get("end"))
    else:
        ttm = rolling_year(quarters)
    if (
        ttm
        and ttm.get("fcf") is not None
        and len(quarters) >= 8
        and consecutive(quarters[:8])
        and ttm["source"] == quarters[0]["source"]
        and ttm.get("period") == quarters[0].get("period")
        and all(row.get("fcf") is not None for row in quarters[4:8])
    ):
        prior = sum(row["fcf"] for row in quarters[4:8])
        ttm.update(previousFcf=prior, change=growth(ttm["fcf"], prior))
    return {
        "annual": [years[y] for y in sorted(years, reverse=True)[:20]],
        "quarters": quarters[:20],
        "ttm": ttm,
    }


async def statements(doc, mapped, frequency):
    exchange, symbol, root = mapped
    quarterly = frequency == "quarterly"
    url = root + "cash-flow-statement/" + ("?p=quarterly" if quarterly else "")
    pool = get_pool()
    key = doc["id"], doc["currency"], frequency
    saved = await pool.fetchrow(
        """SELECT observed_at, payload FROM cash_flow_history
           WHERE listing=$1 AND currency=$2 AND frequency=$3
           ORDER BY observed_at DESC, id DESC LIMIT 1""",
        *key,
    )
    if saved and saved["observed_at"] > datetime.now(UTC) - timedelta(hours=12):
        return json.loads(saved["payload"]), {
            "url": url,
            "observed": saved["observed_at"].isoformat(),
        }
    try:
        page = await research.request(url)
        data = valuation.statement_arrays(
            page.text,
            exchange,
            symbol,
            doc["currency"],
            FIELDS,
            True,
            quarterly=quarterly,
        )
    except Exception:
        if not saved:
            raise
        return json.loads(saved["payload"]), {
            "url": url,
            "observed": saved["observed_at"].isoformat(),
            "stale": True,
        }
    observed = await pool.fetchval(
        """INSERT INTO cash_flow_history(listing,currency,frequency,payload)
           VALUES ($1,$2,$3,$4::jsonb) RETURNING observed_at""",
        *key,
        json.dumps(data, allow_nan=False),
    )
    return data, {"url": url, "observed": observed.isoformat()}


async def report(doc):
    mapped = valuation.statement_listing(doc)
    data, sources, warnings = {}, {}, []
    if mapped and doc.get("currency"):
        frequencies = ("annual", "quarterly")
        results = await asyncio.gather(
            *(statements(doc, mapped, f) for f in frequencies), return_exceptions=True
        )
        for frequency, result in zip(frequencies, results, strict=True):
            if isinstance(result, Exception):
                log.warning("Cash flows %s %s: %s", doc["id"], frequency, result)
                warnings.append(
                    f"Stock Analysis {frequency} statements unavailable or unmatched."
                )
            else:
                data[frequency], sources[frequency] = result
    else:
        warnings.append("No verified statement ticker and currency for this listing.")
    return {
        "id": doc["id"],
        "currency": doc.get("currency"),
        **assemble(doc, data.get("annual", {}), data.get("quarterly", {})),
        "sources": sources,
        "warnings": warnings,
    }
