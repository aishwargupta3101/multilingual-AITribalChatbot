import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from backend.speech.voice_capability_service import voice_capability_service
from backend.speech.voice_conversation_service import voice_conversation_service

router = APIRouter(prefix="/api/v1/voice", tags=["Voice Capabilities"])
MAX_VOICE_UPLOAD_BYTES = 25 * 1024 * 1024
VOICE_AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".mp4"}


@router.get("/capabilities")
async def get_voice_capabilities():
    return voice_capability_service.list_capabilities()


async def _save_voice_upload(audio: UploadFile) -> str:
    suffix = Path(audio.filename or "recording.wav").suffix.lower() or ".wav"
    if suffix not in VOICE_AUDIO_SUFFIXES:
        raise HTTPException(status_code=415, detail="Unsupported audio file format.")
    temp_path = None
    total = 0
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            temp_path = temp.name
            while True:
                chunk = await audio.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_VOICE_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Audio upload exceeds the 25 MB limit.")
                temp.write(chunk)
        if total == 0:
            raise HTTPException(status_code=400, detail="Audio file is empty.")
        return temp_path
    except Exception:
        if temp_path:
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise
    finally:
        await audio.close()


@router.post("/conversation")
async def voice_conversation(
    audio: UploadFile = File(...),
    input_language: str = Form("english"),
    response_language: str = Form("english"),
    session_id: str = Form(""),
):
    temp_path = await _save_voice_upload(audio)
    try:
        return await voice_conversation_service.process_audio(
            audio_path=temp_path, input_language=input_language,
            response_language=response_language, session_id=session_id,
        )
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass
