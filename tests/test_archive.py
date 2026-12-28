"""PostgreSQL integration checks. Isolate records with a unique test listing."""

import asyncio
from uuid import uuid4

import pytest

from app.database import get_pool
from app.services import archive
from tests.test_health import company


@pytest.fixture
async def listing(client):
    key = "TEST:" + uuid4().hex
    try:
        yield key
    finally:
        await get_pool().execute("DELETE FROM research_snapshots WHERE listing=$1", key)


@pytest.mark.anyio
async def test_archive_revisions_concurrent_writes_and_routes(client, listing):
    doc = company(id=listing)
    first, duplicate = await asyncio.gather(archive.capture(doc), archive.capture(doc))
    assert first["observation"] == duplicate["observation"]
    base = "/api/research/" + listing + "/snapshots"
    original = first["observation"]
    doc["annual"]["2025"]["net_income"] = -1
    updated = await archive.capture(doc)
    assert updated["observation"] != original
    history = (await client.get(base)).json()
    assert [row["id"] for row in history] == [updated["observation"], original]
    earlier = (await client.get(f"{base}/{original}")).json()
    assert earlier["annual"]["2025"]["net_income"] == 11
    assert earlier["health"] == first["health"]
    assert (
        await client.get(f"/api/research/OTHER/snapshots/{original}")
    ).status_code == 404
    assert (await archive.read(listing))["health"] == updated["health"]
    await get_pool().execute(
        "UPDATE research_snapshots SET observed_at=now()-interval '1 day' WHERE listing=$1",
        listing,
    )
    next_day = await archive.capture(doc)
    assert next_day["observation"] != updated["observation"]


@pytest.mark.anyio
async def test_prior_fields_never_overwrite_or_cross_currency(listing):
    old = company(id=listing)
    old["annual"]["2025"]["receivables_turnover"] = 3.1
    first = await archive.capture(old)
    doc = company(
        id=listing,
        annual={
            "2026": {"net_income": 20},
            "2025": {"net_income": 10, "total_revenue": None},
        },
    )
    merged = await archive.previous_inputs(doc)
    assert merged["priorInputs"]["id"] == first["observation"]
    assert merged["annual"]["2025"]["net_income"] == 10
    assert merged["annual"]["2025"]["total_revenue"] is None
    assert merged["annual"]["2025"]["receivables_turnover"] == 3.1
    for changes in ({"currency": "EUR"}, {"source": "other"}):
        assert "priorInputs" not in await archive.previous_inputs({**doc, **changes})


@pytest.mark.anyio
async def test_valuation_and_peers_use_observations_and_persist_inputs(
    client, listing, monkeypatch
):
    from types import SimpleNamespace

    from app.services import research, valuation

    calls = []

    async def provider(url):
        calls.append(url)
        return SimpleNamespace(
            text='exchange_symbol:"STO:TEST.B",curr:{price:"SEK",financial:"SEK"},financialData:{datekey:["TTM","2025-12-31"],fiscalYear:["2026","2025"],pe:[14,10],epsdil:[1.5,2],fcfps:[1,0.5]},map:[]'
        )

    async def price(symbol, currency):
        assert (symbol, currency) == ("TEST-B.ST", "SEK")
        calls.append(symbol)
        return {"2025-12": 20}

    monkeypatch.setattr(research, "request", provider)
    monkeypatch.setattr(valuation, "monthly", price)
    monkeypatch.setattr(research, "_cache", {})
    monkeypatch.setattr(research, "_pending", {})
    base = "/api/research/" + listing
    other = listing + "_peer"
    try:
        assert (await client.get(base + "/valuation")).status_code == 404
        assert (await client.get(base + "/peers")).status_code == 404
        await archive.capture(company(id=listing, industry=listing, symbol="TEST.B"))
        await archive.capture(
            company(id=other, industry=listing, symbol="RIVAL", name="Rival")
        )
        group = (await client.get(base + "/peers")).json()
        assert group["target"]["id"] == listing and group["target"]["observed"]
        assert group["peers"][0]["id"] == other and group["peers"][0]["direct"]
        history = (await client.get(base + "/valuation")).json()
        assert history["ttm"]["fcfps"] == 1 and history["observed"]
        assert history["rows"][0]["price"] == 20
        assert history["rows"][0]["pe"] == 10
        assert len(calls) == 3
        research._cache.clear()
        assert (await client.get(base + "/valuation")).json() == history
        assert len(calls) == 3
    finally:
        await get_pool().execute(
            "DELETE FROM research_snapshots WHERE listing=$1", other
        )
        await get_pool().execute(
            "DELETE FROM valuation_history WHERE listing=$1", listing
        )


@pytest.mark.anyio
async def test_cash_flow_route_reuses_both_statement_frequencies(
    client, listing, monkeypatch
):
    from types import SimpleNamespace

    from app.services import research
    from tests.test_cashflow import PAGE, QUARTERS

    calls = []

    async def provider(url):
        calls.append(url)
        assert "/sto/TEST.B/financials/cash-flow-statement/" in url
        return SimpleNamespace(text=QUARTERS if url.endswith("?p=quarterly") else PAGE)

    monkeypatch.setattr(research, "request", provider)
    monkeypatch.setattr(research, "_cache", {})
    monkeypatch.setattr(research, "_pending", {})
    url = f"/api/research/{listing}/cash-flow"
    try:
        assert (await client.get(url)).status_code == 404
        await archive.capture(company(id=listing, symbol="TEST.B"))
        result = (await client.get(url)).raise_for_status().json()
        assert result["ttm"]["fcf"] == 70
        assert result["ttm"]["period"] == "2026-09-30"
        assert result["annual"][0]["fcf"] == 55
        assert result["quarters"][0]["fcfps"] == 4
        assert set(result["sources"]) == {"annual", "quarterly"}
        assert len(calls) == 2
        research._cache.clear()
        assert (await client.get(url)).json() == result
        assert len(calls) == 2
    finally:
        await get_pool().execute(
            "DELETE FROM cash_flow_history WHERE listing=$1", listing
        )
