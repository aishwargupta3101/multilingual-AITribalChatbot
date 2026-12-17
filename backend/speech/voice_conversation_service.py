"""Orchestrate STT, optional translation and an existing chatbot session."""
import logging
import uuid

from backend.speech.speech_service import speech_service
from backend.services.translation_service import translation_service
from backend.services.chat_service import chat_service
from backend.schemas.chat import ChatRequest
from backend.speech.speech_router import SUPPORTED_RESPONSE_LANGUAGES
from backend.speech.voice_language_capabilities import stt_languages

logger = logging.getLogger(__name__)


class VoiceConversationService:
    async def process_audio(self, audio_path, input_language="english",
                            response_language="english", session_id=None):
        input_language = (input_language or "").strip().lower()
        response_language = (response_language or "").strip().lower()
        session_id = (session_id or "").strip() or f"voice-{uuid.uuid4()}"

        if input_language not in stt_languages():
            return self._failure("validation", f"Speech recognition is not configured for '{input_language}'.", session_id)
        if response_language not in SUPPORTED_RESPONSE_LANGUAGES:
            return self._failure("validation", f"Chat responses are not configured for '{response_language}'.", session_id)

        try:
            stt = await speech_service.speech_to_text(audio_path=audio_path, language=input_language)
        except Exception:
            logger.exception("Voice STT stage failed.")
            return self._failure("transcription", "Speech recognition failed.", session_id)

        if not isinstance(stt, dict) or not stt.get("success"):
            error = stt.get("error", "No speech could be recognized.") if isinstance(stt, dict) else "Invalid speech-recognition response."
            return self._failure("transcription", error, session_id)

        transcription = str(stt.get("text") or "").strip()
        if not transcription:
            return self._failure("transcription", "No speech could be recognized.", session_id)

        try:
            question = transcription if input_language == "english" else translation_service.translate(
                text=transcription, source_language=input_language, target_language="english"
            )
            question = str(question or "").strip()
        except Exception:
            logger.exception("Voice question translation failed.")
            return self._failure("translation", "The recognized question could not be translated.", session_id, transcription)

        if not question:
            return self._failure("translation", "The recognized question could not be prepared for the assistant.", session_id, transcription)

        try:
            request = ChatRequest(session_id=session_id, question=question,
                                  language=response_language, document_id=None)
            chat_result = await chat_service.process_chat(request)
        except Exception:
            logger.exception("Voice chatbot stage failed.")
            return self._failure("chat", "The assistant could not process the voice question.", session_id, transcription)

        if not isinstance(chat_result, dict):
            return self._failure("chat", "The assistant returned an invalid response.", session_id, transcription)
        data = chat_result.get("data")
        if not isinstance(data, dict):
            data = chat_result
        answer = str(data.get("answer") or data.get("response") or data.get("content") or "").strip()
        if chat_result.get("success") is False or not answer:
            error = chat_result.get("error") or data.get("error") or "The assistant did not return an answer."
            return self._failure("chat", error, session_id, transcription)

        return {
            "success": True, "stage": "completed", "transcription": transcription,
            "answer": answer, "input_language": input_language,
            "response_language": response_language,
            "detected_language": stt.get("language"),
            "confidence": stt.get("confidence", 0),
            "session_id": session_id, "response_type": "voice_chatbot_answer",
        }

    @staticmethod
    def _failure(stage, message, session_id, transcription=""):
        return {"success": False, "stage": stage, "error": str(message),
                "transcription": transcription, "answer": "", "session_id": session_id}


voice_conversation_service = VoiceConversationService()
