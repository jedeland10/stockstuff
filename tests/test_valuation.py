import json
from datetime import UTC, datetime, timedelta

import pytest

from app.services import valuation as v


def doc(**changes):
    return {
        "id": "OMXSTO:TEST_B",
        "name": "Tester Class B",
        "sector": "Energy",
        "industry": "Oil",
        "venue": "OMXSTO",
        "symbol": "TEST.B",
        "currency": "SEK",
        "current": {"market_cap_basic": 100, "price_earnings_ttm": 12},
        "annual": {
            "2025": {"total_revenue": 110, "net_income": 11},
            "2024": {"total_revenue": 100},
        },
        "fiscalEnd": "2025-12-31",
        **changes,
    }


def test_peers_deduplicate_classes_and_prioritize_industry_then_size():
    main = v.peer_row(doc())

    def peer(name, size, industry="Oil", ccy="SEK"):
        return dict(main, name=name, id=name, industry=industry, currency=ccy, cap=size)

    selected = v.match_peers(
        main,
        [
            main,
            peer("Tester Class A", 100),
            peer("First Class A", 95),
            peer("First Class B", 125),
            peer("Other", 100, "Gas"),
            peer("Euro", 100, ccy="EUR"),
            peer("Tiny", 10),
            dict(peer("Misc", 10, "Food"), sector="Consumer"),
        ],
    )
    assert [r["name"] for r in selected] == ["First Class A", "Tiny", "Euro", "Other"]
    assert main["annual"]["2025"]["growth"] == 10
    assert main["annual"]["2025"]["margin"] == 10
    assert main["annual"]["2024"]["growth"] is None
    assert main["current"]["pe"] == 12


PAGE = 'exchange_symbol:"STO:TEST.B",curr:{price:"SEK",financial:"EUR"},financialData:{datekey:["TTM","2025-12-31","2024-12-31"],fiscalYear:["2026","2025","2024"],pe:[12,11,"[PRO]"],pb:[.31,null,1],dividendyield:[.05,.023,.013]},map:[]'


def test_provider_reader_verifies_symbol_and_currency_and_keeps_gaps():
    result = v.statement_arrays(
        PAGE, "sto", "TEST.B", "SEK", ["pe", "pb", "dividendyield"]
    )
    assert result["2025"] == {"period": "2025-12-31", "pe": 11, "dividendyield": 2.3}
    assert result["TTM"]["pb"] == 0.31
    assert "pe" not in result["2024"]
    with pytest.raises(ValueError):
        v.statement_arrays(PAGE, "sto", "TEST.A", "SEK", ["pe"])
    with pytest.raises(ValueError):
        v.statement_arrays(PAGE, "sto", "TEST.B", "SEK", ["pe"], True)


def test_same_period_combination_retains_provider_values_and_marks_estimates():
    rows = v.combine(
        doc(),
        {"2025": {"period": "2025-12-31", "pe": 7}},
        {
            "2025": {"period": "2025-12-31", "epsdil": 4, "sharesDiluted": 100},
            "2024": {"period": "2024-12-31", "epsdil": 5},
        },
        {"2025-12": 50, "2024-12": 45},
    )
    assert rows[0]["pe"] == 7 and "derivedPE" not in rows[0]
    assert rows[0]["marketcap"] == 5000 and rows[0]["estimatedCap"]
    assert rows[1]["pe"] == 9 and rows[1]["derivedPE"]
    rows = v.combine(
        doc(annual={"2022": {"earnings_per_share_diluted": -1}}),
        {},
        {},
        {"2022-12": 45},
    )
    assert rows[0]["inferredMonth"] and "pe" not in rows[0]


@pytest.mark.anyio
async def test_history_reuses_valid_cache_and_survives_provider_outage(monkeypatch):
    class Pool:
        age = 0

        async def fetchrow(self, *args):
            return {
                "observed_at": datetime.now(UTC) - timedelta(days=self.age),
                "payload": json.dumps(
                    {
                        "version": v.FORMAT,
                        "rows": [],
                        "sources": [],
                        "ttm": {},
                        "warnings": [],
                    }
                ),
            }

    pool = Pool()
    monkeypatch.setattr(v, "get_pool", lambda: pool)
    calls = []

    async def unavailable(*args):
        calls.append(True)
        raise TimeoutError

    monkeypatch.setattr(v.research, "request", unavailable)
    monkeypatch.setattr(v, "monthly", unavailable)
    assert not (await v.history(doc())).get("stale")
    assert not calls
    pool.age = 1
    assert (await v.history(doc()))["stale"]
    assert len(calls) == 3


def test_dates_placeholders_and_currency_boundaries():
    text = PAGE.replace(
        'pe:[12,11,"[PRO]"]', 'pe:[12,"[PRO]",9],marketcap:[500,400,300]'
    )
    data = v.statement_arrays(text, "sto", "TEST.B", "SEK", ["pe", "pb", "marketcap"])
    assert data["2024"]["pe"] == 9
    assert "marketcap" not in data["TTM"]
    invalid = text.replace("2024-12-31", "2024-02-31")
    assert "2024" not in v.statement_arrays(invalid, "sto", "TEST.B", "SEK", ["pe"])
    with pytest.raises(ValueError):
        v.statement_arrays(text, "sto", "TEST.B", "SEK", ["unknown"])


def test_matching_fiscal_year_label_handles_january_closes_and_conflicting_dates():
    rows = v.combine(
        doc(fiscalEnd="2026-01-31"),
        {"2025": {"period": "2026-01-31", "pe": 10}},
        {"2025": {"period": "2025-12-31", "epsdil": 200}},
        {"2025-01": 40, "2026-01": 60},
    )
    assert rows[0]["price"] == 60 and "epsdil" not in rows[0]
    assert rows[1]["period"] == "2025-01" and rows[1]["price"] == 40


def test_fiscal_month_mismatch_never_combines_scanner_eps_with_another_close():
    source = doc(annual={"2025": {"earnings_per_share_diluted": 2}})
    prices = {"2025-12": 30, "2025-06": 20}
    row = v.combine(source, {}, {}, prices)[0]
    assert row["period"] == "2025-12-31" and "inferredMonth" not in row
    assert row["pe"] == 15
    row = v.combine(source, {"2025": {"period": "2025-06-30"}}, {}, prices)[0]
    assert row["price"] == 20 and "epsdil" not in row and "pe" not in row


def test_sector_fallback_prefers_matching_business_model_before_size():
    main = v.peer_row(doc(sector="Finance", industry="Major Banks"))
    close = dict(
        main,
        id="P",
        name="Landlord",
        cap=100,
        direct=False,
        model="Property",
        industry="Real Estate",
    )
    bank = dict(main, id="B", name="Small Bank", cap=20, industry="Regional Banks")
    assert [r["id"] for r in v.match_peers(main, [close, bank])] == ["B", "P"]


@pytest.mark.anyio
async def test_partial_outage_keeps_recent_complete_report(monkeypatch):
    class Pool:
        async def fetchrow(self, *args):
            return {
                "observed_at": datetime.now(UTC) - timedelta(days=1),
                "payload": '{"rows":[{"year":"2024","price":80}],"sources":[{"name":"income"},{"name":"close"}],"ttm":{},"warnings":[]}',
            }

    async def unavailable(*args):
        raise TimeoutError

    async def prices(*args):
        return {"2025-12": 90}

    monkeypatch.setattr(v, "get_pool", Pool)
    monkeypatch.setattr(v.research, "request", unavailable)
    monkeypatch.setattr(v, "monthly", prices)
    response = await v.history(doc())
    assert response["stale"] and response["rows"][0]["price"] == 80
    assert len(response["warnings"]) == 2


def test_provider_closes_keep_their_own_basis_and_trading_date():
    source = PAGE.replace("curr:{", 'quote:{p:19,td:"2026-03-20"},curr:{').replace(
        "pe:[", "lastCloseRatios:[19,17,16],pe:["
    )
    ratios = v.statement_arrays(source, "sto", "TEST.B", "SEK", ["lastCloseRatios"])
    assert ratios["TTM"]["quoteDate"] == "2026-03-20"
    changed = v.statement_arrays(
        source.replace("p:19", "p:18"), "sto", "TEST.B", "SEK", ["lastCloseRatios"]
    )
    assert "quoteDate" not in changed["TTM"]
    rows = v.combine(
        doc(), ratios, {"2025": {"period": "2025-12-31", "epsdil": 2}}, {"2024-12": 18}
    )
    assert rows[0]["providerClose"] == 17 and "pe" not in rows[0]
    assert rows[1]["price"] == 18 and "providerClose" not in rows[1]


def test_valuation_drivers_preserve_measurement_basis():
    company = doc(
        annual={
            "2025": {
                "total_revenue": 80,
                "net_income": 20,
                "total_equity": 40,
                "ebitda": 30,
                "earnings_per_share_diluted": 3,
            },
            "2024": {"earnings_per_share_diluted": 2},
            "2023": {"earnings_per_share_diluted": -1},
        }
    )
    series = v.peer_row(company)["annual"]
    assert series["2025"]["epsGrowth"] == 50
    assert series["2024"]["epsGrowth"] is None
    assert series["2025"]["profitEquity"] == 50
    assert series["2025"]["ebitda"] == 37.5
