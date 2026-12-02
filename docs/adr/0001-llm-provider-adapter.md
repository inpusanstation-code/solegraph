# ADR-0001: LLM 연동은 자체 Provider 인터페이스로 한다

- 상태: 채택
- 날짜: 2026-12-02

## 맥락

에이전트는 LLM의 tool use(함수 호출)에 의존한다. 데모는 Claude API로 하되, API 키가 없는 환경이나 비용·보안 이유로 로컬 모델(Ollama)로도 돌릴 수 있어야 한다. 선택지는 (1) 특정 SDK에 직접 의존, (2) LiteLLM 같은 범용 게이트웨이, (3) 얇은 자체 인터페이스였다.

## 결정

`app/llm/base.py`에 공급자 중립 타입(`Message`, `ToolSpec`, `ToolCall`, `LLMResponse`)과 `LLMProvider` 프로토콜을 두고, 공급자마다 어댑터(`AnthropicProvider`, `OllamaProvider`)를 구현한다. 설정값 `LLM_PROVIDER` 하나로 교체한다.

## 이유

- 에이전트 코드는 공급자를 모른다. 테스트에서 가짜 Provider로 바꿔 끼우기 쉽다.
- 필요한 기능은 "메시지 + 도구 호출" 하나뿐이라 어댑터가 각 100줄 안팎이다. 게이트웨이 의존성과 운영 부담을 질 이유가 적다.
- 공급자별 오류(타임아웃, 연결 실패)를 `UpstreamUnavailableError`(503)로 통일해 API 계층의 오류 처리를 단순하게 유지한다.

## 결과

- 새 공급자 추가 = 어댑터 1개 + 팩토리 분기 1줄.
- 스트리밍, 프롬프트 캐싱 같은 공급자 고유 기능은 필요해질 때 인터페이스를 확장한다.
