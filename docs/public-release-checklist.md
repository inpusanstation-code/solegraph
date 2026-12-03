# 레포 공개 전 점검표

- [ ] `.env`가 커밋된 적 없는지: `git log --all --full-history -- .env` 결과가 비어 있어야 함
- [ ] API 키·비밀번호 문자열 검색: `git grep -n -i "sk-ant\|api_key=" $(git rev-list --all)` 결과 없음
- [ ] README 화면 캡처가 최신인지 (docs/screenshots)
- [ ] `docker compose up -d --build` → 데이터 적재 3줄 → http://localhost:5173 정상
- [ ] 데모 영상 링크를 README 상단에 추가
- [ ] 가상 데이터·가상 문서임을 README에 명시 (실제 회사 데이터 아님)
- [ ] GitHub 레포 설명(About)과 토픽: ontology, knowledge-graph, neo4j, fastapi, llm-agent, rag
- [ ] Settings → Visibility → Public
