"""Deterministic language routing metadata; does not perform translation or load models."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping, Any

try:
    from backend.translation.supported_languages import SUPPORTED_LANGUAGES
except Exception:
    SUPPORTED_LANGUAGES = {}

try:
    from backend.translation.language_detector import language_detector
except Exception:
    language_detector = None


@dataclass(frozen=True)
class LanguageRoute:
    language: str
    detected_language: str
    pipeline: str
    translation_status: str
    should_translate_input: bool
    should_translate_output: bool
    reason: str


class MultilingualRouter:
    """Resolve a requested language against the central registry without guessing support."""

    AUTO_VALUES = {"", "auto", "automatic", "detect", "detected", "unknown"}

    def __init__(
        self,
        registry: Mapping[str, Mapping[str, Any]] | None = None,
        detector: Callable[[str], str] | None = None,
    ):
        self.registry = registry if registry is not None else SUPPORTED_LANGUAGES
        self.detector = detector or (
            getattr(language_detector, "detect_language", None)
            if language_detector is not None else None
        )

    def detect(self, text: str) -> str:
        if not text or not text.strip() or self.detector is None:
            return "english"
        try:
            detected = str(self.detector(text) or "english").strip().lower().replace("-", "_").replace(" ", "_")
        except Exception:
            return "english"
        return detected if detected in self.registry else "english"

    def resolve(self, text: str, requested_language: str | None = None) -> LanguageRoute:
        requested = str(requested_language or "").strip().lower().replace("-", "_").replace(" ", "_")
        detected = self.detect(text)
        if requested in self.AUTO_VALUES:
            selected = detected
            reason = "automatic_detection" if selected != "english" else "detection_default"
        elif requested in self.registry:
            selected = requested
            reason = "user_selected"
        else:
            selected = detected
            reason = "unsupported_selection_fallback"

        metadata = self.registry.get(selected, {})
        status = str(metadata.get("translation_status", "unsupported"))
        if status == "dedicated_rag":
            pipeline = "dedicated_rag"
            translate_input = False
            translate_output = False
        elif status == "supported":
            pipeline = "generic_translation"
            translate_input = selected != "english"
            translate_output = selected != "english"
        elif status == "experimental":
            pipeline = "experimental_language"
            translate_input = False
            translate_output = False
        else:
            pipeline = "english_fallback"
            selected = "english"
            status = str(self.registry.get("english", {}).get("translation_status", "supported"))
            translate_input = False
            translate_output = False
            reason = "registry_entry_missing"
        return LanguageRoute(
            language=selected,
            detected_language=detected,
            pipeline=pipeline,
            translation_status=status,
            should_translate_input=translate_input,
            should_translate_output=translate_output,
            reason=reason,
        )


multilingual_router = MultilingualRouter()
