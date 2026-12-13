"""Provider-independent LLM contracts and optional adapters."""

from hardware_assistant.llm.contracts import (
    LLMProvider,
    MessageRole,
    ProviderCapabilities,
    ProviderErrorCategory,
    ProviderErrorInfo,
    ProviderFailure,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    ProviderToolDeclaration,
    TokenUsage,
)
from hardware_assistant.llm.evidence import (
    EvidenceSerializationError,
    make_tool_result_message,
    serialize_tool_result,
    validate_tool_result_content,
)
from hardware_assistant.llm.factory import create_provider
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.gemini import GeminiProvider
from hardware_assistant.llm.ollama import OllamaProvider
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    ToolCallValidationError,
    ValidatedToolCall,
    provider_tool_declarations,
    validate_tool_calls,
)

__all__ = [
    "EvidenceSerializationError",
    "FakeProvider",
    "GeminiProvider",
    "LLMProvider",
    "MessageRole",
    "OllamaProvider",
    "ProviderCapabilities",
    "ProviderErrorCategory",
    "ProviderErrorInfo",
    "ProviderFailure",
    "ProviderMessage",
    "ProviderRequest",
    "ProviderResponse",
    "ProviderToolCall",
    "ProviderToolDeclaration",
    "ProviderToolNameMap",
    "TokenUsage",
    "ToolCallValidationError",
    "ValidatedToolCall",
    "create_provider",
    "make_tool_result_message",
    "provider_tool_declarations",
    "serialize_tool_result",
    "validate_tool_calls",
    "validate_tool_result_content",
]
