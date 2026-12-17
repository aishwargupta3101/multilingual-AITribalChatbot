from unittest.mock import MagicMock, call

import pytest

from backend.services.translation_service import TranslationService
from backend.translation.runpod_indictrans_client import RunPodIndicTransClient


def make_translation_service():
    service = TranslationService.__new__(TranslationService)
    service.indictrans = MagicMock()
    service.nllb = MagicMock()
    service.indictrans.translate.return_value = "indic-result"
    service.nllb.translate.return_value = "nllb-result"
    return service


def test_ordinary_indic_pair_uses_indictrans():
    service = make_translation_service()

    result = service._translate_uncached("hello", "english", "hindi")

    assert result == "indic-result"
    service.indictrans.translate.assert_called_once_with(
        text="hello", source_language="english", target_language="hindi"
    )
    service.nllb.translate.assert_not_called()


def test_manipuri_pair_uses_nllb():
    service = make_translation_service()

    result = service._translate_uncached("hello", "english", "manipuri")

    assert result == "nllb-result"
    service.nllb.translate.assert_called_once_with(
        text="hello", source_language="english", target_language="manipuri"
    )
    service.indictrans.translate.assert_not_called()


def test_hindi_to_manipuri_uses_indictrans_then_nllb():
    service = make_translation_service()
    service.indictrans.translate.return_value = "english-intermediate"

    result = service._translate_uncached("नमस्ते", "hindi", "manipuri")

    assert result == "nllb-result"
    service.indictrans.translate.assert_called_once_with(
        text="नमस्ते", source_language="hindi", target_language="english"
    )
    service.nllb.translate.assert_called_once_with(
        text="english-intermediate",
        source_language="english",
        target_language="manipuri",
    )


def test_meitei_mayek_conversion_path_is_preserved(monkeypatch):
    service = make_translation_service()
    converter = MagicMock()
    converter.convert_bengali_to_meitei.return_value = "meitei-script"
    monkeypatch.setattr(
        "backend.services.translation_service.meitei_script_converter",
        converter,
    )
    monkeypatch.setattr(
        "backend.services.translation_service.sarvam_translation_service.is_configured",
        lambda: False,
    )
    service.nllb.translate.return_value = "bengali-script"

    result = service._translate_uncached(
        "hello", "english", "manipuri_mtei"
    )

    assert result == "meitei-script"
    service.nllb.translate.assert_called_once_with(
        text="hello", source_language="english", target_language="manipuri"
    )
    converter.convert_bengali_to_meitei.assert_called_once_with("bengali-script")


def test_sarvam_failure_falls_back_to_nllb_and_converter(monkeypatch):
    service = make_translation_service()
    converter = MagicMock()
    converter.convert_bengali_to_meitei.return_value = "meitei-fallback"
    sarvam = MagicMock()
    sarvam.is_configured.return_value = True
    sarvam.translate_english_to_manipuri_mtei.side_effect = RuntimeError("offline")
    monkeypatch.setattr(
        "backend.services.translation_service.meitei_script_converter",
        converter,
    )
    monkeypatch.setattr(
        "backend.services.translation_service.sarvam_translation_service",
        sarvam,
    )
    service.nllb.translate.return_value = "bengali-fallback"

    result = service._translate_uncached(
        "hello", "english", "manipuri_mtei"
    )

    assert result == "meitei-fallback"
    sarvam.translate_english_to_manipuri_mtei.assert_called_once_with("hello")
    service.nllb.translate.assert_called_once()
    converter.convert_bengali_to_meitei.assert_called_once_with("bengali-fallback")


def test_runpod_single_translation_falls_back_to_local_service():
    fallback = MagicMock()
    fallback.translate.return_value = "local-result"
    client = RunPodIndicTransClient(
        endpoint_id="test-endpoint",
        api_key="test-key",
        fallback_service=fallback,
    )
    client._submit_and_wait = MagicMock(side_effect=RuntimeError("remote unavailable"))

    result = client.translate("hello", "english", "hindi")

    assert result == "local-result"
    fallback.translate.assert_called_once_with("hello", "english", "hindi")


def test_runpod_batch_translation_falls_back_to_local_service():
    fallback = MagicMock()
    fallback.translate_batch.return_value = ["local-1", "local-2"]
    client = RunPodIndicTransClient(
        endpoint_id="test-endpoint",
        api_key="test-key",
        fallback_service=fallback,
    )
    client._submit_and_wait = MagicMock(side_effect=RuntimeError("remote unavailable"))

    result = client.translate_batch(
        ["one", "two"], "english", "hindi", batch_size=3
    )

    assert result == ["local-1", "local-2"]
    fallback.translate_batch.assert_called_once_with(
        ["one", "two"], "english", "hindi", batch_size=3
    )


def test_runpod_rejects_wrong_batch_length_and_uses_fallback():
    fallback = MagicMock()
    fallback.translate_batch.return_value = ["local-1", "local-2"]
    client = RunPodIndicTransClient(
        endpoint_id="test-endpoint",
        api_key="test-key",
        fallback_service=fallback,
    )
    client._submit_and_wait = MagicMock(
        return_value={"translations": ["only-one"]}
    )

    result = client.translate_batch(
        ["one", "two"], "english", "hindi"
    )

    assert result == ["local-1", "local-2"]
    fallback.translate_batch.assert_called_once()


def test_markdown_translation_preserves_code_urls_and_structure():
    service = make_translation_service()
    service.indictrans.translate_batch.side_effect = (
        lambda texts, source, target, batch_size=8:
        [f"translated:{item}" for item in texts]
    )
    source = (
        "# Heading\n"
        "\n"
        "Read the [guide](https://example.com/docs) and use `print(1)`.\n"
        "\n"
        "```python\n"
        "print('keep this code')\n"
        "```\n"
        "- First item\n"
    )

    result = service._translate_markdown_response(
        source, "english", "hindi"
    )

    assert result.startswith("# translated:Heading\n\n")
    assert "[guide](https://example.com/docs)" in result
    assert "`print(1)`" in result
    assert "```python\nprint('keep this code')\n```" in result
    assert "- translated:First item" in result
    service.indictrans.translate_batch.assert_called_once()
