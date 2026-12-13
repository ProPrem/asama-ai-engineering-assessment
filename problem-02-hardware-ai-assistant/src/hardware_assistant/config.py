from __future__ import annotations

import ipaddress
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from urllib.parse import urlsplit


class ProviderKind(StrEnum):
    FAKE = "fake"
    GEMINI = "gemini"
    OLLAMA = "ollama"
    GROQ = "groq"


@dataclass(frozen=True, slots=True)
class LLMConfiguration:
    provider: ProviderKind = ProviderKind.FAKE
    model: str = ""
    gemini_api_key: str | None = field(default=None, repr=False, compare=False)
    ollama_base_url: str = "http://127.0.0.1:11434"
    timeout_seconds: float = 30.0
    max_output_tokens: int = 512
    allow_cloud_inference: bool = False
    groq_api_key: str | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.provider, ProviderKind):
            raise ValueError("LLM_PROVIDER must be fake, gemini, ollama, or groq.")
        if (
            not isinstance(self.model, str)
            or len(self.model) > 128
            or any(ord(char) < 32 or ord(char) == 127 for char in self.model)
        ):
            raise ValueError("LLM_MODEL is invalid.")
        if self.gemini_api_key is not None and not isinstance(self.gemini_api_key, str):
            raise ValueError("Gemini credential configuration is invalid.")
        if self.gemini_api_key is not None and not self.gemini_api_key.strip():
            object.__setattr__(self, "gemini_api_key", None)
        if self.groq_api_key is not None and (
            not isinstance(self.groq_api_key, str)
            or len(self.groq_api_key) > 512
            or any(not 33 <= ord(char) <= 126 for char in self.groq_api_key)
        ):
            raise ValueError("Groq credential configuration is invalid.")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or not 0.1 <= self.timeout_seconds <= 120
        ):
            raise ValueError("LLM_TIMEOUT_SECONDS must be between 0.1 and 120.")
        if (
            isinstance(self.max_output_tokens, bool)
            or not isinstance(self.max_output_tokens, int)
            or not 1 <= self.max_output_tokens <= 32_768
        ):
            raise ValueError("LLM_MAX_OUTPUT_TOKENS must be between 1 and 32768.")
        if not isinstance(self.allow_cloud_inference, bool):
            raise ValueError("ALLOW_CLOUD_INFERENCE must be true or false.")
        try:
            parts = urlsplit(self.ollama_base_url)
            port = parts.port
        except (AttributeError, TypeError, ValueError):
            raise ValueError(
                "OLLAMA_BASE_URL must be a valid HTTP(S) endpoint."
            ) from None
        if (
            not isinstance(self.ollama_base_url, str)
            or parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or len(self.ollama_base_url) > 2048
        ):
            raise ValueError("OLLAMA_BASE_URL must be a valid HTTP(S) endpoint.")
        try:
            loopback = ipaddress.ip_address(parts.hostname).is_loopback
        except ValueError:
            loopback = parts.hostname.lower() == "localhost"
        if not loopback:
            raise ValueError("OLLAMA_BASE_URL must use a loopback host.")
        if port is not None and not 1 <= port <= 65_535:
            raise ValueError("OLLAMA_BASE_URL port is invalid.")

    @classmethod
    def from_env(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> LLMConfiguration:
        import os

        values = os.environ if environment is None else environment
        provider_value = values.get("LLM_PROVIDER", ProviderKind.FAKE.value).strip()
        try:
            provider = ProviderKind(provider_value.lower())
        except ValueError:
            raise ValueError(
                "LLM_PROVIDER must be fake, gemini, ollama, or groq."
            ) from None

        cloud_value = values.get("ALLOW_CLOUD_INFERENCE", "false").strip().lower()
        if cloud_value not in {"true", "false"}:
            raise ValueError("ALLOW_CLOUD_INFERENCE must be true or false.")

        timeout_value = values.get("LLM_TIMEOUT_SECONDS", "30")
        token_value = values.get("LLM_MAX_OUTPUT_TOKENS", "512")
        try:
            timeout_seconds = float(timeout_value)
            max_output_tokens = int(token_value)
        except (TypeError, ValueError):
            raise ValueError(
                "LLM timeout and output-token settings are invalid."
            ) from None

        return cls(
            provider=provider,
            model=values.get("LLM_MODEL", "").strip(),
            gemini_api_key=values.get("GEMINI_API_KEY") or None,
            ollama_base_url=values.get(
                "OLLAMA_BASE_URL",
                "http://127.0.0.1:11434",
            ).rstrip("/"),
            timeout_seconds=timeout_seconds,
            max_output_tokens=max_output_tokens,
            allow_cloud_inference=cloud_value == "true",
            groq_api_key=(values.get("GROQ_API_KEY") or None)
            if provider == ProviderKind.GROQ
            else None,
        )
