"""Rebuild the ontology graph in Neo4j from the source tables in PostgreSQL.

Everything is driven by the ontology YAML: which table feeds which object type,
which two columns form each link. Adding an object or link type needs no code here.

    uv run python -m app.pipeline.sync

Strategy: full reload (wipe graph, then load objects, then links). Simple and
idempotent; fine at this data size. Incremental sync is a later step.
"""

import asyncio
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text

from app.db import graph, postgres
from app.ontology import LinkType, ObjectType, Ontology, load_ontology

log = logging.getLogger(__name__)
BATCH = 1000


def _clean(value: Any) -> Any:
    """Convert DB values to types Neo4j stores natively."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime, str, int, float, bool)) or value is None:
        return value
    return str(value)


def object_select_sql(obj: ObjectType) -> str:
    return f"SELECT {', '.join(obj.properties)} FROM {obj.source}"


def object_merge_cypher(obj: ObjectType) -> str:
    return (
        f"UNWIND $rows AS row "
        f"MERGE (n:{obj.name} {{{obj.primary_key}: row.{obj.primary_key}}}) "
        f"SET n += row"
    )


def link_select_sql(link: LinkType) -> str:
    s = link.source
    cols = [f"{s.from_key} AS _from", f"{s.to_key} AS _to", *link.properties]
    return (
        f"SELECT {', '.join(cols)} FROM {s.table} "
        f"WHERE {s.from_key} IS NOT NULL AND {s.to_key} IS NOT NULL"
    )


def link_merge_cypher(link: LinkType, onto: Ontology) -> str:
    src, dst = onto.object_type(link.from_), onto.object_type(link.to)
    return (
        f"UNWIND $rows AS row "
        f"MATCH (a:{src.name} {{{src.primary_key}: row._from}}) "
        f"MATCH (b:{dst.name} {{{dst.primary_key}: row._to}}) "
        f"MERGE (a)-[r:{link.name}]->(b) "
        f"SET r += row.props"
    )


async def _fetch(sql: str) -> list[dict]:
    async with postgres.get_engine().connect() as conn:
        result = await conn.execute(text(sql))
        return [{k: _clean(v) for k, v in row.items()} for row in result.mappings()]


async def _write(cypher: str, rows: list[dict]) -> None:
    async with graph.get_driver().session() as session:
        for i in range(0, len(rows), BATCH):
            await session.run(cypher, rows=rows[i : i + BATCH])


async def sync(onto: Ontology | None = None) -> dict[str, int]:
    onto = onto or load_ontology()
    counts: dict[str, int] = {}
    async with graph.get_driver().session() as session:
        await session.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 5000 ROWS")
        for obj in onto.object_types:
            await session.run(
                f"CREATE CONSTRAINT {obj.name.lower()}_pk IF NOT EXISTS "
                f"FOR (n:{obj.name}) REQUIRE n.{obj.primary_key} IS UNIQUE"
            )

    for obj in onto.object_types:
        rows = await _fetch(object_select_sql(obj))
        await _write(object_merge_cypher(obj), rows)
        counts[obj.name] = len(rows)
        log.info("object %s: %d", obj.name, len(rows))

    for link in onto.link_types:
        raw = await _fetch(link_select_sql(link))
        rows = [
            {"_from": r["_from"], "_to": r["_to"], "props": {p: r[p] for p in link.properties}}
            for r in raw
        ]
        await _write(link_merge_cypher(link, onto), rows)
        counts[link.name] = len(rows)
        log.info("link %s: %d", link.name, len(rows))
    return counts


async def graph_counts(onto: Ontology) -> dict[str, int]:
    """Actual node/relationship counts in Neo4j, to verify a sync."""
    out: dict[str, int] = {}
    async with graph.get_driver().session() as session:
        for obj in onto.object_types:
            rec = await (await session.run(f"MATCH (n:{obj.name}) RETURN count(n) AS c")).single()
            out[obj.name] = rec["c"]
        for link in onto.link_types:
            rec = await (
                await session.run(f"MATCH ()-[r:{link.name}]->() RETURN count(r) AS c")
            ).single()
            out[link.name] = rec["c"]
    return out


async def _main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    onto = load_ontology()
    expected = await sync(onto)
    actual = await graph_counts(onto)
    mismatched = {k: (expected[k], actual[k]) for k in expected if expected[k] != actual[k]}
    await postgres.close()
    await graph.close()
    if mismatched:
        raise SystemExit(f"sync mismatch (rows, graph): {mismatched}")
    print(f"synced {sum(expected.values())} objects+links, all counts match")


if __name__ == "__main__":
    asyncio.run(_main())
