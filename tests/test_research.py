"""Research provider and endpoint tests. No network or running database needed."""

import asyncio

import httpx
import pytest

from app.main import app
from app.models import (
    AnnualFinancial,
    BalanceSheetEntry,
    CompanyDetail,
    QuarterlyFinancial,
)
from app.routers import research as api
from app.services import research as r
from app.services import stored_research

ROW = {
    "id": "OMXSTO:TEST_B",
    "name": "Test AB Class B",
    "symbol": "TEST.B",
    "venue": "OMXSTO",
    "currency": "SEK",
    "sector": "Energy",
    "industry": None,
    "cap": 100,
}


@pytest.fixture(autouse=True)
def clear_cache(monkeypatch):
    monkeypatch.setattr(r, "_cache", {})
    monkeypatch.setattr(r, "_pending", {})


def test_periods_do_not_shift_or_fill_missing_years():
    data = r.scan_detail(
        ROW,
        {
            "fiscal_period_fy": 2025,
            "fiscal_period_fy_h": [2025, 2024, 2022],
            "total_revenue_fy_h": [0, None, 12],
            "net_income_fy_h": [-1, -3],
            "total_equity_fy": 22,
            "total_revenue_fq": 7,
            "close": float("nan"),
            "fiscal_period_end_fq": 1735603200,
        },
    )
    assert data["annual"]["2025"]["total_revenue"] == 0
    assert data["annual"]["2024"]["total_revenue"] is None
    assert data["annual"]["2022"]["total_revenue"] == 12
    assert "2023" not in data["annual"]
    assert "total_equity" not in data["annual"]["2024"]
    assert data["quarter"]["total_revenue"] == 7
    assert data["quarterEnd"] == "2024-12-31"
    assert data["current"]["close"] is None


def test_spotlight_units_and_quarters():
    page = """
    <table class="sl-kn__table">
    <thead><tr><th></th><th>2025-12-31</th><th>2025-12-31</th></tr></thead>
    <tbody>
    <tr><td>Period</td><td>Q4 3 Months</td><td>2025</td></tr>
    <tr><td>Total revenue MSEK</td><td>1.5</td><td>4,2</td></tr>
    <tr><td>Earnings per share SEK</td><td>0</td><td>-0.12</td></tr>
    <tr><td>Equity MDKK</td><td>2</td><td>4</td></tr>
    </tbody></table>"""
    result = r.spot_detail(ROW, page, "https://example.org")
    assert result["annual"]["2025"] == {
        "total_revenue": 4200000,
        "earnings_per_share_diluted": -0.12,
    }
    assert result["quarter"]["total_revenue"] == 1500000
    assert result["quarter"]["earnings_per_share_diluted"] == 0
    assert not r.spot_detail(ROW, "", "")["annual"]


def test_news_filters_deduplicates_and_orders_by_publication():
    def item(title, day, link="https://news.google.com/rss/articles/abc"):
        return f"""<item><title>{title} - Press</title><link>{link}</link><source>Press</source>
          <pubDate>{day} Jan 2025 09:00:00 GMT</pubDate></item>"""

    xml = (
        "<rss><channel>"
        + "".join(
            [
                item("Volvo quarterly", 1),
                item("Volvo quarterly", 1),
                item("Volvo Cars", 2),
                item("Unrelated", 3),
                item("Volvo report", 4),
                item("Volvo invalid", 5, "javascript:test"),
            ]
        )
        + "</channel></rss>"
    )
    assert [a["title"] for a in r.parse_news(xml, "Volvo", "volvo cars")] == [
        "Volvo report",
        "Volvo quarterly",
    ]


def test_sector_median_minimum_sample_and_outlier():
    assert r.sector_medians({"Tech": {"a": [1, 2, 4, 3, 500], "b": [1, 2]}}) == {
        "Tech": {"a": {"n": 5, "value": 3}}
    }


@pytest.mark.anyio
async def test_cache_coalesces_concurrent_requests_and_retries_errors():
    calls = []

    async def load():
        calls.append(True)
        if len(calls) == 1:
            raise TimeoutError
        return 42

    with pytest.raises(TimeoutError):
        await r.cached("test", 15, load)
    assert (
        await asyncio.gather(*(r.cached("test", 15, load) for _ in range(3)))
        == [42] * 3
    )
    assert await r.cached("test", 15, load) == 42
    assert len(calls) == 2


@pytest.mark.anyio
async def test_saved_statements_merge_by_year(monkeypatch):
    async def company(ticker):
        return CompanyDetail(
            ticker=ticker,
            price=0,
            financials=[AnnualFinancial(year=2025, revenue=32)],
            balance_sheet=[BalanceSheetEntry(year=2024, total_equity=12)],
            quarterly_financials=[QuarterlyFinancial(period="2025-Q3", net_income=-1)],
        )

    monkeypatch.setattr(stored_research, "get_company", company)
    result = await stored_research.snapshot(
        dict(ROW, venue="LOCAL", ticker="TEST-B.ST", currency="EUR")
    )
    assert result["current"]["close"] == 0
    assert result["annual"]["2025"]["total_revenue"] == 32
    assert "total_equity" not in result["annual"]["2025"]
    assert result["quarter"]["net_income"] == -1


@pytest.mark.anyio
async def test_partial_outage_and_validated_listing(monkeypatch):
    async def markets():
        return [dict(ROW, benchmarks={"example": {}})]

    async def spotlight():
        raise TimeoutError

    async def stored():
        return [dict(ROW, venue="LOCAL", currency="EUR")]

    async def detail(row):
        raise TimeoutError

    async def snapshot(row):
        return row

    monkeypatch.setattr(r, "markets", markets)
    monkeypatch.setattr(r, "spotlight", spotlight)
    monkeypatch.setattr(api, "stored", stored)
    monkeypatch.setattr(r, "detail", detail)
    async def empty(*args):
        return None

    monkeypatch.setattr(api.archive, "directory", stored)
    monkeypatch.setattr(api.archive, "read", empty)
    monkeypatch.setattr(api.archive, "capture", snapshot)
    monkeypatch.setattr(api, "snapshot", snapshot)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/research")
        assert response.json() == {"listings": [ROW], "unavailable": ["Spotlight"]}
        assert (await client.get("/api/research/fake/news")).status_code == 404
        assert (
            await client.get("/api/research/OMXSTO:TEST_B/other")
        ).status_code == 404
        result = await client.get("/api/research/OMXSTO:TEST_B/financials")
        assert result.json()["currency"] == "EUR"


@pytest.mark.anyio
async def test_market_directory_preserves_classes_and_skips_funds(monkeypatch):
    async def request(url, json):
        assert url == r.SCAN
        values = ["Name", "stock", "Tech", "Software", "SEK", 0] + [None] * len(
            r.BENCHMARKS
        )
        assert len(values) == len(json["columns"])
        return httpx.Response(
            200,
            json={
                "totalCount": 4,
                "data": [
                    {"s": "OMXSTO:TEST_A", "d": values},
                    {"s": "OMXSTO:TEST_B", "d": values},
                    {"s": "NGM:TEST.B", "d": values},
                    {"s": "NGM:OTHER", "d": ["Fund", "fund", *values[2:]]},
                ],
            },
        )

    monkeypatch.setattr(r, "request", request)
    rows = await r.markets()
    assert [row["id"] for row in rows] == [
        "OMXSTO:TEST_A",
        "OMXSTO:TEST_B",
        "NGM:TEST.B",
    ]
    assert rows[0]["symbol"] == "TEST.A"
    assert rows[0]["cap"] == 0


@pytest.mark.anyio
async def test_directory_rejects_truncation(monkeypatch):
    async def request(*args, **kwargs):
        return httpx.Response(200, json={"totalCount": 5, "data": []})

    monkeypatch.setattr(r, "request", request)
    with pytest.raises(ValueError, match="Incomplete"):
        await r.markets()


@pytest.mark.anyio
async def test_spotlight_directory_extracts_ids_and_currency(monkeypatch):
    async def request(url):
        return httpx.Response(
            200,
            text="""
        <script data-initial type="application/json">
        {"results":[{"heading":"Företag AB","url":"/en/companies/irabout?InstrumentId=XSAT00002","mcap":" 1 200 SEK"},
        {"heading":"Example","url":"/en/companies/irabout?InstrumentId=XSAT00003","mcap":"–"}]}
        </script>""",
        )

    monkeypatch.setattr(r, "request", request)
    first, second = await r.spotlight()
    assert first["id"] == "XSAT:XSAT00002"
    assert first["cap"] == 1200
    assert first["currency"] == "SEK"
    assert second["cap"] is None
    assert second["currency"] is None


@pytest.mark.anyio
async def test_profile_sibling_requires_matching_issuer(monkeypatch):
    async def request(url):
        if "TEST.B" in url:
            return httpx.Response(
                404, request=httpx.Request("GET", url)
            ).raise_for_status()
        return httpx.Response(
            200, text="<table><tr><td>Founded</td><td>1999</td></tr></table>"
        )

    async def markets():
        return [sibling]

    sibling = dict(ROW, id="OMXSTO:TEST_A", symbol="TEST.A", name="Other Class A")
    monkeypatch.setattr(r, "request", request)
    monkeypatch.setattr(r, "markets", markets)
    with pytest.raises(httpx.HTTPStatusError):
        await r.profile(ROW)
    sibling["name"] = "Test AB Class A"
    assert (await r.profile(ROW))["facts"] == {"Founded": "1999"}
