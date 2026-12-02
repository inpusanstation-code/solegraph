import uuid

import httpx

from app.errors import UpstreamUnavailableError
from app.llm.base import LLMResponse, Message, ToolCall, ToolSpec


class OllamaProvider:
    """Local model via Ollama's /api/chat (supports tool calling on capable models)."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_s: float = 120.0):
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_s

    @staticmethod
    def _to_wire(messages: list[Message], system: str) -> list[dict]:
        wire: list[dict] = [{"role": "system", "content": system}] if system else []
        for m in messages:
            item: dict = {"role": m.role, "content": m.content}
            if m.tool_calls:
                item["tool_calls"] = [
                    {"function": {"name": c.name, "arguments": c.arguments}} for c in m.tool_calls
                ]
            wire.append(item)
        return wire

    async def complete(
        self,
        messages: list[Message],
        *,
        system: str = "",
        tools: list[ToolSpec] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        body: dict = {
            "model": self._model,
            "messages": self._to_wire(messages, system),
            "stream": False,
            "options": {"num_predict": max_tokens},
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.input_schema,
                    },
                }
                for t in tools
            ]
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                r = await client.post(f"{self._base_url}/api/chat", json=body)
                r.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError(f"Ollama unreachable: {exc}") from exc

        msg = r.json().get("message", {})
        calls = [
            ToolCall(
                id=f"call_{uuid.uuid4().hex[:8]}",
                name=c["function"]["name"],
                arguments=c["function"].get("arguments") or {},
            )
            for c in msg.get("tool_calls") or []
        ]
        return LLMResponse(
            text=msg.get("content", ""),
            tool_calls=calls,
            stop_reason="tool_use" if calls else "end_turn",
        )
