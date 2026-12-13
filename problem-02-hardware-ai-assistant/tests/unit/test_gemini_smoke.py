from __future__ import annotations

import pytest

from hardware_assistant.llm import gemini_smoke


@pytest.mark.parametrize("arguments", [[], ["--run-live"]])
def test_gemini_smoke_requires_live_and_free_tier_confirmation_before_provider_creation(
    arguments: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_provider(_configuration: object) -> object:
        raise AssertionError(
            "The provider must not be created without explicit opt-in."
        )

    monkeypatch.setattr(gemini_smoke, "create_provider", unexpected_provider)

    with pytest.raises(SystemExit) as error:
        gemini_smoke.main(arguments)

    assert error.value.code == 2
