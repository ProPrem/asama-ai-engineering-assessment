from __future__ import annotations

from hardware_assistant.config import LLMConfiguration, ProviderKind
from hardware_assistant.llm.contracts import (
    LLMProvider,
    ProviderErrorCategory,
    provider_error,
)
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.gemini import GeminiProvider
from hardware_assistant.llm.groq import GroqProvider
from hardware_assistant.llm.ollama import OllamaProvider


def create_provider(configuration: LLMConfiguration) -> LLMProvider:
    if configuration.provider == ProviderKind.FAKE:
        return FakeProvider()
    if configuration.provider == ProviderKind.GROQ:
        return GroqProvider(configuration)
    if configuration.provider == ProviderKind.GEMINI:
        if not configuration.allow_cloud_inference:
            raise provider_error(
                ProviderErrorCategory.CLOUD_DISABLED,
                "Cloud inference is disabled; explicitly set "
                "ALLOW_CLOUD_INFERENCE=true to opt in.",
            )
        if not configuration.gemini_api_key:
            raise provider_error(
                ProviderErrorCategory.MISSING_API_KEY,
                "Gemini credentials are not configured.",
            )
        if not configuration.model:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "LLM_MODEL must explicitly select a Gemini model.",
            )
        return GeminiProvider(configuration)
    if configuration.provider == ProviderKind.OLLAMA:
        if not configuration.model:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "LLM_MODEL must explicitly select an installed Ollama model.",
            )
        return OllamaProvider(configuration)
    raise provider_error(
        ProviderErrorCategory.CONFIGURATION,
        "The requested LLM provider is not supported.",
    )
