"""Multilingual TTS with lazy AI4Bharat Indic Parler-TTS support.

The existing /tts JSON response contract is preserved:
{audio_path, filename, language, status, format, provider}.
English/Hindi continue to use gTTS. Other STT-enabled Indic languages use
AI4Bharat Indic Parler-TTS. Model dependencies are imported and loaded only
when an Indic TTS request is made.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from gtts import gTTS
from gtts.lang import tts_langs

from backend.schemas.tts import TTSRequest
from backend.utils.response import ResponseBuilder

logger = logging.getLogger(__name__)


class TTSService:
    AUDIO_DIR = Path("data/audio/output")
    DEFAULT_MAX_TEXT_CHARS = 5000
    PARLER_MODEL_ID = os.getenv("INDIC_PARLER_MODEL", "ai4bharat/indic-parler-tts")
    PARLER_ENABLED = os.getenv("ENABLE_INDIC_PARLER_TTS", "1").strip().lower() in {
        "1", "true", "yes", "on"
    }

    # Values are provider identifiers, not claims of measured speech quality.
    LANGUAGE_CODES = {
        "english": "gtts:en",
        "hindi": "gtts:hi",
        "assamese": "parler:assamese",
        "bengali": "parler:bengali",
        "gujarati": "parler:gujarati",
        "kannada": "parler:kannada",
        "malayalam": "parler:malayalam",
        "manipuri": "parler:manipuri",
        # Same spoken language/model route; script/pronunciation needs separate QA.
        "manipuri_mtei": "parler:manipuri",
        "marathi": "parler:marathi",
        "nepali": "parler:nepali",
        "punjabi": "parler:punjabi",
        "sanskrit": "parler:sanskrit",
        "tamil": "parler:tamil",
        "telugu": "parler:telugu",
        "urdu": "parler:urdu",
    }

    PARLER_LANGUAGES = {
        "assamese", "bengali", "gujarati", "kannada", "malayalam",
        "manipuri", "marathi", "nepali", "punjabi", "sanskrit",
        "tamil", "telugu", "urdu",
    }
    SPEAKERS = {
        "assamese": "Sita", "bengali": "Aditi", "gujarati": "Neha",
        "kannada": "Anu", "malayalam": "Anjali", "manipuri": "Laishram",
        "marathi": "Sunita", "nepali": "Amrita", "punjabi": "Aditi",
        "sanskrit": "Aryan", "tamil": "Jaya", "telugu": "Lalitha",
        "urdu": "Aditi",
    }

    def __init__(self):
        self.AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        self._parler_model = None
        self._parler_tokenizer = None
        self._description_tokenizer = None
        self._device = None
        self._model_lock = threading.Lock()
        self._generation_lock = threading.Lock()

    @classmethod
    def max_text_chars(cls):
        try:
            configured = int(os.getenv("TTS_MAX_TEXT_CHARS", str(cls.DEFAULT_MAX_TEXT_CHARS)))
        except (TypeError, ValueError):
            configured = cls.DEFAULT_MAX_TEXT_CHARS
        return max(1, min(configured, 20000))

    def _load_parler(self):
        if self._parler_model is not None:
            return
        with self._model_lock:
            if self._parler_model is not None:
                return
            if not self.PARLER_ENABLED:
                raise RuntimeError(
                    "Indic TTS is disabled. Set ENABLE_INDIC_PARLER_TTS=1 and restart."
                )
            try:
                import torch
                from parler_tts import ParlerTTSForConditionalGeneration
                from transformers import AutoTokenizer
            except ImportError as exc:
                raise RuntimeError(
                    "Indic TTS dependencies are missing. Install parler_tts, transformers, "
                    "torch, soundfile and the project's pinned audio dependencies."
                ) from exc

            self._device = "cuda:0" if torch.cuda.is_available() else "cpu"
            logger.info("Loading Indic Parler-TTS model %s on %s", self.PARLER_MODEL_ID, self._device)
            model = ParlerTTSForConditionalGeneration.from_pretrained(self.PARLER_MODEL_ID)
            model = model.to(self._device)
            tokenizer = AutoTokenizer.from_pretrained(self.PARLER_MODEL_ID)
            description_tokenizer = AutoTokenizer.from_pretrained(
                model.config.text_encoder._name_or_path
            )
            model.eval()
            self._parler_model = model
            self._parler_tokenizer = tokenizer
            self._description_tokenizer = description_tokenizer
            logger.info("Indic Parler-TTS model loaded")

    def _generate_parler_wav(self, text: str, language: str, output_path: Path):
        import soundfile as sf
        import torch

        self._load_parler()
        speaker = self.SPEAKERS.get(language, "Aditi")
        description = (
            f"{speaker} speaks clearly in {language}, at a moderate pace and pitch. "
            "The recording is clear, natural speech with no background noise."
        )
        desc_inputs = self._description_tokenizer(
            description, return_tensors="pt"
        ).to(self._device)
        prompt_inputs = self._parler_tokenizer(
            text, return_tensors="pt"
        ).to(self._device)

        # Serialise inference: one shared model instance is used by the service.
        with self._generation_lock, torch.inference_mode():
            audio = self._parler_model.generate(
                input_ids=desc_inputs.input_ids,
                attention_mask=desc_inputs.attention_mask,
                prompt_input_ids=prompt_inputs.input_ids,
                prompt_attention_mask=prompt_inputs.attention_mask,
            )
        audio_array = audio.detach().cpu().numpy().squeeze()
        if audio_array.size == 0:
            raise RuntimeError("Indic Parler-TTS returned empty audio.")
        sf.write(
            str(output_path),
            audio_array,
            self._parler_model.config.sampling_rate,
            subtype="PCM_16",
        )

    @staticmethod
    def _generate_gtts(text: str, language_code: str, output_path: Path):
        catalogue = tts_langs()
        if language_code not in catalogue:
            raise RuntimeError(f"gTTS provider no longer lists language code '{language_code}'.")
        gTTS(text=text, lang=language_code, slow=False).save(str(output_path))

    def _generate_file(self, text: str, provider_route: str, audio_path: Path):
        """Backward-compatible generation hook retained from Phase 9.5.

        Existing reliability tests and integrations monkeypatch this method to
        simulate empty/partial provider output. Keep this single dispatch point
        so cleanup behavior remains testable and stable across TTS providers.
        """
        if not isinstance(provider_route, str) or ":" not in provider_route:
            raise RuntimeError("Invalid TTS provider route.")
        provider, provider_language = provider_route.split(":", 1)

        if provider == "gtts":
            self._generate_gtts(text, provider_language, audio_path)
        elif provider == "parler":
            if provider_language not in self.PARLER_LANGUAGES:
                raise RuntimeError(
                    f"No Indic TTS model route for '{provider_language}'."
                )
            self._generate_parler_wav(text, provider_language, audio_path)
        else:
            raise RuntimeError(f"Unknown TTS provider '{provider}'.")

    async def generate_audio(self, request: TTSRequest):
        text = (request.text or "").strip()
        language = (request.language or "english").strip().lower().replace(" ", "_")
        if not text:
            raise HTTPException(status_code=400, detail="Text cannot be empty.")

        max_chars = self.max_text_chars()
        if len(text) > max_chars:
            raise HTTPException(
                status_code=413,
                detail=f"Text exceeds the TTS limit of {max_chars} characters.",
            )

        provider_route = self.LANGUAGE_CODES.get(language)
        if not provider_route:
            raise HTTPException(
                status_code=400,
                detail=f"TTS is not configured for {language}.",
            )

        provider, provider_language = provider_route.split(":", 1)
        if provider == "parler" and provider_language not in self.PARLER_LANGUAGES:
            raise HTTPException(status_code=400, detail=f"No Indic TTS model route for {language}.")

        extension = "mp3" if provider == "gtts" else "wav"
        filename = f"{uuid4().hex}.{extension}"
        audio_path = self.AUDIO_DIR / filename

        try:
            # Keep the Phase 9.5 _generate_file hook as the single dispatch point.
            # This preserves monkeypatch-based failure/cleanup tests and older integrations.
            await asyncio.to_thread(
                self._generate_file, text, provider_route, audio_path
            )

            if not audio_path.is_file() or audio_path.stat().st_size == 0:
                raise RuntimeError("TTS provider returned an empty audio file.")

            return ResponseBuilder.success(
                message="Audio generated successfully.",
                data={
                    "audio_path": str(audio_path),
                    "filename": filename,
                    "language": language,
                    "status": "generated",
                    "format": extension,
                    "provider": "gTTS" if provider == "gtts" else "AI4Bharat Indic Parler-TTS",
                },
            )
        except HTTPException:
            audio_path.unlink(missing_ok=True)
            raise
        except Exception as exc:
            logger.exception("TTS generation failed for language=%s provider=%s", language, provider)
            audio_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=502,
                detail=f"TTS generation failed for {language}. Check provider dependencies and logs.",
            ) from exc


tts_service = TTSService()
