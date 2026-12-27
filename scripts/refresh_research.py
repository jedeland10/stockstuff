"""Run from the repository root with python -m scripts.refresh_research."""
import asyncio
import logging

from app import database
from app.services.archive import refresh


async def main():
    await database.create_pool()
    try:
        saved, failed = await refresh()
        print(f"Archived {saved} listings. Failures: {failed}")
        if failed:
            raise SystemExit(1)
    finally:
        await database.close_pool()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
