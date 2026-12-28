"""Protect cash flow periods, currencies and signs across all listing sources."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.services import cashflow, valuation

PAGE = (
    'exchange_symbol:"STO:TEST.B",curr:{price:"SEK",financial:"SEK"},'
    'financialData:{datekey:["TTM","2025-12-31","2024-12-31"],'
    'fiscalYear:["2026","2025","2024"],ncfo:[100,90,81],capex:[-30,-35,-6],'
    "fcf:[70,55,75],fcfps:[7,5.5,7.5],fcfMargin:[.0705,.055,.075]},map:[],"
    'lastTrailingDate:"Sep 30, 2026"'
)
QUARTERS = (
    'exchange_symbol:"STO:TEST.B",curr:{price:"SEK",financial:"SEK"},'
    'financialData:{datekey:["2026-09-30","2026-06-30","2026-03-31","2025-12-31"],'
    'fiscalYear:["2026","2026","2026","2025"],fiscalQuarter:["Q3","Q2","Q1","Q4"],'
    "fcf:[40,-5,0,35],fcfps:[4,-.5,0,3.5]},map:[]"
)


def read(text, quarterly=False):
    return valuation.statement_arrays(
        text, "sto", "TEST.B", "SEK", cashflow.FIELDS, True, quarterly=quarterly
    )


def test_ttm_date_and_quarters_have_distinct_periods():
    data = cashflow.assemble({"annual": {}}, read(PAGE), read(QUARTERS, True))
    assert data["ttm"]["period"] == "2026-09-30"
    assert data["ttm"]["fcfMargin"] == pytest.approx(7.05)
    assert data["ttm"]["capex"] == -30
    assert [r["year"] for r in data["annual"]] == ["2025", "2024"]
    assert [r["fcf"] for r in data["quarters"]] == [40, -5, 0, 35]
    assert data["quarters"][0]["quarter"] == "Q3"
    assert data["quarters"][2]["period"] == "2026-03-31"


def test_rejects_mismatched_currencies_and_frequency():
    with pytest.raises(ValueError):
        read(PAGE.replace('financial:"SEK"', 'financial:"EUR"'))
    with pytest.raises(ValueError):
        read(PAGE, True)
    with pytest.raises(ValueError):
        read(PAGE.replace("STO:TEST.B", "STO:TEST.A"))


def test_archive_keeps_sources_separate_and_fills_older_years_only():
    doc = {
        "annual": {
            "2025": {"free_cash_flow": 40, "cash_f_operating_activities": 9},
            "2023": {"free_cash_flow": 0, "total_revenue": 100},
        }
    }
    result = cashflow.assemble(doc, read(PAGE), {})
    assert result["annual"][0]["fcf"] == 55
    assert result["annual"][0]["source"] == "statement"
    assert result["annual"][-1]["fcfMargin"] == 0
    assert result["annual"][-1]["source"] == "archive"
    assert result["quarters"] == []


def test_rolling_year_requires_four_consecutive_quarters_for_each_measure():
    rows = cashflow.assemble({"annual": {}}, {}, read(QUARTERS, True))["quarters"]
    assert cashflow.rolling_year(rows) == {
        "period": "2026-09-30",
        "source": "statement",
        "summed": True,
        "fcf": 70,
    }
    assert cashflow.rolling_year(rows[:3]) is None
    assert (
        cashflow.rolling_year(rows[:3] + [dict(rows[3], period="2025-09-30")]) is None
    )
    assert cashflow.rolling_year([dict(rows[0], fcf=None), *rows[1:]]) is None


def test_archive_offsets_preserve_losses_and_reject_gaps():
    doc = {
        "annual": {},
        "quarter": {"cash_f_operating_activities": 50},
        "quarters": [
            {"period": p, "free_cash_flow": n}
            for p, n in zip(
                ["2026-09-30", "Q−1", "Q−2", "Q−3"], [-5, 0, 10, -20], strict=True
            )
        ],
    }
    result = cashflow.assemble(doc, {}, {})
    assert result["ttm"]["fcf"] == -15 and result["ttm"]["summed"]
    assert "ncfo" not in result["ttm"]
    assert result["quarters"][0]["ncfo"] == 50
    doc["quarters"][1].pop("free_cash_flow")
    assert cashflow.assemble(doc, {}, {})["ttm"] is None


@pytest.mark.anyio
async def test_cached_data_per_frequency_survives_partial_outage(monkeypatch):
    class Pool:
        async def fetchrow(self, sql, listing, currency, frequency):
            assert (listing, currency) == ("OMXSTO:TEST_B", "SEK")
            if frequency == "annual":
                return {
                    "observed_at": datetime.now(UTC) - timedelta(days=2),
                    "payload": '{"2024":{"period":"2024-12-31","fcf":22}}',
                }

        async def fetchval(self, sql, listing, currency, frequency, data):
            assert frequency == "quarterly"
            return datetime.now(UTC)

    async def fetch(url):
        if "?p=quarterly" in url:
            return SimpleNamespace(text=QUARTERS)
        raise TimeoutError

    monkeypatch.setattr(cashflow, "get_pool", Pool)
    monkeypatch.setattr(cashflow.research, "request", fetch)
    report = await cashflow.report(
        {
            "id": "OMXSTO:TEST_B",
            "venue": "OMXSTO",
            "symbol": "TEST.B",
            "annual": {},
            "currency": "SEK",
        }
    )
    assert report["sources"]["annual"]["stale"]
    assert report["annual"][0]["fcf"] == 22
    assert report["ttm"]["fcf"] == 70
    assert "stale" not in report["sources"]["quarterly"]


def test_trailing_growth_has_no_overlap_and_checks_dates_and_basis():
    quarters = read(QUARTERS, True)
    for period in ("2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30"):
        quarters[period] = {"period": period, "fcf": 10}
    annual = read(PAGE)
    result = cashflow.assemble({"annual": {}}, annual, quarters)
    assert result["ttm"]["previousFcf"] == 40
    assert result["ttm"]["change"] == 75
    annual["TTM"]["end"] = "2026-06-30"
    assert "change" not in cashflow.assemble({"annual": {}}, annual, quarters)["ttm"]
    annual["TTM"]["end"] = "2026-09-30"
    for value in [-40, -30]:
        quarters["2025-03-31"]["fcf"] = value
        assert (
            cashflow.assemble({"annual": {}}, annual, quarters)["ttm"]["change"] is None
        )
    del quarters["2025-03-31"]
    assert "change" not in cashflow.assemble({"annual": {}}, annual, quarters)["ttm"]
    quarters["2024-09-30"] = {"period": "2024-09-30", "fcf": 10}
    assert "change" not in cashflow.assemble({"annual": {}}, annual, quarters)["ttm"]


def test_a_quarterly_response_cannot_overwrite_a_fiscal_year():
    with pytest.raises(ValueError):
        read(QUARTERS)
