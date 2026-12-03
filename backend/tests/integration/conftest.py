"""Integration tests need real PostgreSQL + Neo4j (docker compose up postgres neo4j).

Run with:  SOLEGRAPH_DB_TESTS=1 uv run pytest tests/integration
They seed the database and rebuild the graph once per session.
"""

import asyncio
import os

import pytest

from app.db import graph, postgres



def pytest_collection_modifyitems(config, items):
    if os.environ.get("SOLEGRAPH_DB_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="set SOLEGRAPH_DB_TESTS=1 to run against real databases")
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def seeded_graph():
    from app.pipeline.sync import sync
    from app.seed.load import load

    async def run():
        await load()
        counts = await sync()
        await postgres.close()
        await graph.close()
        return counts

    return asyncio.run(run())
