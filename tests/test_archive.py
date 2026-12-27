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
