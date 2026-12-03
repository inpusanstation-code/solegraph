"""Store chunks with their vectors in PostgreSQL (pgvector) and search them."""

from pathlib import Path

from sqlalchemy import text

from app.config import get_settings
from app.db import postgres
from app.errors import BadRequestError
from app.rag.chunking import Chunk, load_documents
from app.rag.embedders import Embedder, get_embedder

DEFAULT_KNOWLEDGE = Path(__file__).resolve().parents[3] / "knowledge"


def knowledge_dir() -> Path:
    configured = get_settings().knowledge_path
    return Path(configured) if configured else DEFAULT_KNOWLEDGE


def _vec(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"


async def ingest(embedder: Embedder | None = None, folder: Path | None = None) -> int:
    """Rebuild the document index from scratch (cheap: a handful of documents)."""
    embedder = embedder or get_embedder(get_settings())
    chunks: list[Chunk] = load_documents(folder or knowledge_dir())
    vectors = await embedder.embed([f"{c.section}\n{c.content}" for c in chunks])
    dim = len(vectors[0])
    async with postgres.get_engine().begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("DROP TABLE IF EXISTS doc_chunks"))
        await conn.execute(
            text(
                "CREATE TABLE doc_chunks ("
                " chunk_id serial PRIMARY KEY, doc_id text NOT NULL, doc_title text NOT NULL,"
                " section text NOT NULL, content text NOT NULL, source text NOT NULL,"
                f" embedder text NOT NULL, embedding vector({dim}) NOT NULL)"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO doc_chunks (doc_id, doc_title, section, content, source, embedder,"
                " embedding) VALUES (:doc_id, :doc_title, :section, :content, :source,"
                " :embedder, CAST(:embedding AS vector))"
            ),
            [
                {**c.__dict__, "embedder": embedder.name, "embedding": _vec(v)}
                for c, v in zip(chunks, vectors, strict=True)
            ],
        )
    return len(chunks)


async def search(query: str, k: int = 4, embedder: Embedder | None = None) -> list[dict]:
    """Return the k chunks closest in meaning to the query, with a 0-1 score."""
    if not query.strip():
        raise BadRequestError("query must not be empty")
    if not 1 <= k <= 20:
        raise BadRequestError("k must be between 1 and 20")
    embedder = embedder or get_embedder(get_settings())
    [qvec] = await embedder.embed([query])
    async with postgres.get_engine().connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT doc_id, doc_title, section, content, source,"
                    " 1 - (embedding <=> CAST(:q AS vector)) AS score"
                    " FROM doc_chunks ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"
                ),
                {"q": _vec(qvec), "k": k},
            )
        ).all()
    return [dict(r._mapping) | {"score": round(r.score, 3)} for r in rows]
