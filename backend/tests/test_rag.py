import math

from app.rag.chunking import chunk_markdown, load_documents
from app.rag.embedders import HashEmbedder
from app.rag.store import DEFAULT_KNOWLEDGE

DOC = """# 테스트 문서

문서번호: TST-01

## 첫 절

내용 A

## 빈 절

## 둘째 절

내용 B
"""


def test_chunks_follow_sections_and_keep_source():
    chunks = chunk_markdown(DOC, "t.md")
    assert [c.section for c in chunks] == ["첫 절", "둘째 절"]  # empty section skipped
    assert {c.doc_id for c in chunks} == {"TST-01"}
    assert chunks[0].doc_title == "테스트 문서"


def test_repo_knowledge_documents_load():
    chunks = load_documents(DEFAULT_KNOWLEDGE)
    assert {c.doc_id for c in chunks} >= {"SOP-ADH-02", "QP-LOT-01", "QM-001"}
    assert all(c.content for c in chunks)


async def test_hash_embedder_is_normalised_and_deterministic():
    e = HashEmbedder()
    [a, b] = await e.embed(["접착 들뜸 조치", "접착 들뜸 조치"])
    assert a == b
    assert math.isclose(sum(v * v for v in a), 1.0, rel_tol=1e-6)


async def test_hash_embedder_prefers_shared_words():
    e = HashEmbedder()
    q, near, far = await e.embed(["로트 격리 승인", "로트 격리 승인 권한", "재봉기 바늘 교체"])

    def cos(x, y):
        return sum(i * j for i, j in zip(x, y, strict=True))

    assert cos(q, near) > cos(q, far)
