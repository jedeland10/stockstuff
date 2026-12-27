"""Append-only financial observations and reproducible health reports."""

import asyncio
import json
import logging

from app import database
from app.services import research
from app.services.health import analyse

log = logging.getLogger(__name__)


def unpack(record):
    return dict(
        json.loads(record["payload"]),
        health=json.loads(record["analysis"]),
        observation=record["id"],
        observedAt=record["observed_at"].isoformat(),
    )


async def save(company, report):
    payload = json.dumps(company, allow_nan=False)
    analysis = json.dumps(report, allow_nan=False)
    async with database.get_pool().acquire() as conn, conn.transaction():
        # Serialize concurrent interactive and batch writes for this listing.
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", company["id"])
        same = await conn.fetchrow(
            """
            SELECT id,observed_at FROM (
              SELECT * FROM research_snapshots WHERE listing=$1
              ORDER BY observed_at DESC,id DESC LIMIT 1
            ) last
            WHERE observed_at >= date_trunc('day',now(),'UTC')
              AND payload=$2::jsonb AND analysis=$3::jsonb
        """,
            company["id"],
            payload,
            analysis,
        )
        if same:
            return same
        return await conn.fetchrow(
            """
           INSERT INTO research_snapshots(listing,source,currency,model_version,score,coverage,payload,analysis)
           VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8::jsonb) RETURNING id,observed_at
        """,
            company["id"],
            company["source"],
            company.get("currency"),
            report["version"],
            report["score"],
            report["coverage"],
            payload,
            analysis,
        )


async def previous_inputs(company):
    """Recover prior FY fields that the provider supplies only for the latest year."""
    annual = company["annual"]
    if not annual or not company.get("currency"):
        return company
    prior = str(int(max(annual)) - 1)
    if prior not in annual:
        return company
    row = await database.get_pool().fetchrow(
        """
        SELECT id, payload->'annual'->($4::text) AS figures FROM research_snapshots
        WHERE listing=$1 AND source=$2 AND currency=$3 AND analysis->>'year'=$4
        ORDER BY observed_at DESC,id DESC LIMIT 1
    """,
        company["id"],
        company["source"],
        company["currency"],
        prior,
    )
    if not row:
        return company
    old = json.loads(row["figures"])
    additions = {
        k: v for k, v in old.items() if v is not None and k not in annual[prior]
    }
    if not additions:
        return company
    return dict(
        company,
        annual={**annual, prior: {**annual[prior], **additions}},
        priorInputs={"id": row["id"], "year": prior, "fields": sorted(additions)},
    )


async def capture(company):
    try:
        company = await previous_inputs(company)
    except Exception:
        log.exception("Could not retrieve prior report for %s", company["id"])
    report = analyse(company)
    try:
        record = await save(company, report)
    except Exception:
        log.exception("Unable to archive %s", company["id"])
        return dict(company, health=report, archiveError=True)
    return dict(
        company,
        health=report,
        observation=record["id"],
        observedAt=record["observed_at"].isoformat(),
    )


async def read(listing, observation=None):
    row = await database.get_pool().fetchrow(
        """
        SELECT id,observed_at,payload,analysis FROM research_snapshots
        WHERE listing=$1 AND ($2::bigint IS NULL OR id=$2)
        ORDER BY observed_at DESC,id DESC LIMIT 1
    """,
        listing,
        observation,
    )
    return unpack(row) if row else None


async def timeline(listing):
    rows = await database.get_pool().fetch(
        """
       SELECT id,observed_at,score,coverage,model_version,currency,
              payload->>'venue' AS venue, analysis->>'year' AS year,
              jsonb_array_length(analysis->'signals') AS signals
       FROM research_snapshots WHERE listing=$1 ORDER BY observed_at DESC,id DESC
    """,
        listing,
    )
    return [dict(row) for row in rows]


async def directory():
    records = await database.get_pool().fetch("""
        SELECT DISTINCT ON (listing) listing AS id,payload->>'symbol' AS symbol,
            payload->>'name' AS name,payload->>'venue' AS venue,
            payload->>'sector' AS sector,payload->>'industry' AS industry,currency,
            (payload->>'cap')::double precision AS cap
        FROM research_snapshots ORDER BY listing, observed_at DESC,id DESC
    """)
    return [dict(r, archived=True) for r in records]


async def refresh():
    """Bulk scanner requests and paced Spotlight requests, independent failures."""
    saved = 0
    failed = []
    try:
        rows = await research.markets()
    except Exception:
        log.exception("Could not load market directory")
        rows = []
        failed.append("markets")
    for offset in range(0, len(rows), 80):
        chunk = rows[offset : offset + 80]
        try:
            docs = await research.scan_many(chunk)
        except Exception:
            log.exception("Scanner batch failed at offset %s", offset)
            failed.extend(r["id"] for r in chunk)
            continue
        for row in chunk:
            try:
                doc = await previous_inputs(docs[row["id"]])
                await save(doc, analyse(doc))
                saved += 1
            except Exception:
                failed.append(row["id"])
                log.exception("Could not archive %s", row["id"])
    try:
        spot = await research.spotlight()
    except Exception:
        log.exception("Could not load Spotlight")
        spot = []
        failed.append("spotlight")
    for row in spot:
        try:
            doc = await previous_inputs(await research.detail(row))
            await save(doc, analyse(doc))
            saved += 1
        except Exception:
            failed.append(row["id"])
            log.exception("Could not archive %s", row["id"])
        await asyncio.sleep(0.5)
    log.info("Financial archive updated for %d listings. Failed %s", saved, failed)
    return saved, failed


async def summaries():
    rows = await database.get_pool().fetch("""
        SELECT listing, score, coverage, observed_at,
               analysis->>'model' AS model,analysis->>'year' AS year,
               ARRAY(SELECT s->>'severity' FROM jsonb_array_elements(analysis->'signals') s) AS signals
        FROM (
          SELECT DISTINCT ON (listing) listing,score,coverage,observed_at,analysis
          FROM research_snapshots ORDER BY listing,observed_at DESC,id DESC
        ) latest
    """)
    return {r["listing"]: dict(r) for r in rows}
