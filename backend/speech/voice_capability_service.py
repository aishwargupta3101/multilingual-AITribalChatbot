"""Capability reporting for the currently configured voice pipelines.

This reports configuration, not measured recognition or synthesis quality.
"""
from backend.speech.voice_language_capabilities import stt_languages
from backend.speech.speech_router import SUPPORTED_RESPONSE_LANGUAGES
from backend.services.tts_service import TTSService


class VoiceCapabilityService:
    @staticmethod
    def list_capabilities():
        stt_available = set(stt_languages())
        tts_available = set(TTSService.LANGUAGE_CODES)
        response_available = set(SUPPORTED_RESPONSE_LANGUAGES)

        all_languages = sorted(
            stt_available | tts_available | response_available
        )

        items = []
        for language in all_languages:
            stt = language in stt_available
            tts = language in tts_available
            response = language in response_available

            items.append({
                "language": language,
                "stt": {
                    "configured": stt,
                    "status": "configured" if stt else "not_configured",
                },
                "tts": {
                    "configured": tts,
                    "status": "configured" if tts else "not_configured",
                },
                "chat_response": {
                    "configured": response,
                    "status": "configured" if response else "not_configured",
                },
                "full_voice_loop_configured": bool(stt and tts and response),
                "quality_validated": False,
            })

        return {
            "success": True,
            "scope": "configuration_only",
            "note": (
                "Configured routes and provider mappings do not guarantee "
                "runtime availability, pronunciation quality, or accuracy. "
                "Quality validation requires real audio tests and human review."
            ),
            "languages": items,
            "count": len(items),
        }


voice_capability_service = VoiceCapabilityService()
