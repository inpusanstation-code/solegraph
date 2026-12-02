from app.config import Settings, get_settings
from app.llm.base import LLMProvider


def get_provider(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    if s.llm_provider == "anthropic":
        from app.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(api_key=s.anthropic_api_key, model=s.anthropic_model)
    if s.llm_provider == "ollama":
        from app.llm.ollama_provider import OllamaProvider

        return OllamaProvider(base_url=s.ollama_base_url, model=s.ollama_model)
    raise ValueError(f"Unknown LLM provider: {s.llm_provider}")
