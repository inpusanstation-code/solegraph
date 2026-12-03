"""python -m app.rag.ingest  -> (re)build the document search index."""

import asyncio

from app.db import postgres
from app.rag.store import ingest, knowledge_dir


async def _main() -> None:
    n = await ingest()
    await postgres.close()
    print(f"indexed {n} chunks from {knowledge_dir()}")


if __name__ == "__main__":
    asyncio.run(_main())
