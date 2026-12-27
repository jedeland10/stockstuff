"""Use the follower's EUR snapshot when a Swedish listing has no external data."""

from app.database import get_pool
from app.routers.company import get_company


async def stored():
    records = await get_pool().fetch("""
        SELECT s.ticker, s.name, s.sector, s.industry, s.market_cap, f.updated_at
        FROM stocks s JOIN fundamentals f USING (ticker)
        WHERE s.country='SE' AND s.ticker LIKE '%.ST'
    """)
    return [
        {
            "id": "OMXSTO:" + r["ticker"][:-3].replace("-", "_"),
            "symbol": r["ticker"][:-3].replace("-", "."),
            "venue": "LOCAL",
            "name": r["name"] or r["ticker"],
            "sector": r["sector"],
            "industry": r["industry"],
            "currency": "EUR",
            "cap": r["market_cap"],
            "ticker": r["ticker"],
            "asOf": (r["updated_at"] or "")[:10] or None,
        }
        for r in records
    ]


CURRENT = {
    "close": "price",
    "change": "change_pct",
    "price_earnings_ttm": "pe",
    "price_book_fq": "pb",
    "price_sales_current": "ps",
    "enterprise_value_ebitda_ttm": "ev_ebitda",
    "dividends_yield_current": "div_yield",
    "return_on_equity": "roe",
    "market_cap_basic": "market_cap",
    "net_margin_ttm": "margin",
    "earnings_per_share_diluted_ttm": "eps",
    "total_revenue_ttm": "revenue",
    "total_revenue_yoy_growth_ttm": "revenue_growth",
}
FIELDS = {
    "revenue": "total_revenue",
    "operating_income": "oper_income",
    "eps": "earnings_per_share_diluted",
    "cash": "cash_n_equivalents",
    "intangible_assets": "intangibles",
    "operating_cf": "cash_f_operating_activities",
    "capex": "capital_expenditures",
    "free_cf": "free_cash_flow",
}


def statement(record):
    return {
        FIELDS.get(key, key): value
        for key, value in record.model_dump().items()
        if key not in {"year", "period", "profit_margin"}
    }


async def snapshot(row):
    company = await get_company(row["ticker"])
    annual = {}
    for record in company.financials + company.balance_sheet + company.cashflow:
        annual.setdefault(str(record.year), {}).update(statement(record))
    q = next(iter(company.quarterly_financials), None)
    return dict(
        row,
        annual=annual,
        quarters=[
            dict(period=r.period, **statement(r)) for r in company.quarterly_financials
        ],
        quarter=statement(q) if q else {},
        quarterEnd=q.period if q else None,
        description=company.description,
        current={key: getattr(company, field) for key, field in CURRENT.items()},
        source="https://finance.yahoo.com/quote/" + company.ticker + "/",
    )
