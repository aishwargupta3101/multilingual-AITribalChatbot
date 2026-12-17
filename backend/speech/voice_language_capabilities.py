"""Central registry for speech input language aliases.

This module must remain dependency-light: speech_service and speech_router
import it during application startup. Do not import stt_languages from this
module or import service/router modules here.
"""
import os

_INDIC_STT = {
    "assamese": "as",
    "bengali": "bn",
    "gujarati": "gu",
    "kannada": "kn",
    "malayalam": "ml",
    "marathi": "mr",
    "nepali": "ne",
    "punjabi": "pa",
    "sanskrit": "sa",
    "tamil": "ta",
    "telugu": "te",
    "urdu": "ur",
}


def _enabled() -> bool:
    # Preserve the previously working Indic STT configuration by default.
    # Set ENABLE_EXPERIMENTAL_INDIC_VOICE=0 to disable these additional routes.
    return os.getenv("ENABLE_EXPERIMENTAL_INDIC_VOICE", "1").strip().lower() in {
        "1", "true", "yes", "on"
    }


def stt_language_map() -> dict[str, str]:
    """Return Whisper language codes for configured Indic speech input."""
    return dict(_INDIC_STT) if _enabled() else {}


def stt_languages() -> set[str]:
    """Return all speech-input language identifiers."""
    base = {"english", "hindi", "manipuri", "manipuri_mtei"}
    return base | set(stt_language_map())
