import asyncio
import logging

from fastapi import APIRouter, HTTPException

from app.services import archive, cashflow, valuation
from app.services import research as provider
from app.services.stored_research import snapshot, stored

router = APIRouter(prefix="/api/research")
log = logging.getLogger(__name__)


async def sources():
    # Keep failing feeds from delaying every subsequent section request.
    return await provider.cached("directory", 60, load_sources)


async def load_sources():
    results = await asyncio.gather(
        provider.cached("markets", 3600, provider.markets),
        provider.cached("spotlight", 3600, provider.spotlight),
        provider.cached("stored", 900, stored),
        return_exceptions=True,
    )
    available, unavailable = [], []
    for label, result in zip(
        ("Stockholm and NGM", "Spotlight", "Saved stocks"), results
    ):
        if isinstance(result, Exception):
            log.warning("%s directory failed: %s", label, result)
            unavailable.append(label)
            available.append({})
        else:
            available.append({row["id"]: row for row in result})
    markets, spot, local = available
    rows = local | markets | spot
    if unavailable:
        try:
            for saved in await archive.directory():
                if (
                    saved["venue"] == "XSAT"
                    and "Spotlight" in unavailable
                    or saved["venue"] in ("NGM", "OMXSTO")
                    and "Stockholm and NGM" in unavailable
                ):
                    rows[saved["id"]] = saved
        except Exception:
            log.exception("Unable to read archived directory")
    return rows, local, unavailable


@router.get("")
async def directory():
    rows, _, unavailable = await sources()
    if not rows:
        raise HTTPException(503, "Listings temporarily unavailable")
    return {
        "listings": [
            {k: v for k, v in row.items() if k != "benchmarks"} for row in rows.values()
        ],
        "unavailable": unavailable,
    }


@router.get("/{listing}/snapshots")
async def snapshots(listing: str):
    return await archive.timeline(listing)


@router.get("/{listing}/snapshots/{observation}")
async def historical(listing: str, observation: int):
    result = await archive.read(listing, observation)
    if not result:
        raise HTTPException(404, "Snapshot unavailable")
    return result


async def archived_company(listing):
    company = await archive.read(listing)
    if not company:
        raise HTTPException(404, "Open financials first to capture this listing")
    return company


@router.get("/{listing}/peers")
async def competitors(listing: str):
    return await valuation.peers(await archived_company(listing))


@router.get("/{listing}/valuation")
async def valuations(listing: str):
    company = await archived_company(listing)
    return await provider.cached(
        ("valuation", listing, company.get("currency")),
        3600,
        lambda: valuation.history(company),
    )


@router.get("/{listing}/cash-flow")
async def cash_flow(listing: str):
    company = await archived_company(listing)
    return await provider.cached(
        ("cash-flow", listing, company["observation"]),
        3600,
        lambda: cashflow.report(company),
    )


@router.get("/{listing}/{section}")
async def research(listing: str, section: str):
    loaders = {
        "financials": (provider.detail, 900),
        "news": (provider.news, 900),
        "profile": (provider.profile, 86400),
    }
    if section not in loaders:
        raise HTTPException(404, "Unknown research section")
    loader, ttl = loaders[section]
    rows, local, _ = await sources()
    row = rows.get(listing)
    if not row:
        raise HTTPException(404, "Listing unavailable")

    async def load():
        if section != "financials":
            return await loader(row)
        if row.get("archived"):
            return await fallback()
        doc = await snapshot(row) if row["venue"] == "LOCAL" else await loader(row)
        return await archive.capture(doc)

    async def fallback():
        try:
            saved = await archive.read(listing)
            if saved:
                return dict(saved, archived=True)
        except Exception:
            log.exception("Unable to read archive")
        if listing in local:
            return await archive.capture(await snapshot(local[listing]))
        raise HTTPException(503, "No saved financials available")

    if section == "profile" and row["venue"] in ("LOCAL", "XSAT"):
        raise HTTPException(404, "Background included in financials")
    try:
        return await provider.cached(
            (listing, section, row["venue"], row.get("archived", False)), ttl, load
        )
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("Failed to load %s for %s: %s", section, listing, exc)
        if section == "financials":
            return await fallback()
        raise HTTPException(503, "Data source temporarily unavailable") from exc


@router.get("/health")
async def health_summary():
    return await provider.cached("health-summary", 60, archive.summaries)
