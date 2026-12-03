"""Create the schema and load generated data into PostgreSQL.

uv run python -m app.seed.load
"""

import asyncio
from pathlib import Path

from sqlalchemy import text

from app.db import postgres
from app.seed.generate import generate

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"

# Insert order respects foreign keys
TABLE_ORDER = [
    "brands",
    "suppliers",
    "materials",
    "shoe_models",
    "bom_items",
    "customer_orders",
    "purchase_orders",
    "material_lots",
    "production_lines",
    "machines",
    "production_orders",
    "lot_consumption",
    "inspections",
    "defects",
]


async def load(seed: int = 42) -> dict[str, int]:
    data = generate(seed)
    engine = postgres.get_engine()
    async with engine.begin() as conn:
        raw = await conn.get_raw_connection()
        await raw.driver_connection.execute(SCHEMA_PATH.read_text())  # multi-statement DDL
        for table in TABLE_ORDER:
            rows = data[table]
            cols = list(rows[0])
            stmt = text(
                f"INSERT INTO {table} ({', '.join(cols)}) "
                f"VALUES ({', '.join(':' + c for c in cols)})"
            )
            await conn.execute(stmt, rows)
    return {table: len(data[table]) for table in TABLE_ORDER}


async def _main() -> None:
    counts = await load()
    await postgres.close()
    for table, n in counts.items():
        print(f"{table:20s} {n:6d}")


if __name__ == "__main__":
    asyncio.run(_main())
