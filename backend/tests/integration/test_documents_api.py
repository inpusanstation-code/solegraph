import httpx
import pytest

from app.db import graph, postgres
from app.main import app
from app.rag.store import ingest


@pytest.fixture
async def client(seeded_graph):
    await ingest()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await graph.close()
    await postgres.close()


@pytest.mark.parametrize(
    ("question", "expected_doc"),
    [
        ("bond_gap 원인", "SOP-ADH-02"),
        ("로트 격리는 누가 승인해?", "QP-LOT-01"),
        ("재봉기 한 대에서 불량이 몰리면", "SOP-STI-04"),
        ("EVA 납품이 늦어지면 대응 순서", "MP-SCM-03"),
    ],
)
async def test_search_finds_the_right_manual(client, question, expected_doc):
    body = (await client.get("/documents/search", params={"q": question, "k": 3})).json()
    assert expected_doc in [r["doc_id"] for r in body["results"]]


async def test_empty_query_rejected(client):
    assert (await client.get("/documents/search", params={"q": " "})).status_code == 400
