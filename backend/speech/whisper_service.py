"""
Faster-Whisper Speech-to-Text Service.

The model is loaded lazily and guarded so concurrent first requests do not
initialize multiple copies. Existing model defaults and transcribe() contract
are preserved.
"""
import logging
import os
import threading

from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)


class WhisperService:
    def __init__(self):
        self.model = None
        self._model_lock = threading.Lock()

    def load_model(self):
        if self.model is not None:
            return self.model

        with self._model_lock:
            if self.model is None:
                model_size = os.getenv("WHISPER_MODEL_SIZE", "medium").strip() or "medium"
                device = os.getenv("WHISPER_DEVICE", "cpu").strip() or "cpu"
                compute_type = os.getenv("WHISPER_COMPUTE_TYPE", "int8").strip() or "int8"

                logger.info(
                    "Loading Faster-Whisper model=%s device=%s compute_type=%s",
                    model_size, device, compute_type
                )
                self.model = WhisperModel(
                    model_size_or_path=model_size,
                    device=device,
                    compute_type=compute_type,
                )
                logger.info("Whisper Model Loaded Successfully")

        return self.model

    def transcribe(self, audio_path: str, language: str = None):
        model = self.load_model()

        beam_size = int(os.getenv("WHISPER_BEAM_SIZE", "5"))
        if beam_size < 1 or beam_size > 10:
            beam_size = 5

        vad_filter = os.getenv("WHISPER_VAD_FILTER", "true").strip().lower() not in {
            "0", "false", "no", "off"
        }

        logger.info(
            "Starting Faster-Whisper transcription. language=%s",
            language or "auto"
        )

        segments, info = model.transcribe(
            audio_path,
            beam_size=beam_size,
            vad_filter=vad_filter,
            language=language,
        )

        text = " ".join(
            segment.text.strip()
            for segment in segments
            if getattr(segment, "text", "").strip()
        ).strip()

        detected_language = getattr(info, "language", language)
        language_probability = getattr(info, "language_probability", 0.0)

        logger.info(
            "Whisper transcription complete. detected_language=%s confidence=%s",
            detected_language, language_probability
        )

        return {
            "text": text,
            "language": detected_language,
            "language_probability": language_probability,
        }


whisper_service = WhisperService()
