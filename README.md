# SoleGraph

**온톨로지 기반 의사결정 지원 플랫폼** — 흩어진 제조 데이터를 하나의 온톨로지(지식 그래프)로 통합하고, LLM 에이전트가 그 위에서 근거와 함께 답하고 조치를 제안하며, 운영자가 승인한 조치만 원천 데이터에 반영(Writeback)됩니다.

데모 도메인은 가상의 부산 신발 OEM 공장입니다. 온톨로지는 YAML로만 정의하므로 다른 도메인으로 교체할 수 있습니다.

> 데이터와 현장 문서는 모두 포트폴리오용 **가상 데이터**입니다. 3분 데모 순서는 [docs/demo-script.md](docs/demo-script.md)에 있습니다.

## 무엇을 할 수 있나 (목표 시나리오)

1. **영향도 분석** — "공급사 A의 EVA 납기가 5일 늦어지면 어떤 브랜드 주문이 위험한가?"
2. **품질 원인 추적** — "이번 주 접착 불량이 늘어난 원인은?" 불량 → 생산오더 → 투입 로트 → 공급사를 역추적하고 품질 매뉴얼을 인용
3. **조치 제안과 승인** — 에이전트가 "로트 격리" 액션을 제안, 운영자가 승인하면 그래프와 원천 DB가 함께 갱신

## 화면

| 분석: 납품 지연 영향도 · 불량 원인 추적 | 결재함: 사람 승인 · 감사 로그 |
| --- | --- |
| ![분석](docs/screenshots/analysis.png) | ![결재함](docs/screenshots/inbox.png) |

![탐색기: 객체 속성과 관계도](docs/screenshots/explorer.png)

## 아키텍처

```
운영자 UI (React)
   │                 ┌──────────────────────────┐
   ├──► Ontology API (FastAPI, async) ◄── 도구 호출 ── AI 에이전트 (LLM tool use)
   │        │                                          │
   │        ▼                                          ▼
   │   온톨로지 그래프 (Neo4j)                     문서 RAG (pgvector)
   │        ▲
   │   동기화 파이프라인 (YAML 온톨로지 정의)
   │        ▲
   └── 원천 데이터 (PostgreSQL)  ◄── Writeback (승인된 액션)
```

| 영역 | 기술 |
| --- | --- |
| API | Python 3.12, FastAPI (async) |
| 원천 데이터 / 벡터 | PostgreSQL 16 + pgvector |
| 온톨로지 | Neo4j 5 (Cypher), YAML 스키마 |
| LLM | 자체 Provider 인터페이스 — Claude API(기본) / Ollama 로컬 모델 ([ADR-0001](docs/adr/0001-llm-provider-adapter.md)) |
| UI | React + TypeScript, Cytoscape.js |
| 인프라 | Docker Compose, GitHub Actions |

## 빠른 시작

```bash
cp .env.example .env        # ANTHROPIC_API_KEY 입력 (또는 LLM_PROVIDER=ollama)
docker compose up -d --build
curl localhost:8000/health  # {"status":"ok","checks":{"postgres":"ok","neo4j":"ok"}}
docker compose exec api uv run --no-dev python -m app.seed.load      # 합성 공장 데이터 적재
docker compose exec api uv run --no-dev python -m app.pipeline.sync  # 온톨로지 그래프 생성
docker compose exec api uv run --no-dev python -m app.rag.ingest     # 현장 문서 검색 색인
```

- **운영자 화면: http://localhost:5173**
- API 문서: http://localhost:8000/docs
- Neo4j 브라우저: http://localhost:7474

해 볼 만한 요청:

```bash
# SC-1 공급사 SUP-EVA-1 납품이 5일 늦어지면 어떤 고객 주문이 위험한가?
curl "localhost:8000/functions/supplier-delay-impact?supplier_id=SUP-EVA-1&delay_days=5"
# SC-2 11월 접착 불량(bond_gap)의 원인 후보 (로트·공급사·설비)
curl "localhost:8000/functions/defect-root-cause?defect_type=bond_gap"
# 객체 조회·필터·이웃 그래프
curl "localhost:8000/objects/MaterialLot?status=available&limit=5"
curl "localhost:8000/objects/MaterialLot/LOT-ADH-02-1110/neighbors?depth=2"
# 현장 문서(매뉴얼·SOP) 검색
curl -G localhost:8000/documents/search --data-urlencode "q=접착 들뜸이 급증하면?"
# AI 에이전트에게 질문 (ANTHROPIC_API_KEY 또는 Ollama 필요)
curl -X POST localhost:8000/agent/chat -H 'content-type: application/json' \
  -d '{"message":"11월 접착 불량이 늘었는데 원인과 조치를 알려줘"}'
# 액션: 의심 로트 격리 제안 → 승인 (승인 전에는 아무것도 바뀌지 않음)
curl -X POST localhost:8000/actions/QuarantineLot -H 'content-type: application/json' \
  -d '{"parameters":{"lot_id":"LOT-ADH-02-1110","reason":"bond_gap 급증"},"proposed_by":"qa"}'
curl -X POST localhost:8000/actions/1/approve -H 'content-type: application/json' \
  -d '{"decided_by":"manager"}'
```

로컬 개발 (UI는 `cd frontend && npm install && npm run dev`, API를 8000번에 띄운 상태):

```bash
cd backend && uv sync && uv run pytest
SOLEGRAPH_DB_TESTS=1 uv run pytest tests/integration   # DB 컨테이너가 떠 있을 때
```

## 로드맵

- [x] 레포·Docker Compose·헬스체크·LLM Provider 인터페이스
- [x] 요구사항 정의서, 온톨로지 설계서, ERD, 온톨로지 YAML + 검증
- [x] 합성 데이터 생성기 + PostgreSQL 스키마 (시나리오 패턴 내장)
- [x] YAML 온톨로지 → Neo4j 동기화 파이프라인
- [x] Ontology REST API: 조회·탐색·영향도 분석·원인 추적
- [x] 액션 API: 제안 → 사람 승인 → 원본 DB·그래프 반영, 감사 로그
- [x] 문서 RAG: 품질 매뉴얼·SOP 검색 (pgvector, 임베딩 교체 가능)
- [x] AI 에이전트: 온톨로지·분석 함수·문서 검색·액션 제안을 도구로 쓰는 tool-use 루프
- [x] 운영자 UI: 분석 · 탐색기(관계도) · AI 채팅 · 결재함 (본인 제안 승인 금지)
- [ ] 데모 영상, 2번째 도메인 예제, 에이전트 평가셋, C# 설비 시뮬레이터

## 문서

- [요구사항 정의서](docs/requirements.md)
- [온톨로지 설계서](docs/ontology-design.md)
- [ERD](docs/erd.md)
- [docs/adr](docs/adr) — 설계 결정 기록
