from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field

from backend.services.video_learning_service import (
    video_learning_service,
    VideoLearningError,
    VideoLearningRateLimitError,
)
from backend.config.logger import logger

router = APIRouter(prefix="/video-learning", tags=["Video Learning"])


class VideoLessonRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    level: str = Field(default="beginner")
    output_language: str = Field(default="english")


async def _handle_video_learning_error(exc: Exception):
    if isinstance(exc, VideoLearningRateLimitError):
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    if isinstance(exc, VideoLearningError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    logger.exception("Unexpected video learning error")
    raise HTTPException(status_code=500, detail="Video lesson generation failed unexpectedly.") from exc


@router.post("/lesson")
async def create_video_lesson(request: VideoLessonRequest):
    try:
        result = await video_learning_service.create_lesson(
            url=request.url,
            level=request.level,
            output_language=request.output_language,
        )
        return {"success": True, "data": result}
    except (VideoLearningRateLimitError, VideoLearningError) as exc:
        await _handle_video_learning_error(exc)
    except Exception as exc:
        await _handle_video_learning_error(exc)


@router.post("/lesson/transcript")
async def create_video_lesson_from_transcript(
    transcript_file: UploadFile = File(...),
    level: str = Form(default="beginner"),
    output_language: str = Form(default="english"),
):
    """Generate a lesson from an uploaded .srt, .vtt or .txt transcript."""
    filename = (transcript_file.filename or "transcript.txt").strip()
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in {"srt", "vtt", "txt"}:
        raise HTTPException(status_code=400, detail="Upload a transcript in .srt, .vtt or .txt format.")

    content = await transcript_file.read(2_000_001)
    if len(content) > 2_000_000:
        raise HTTPException(status_code=413, detail="Transcript file must be 2 MB or smaller.")
    try:
        transcript_text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Transcript must be a UTF-8 text file.") from exc
    finally:
        await transcript_file.close()

    try:
        result = await video_learning_service.create_lesson_from_transcript(
            transcript_text=transcript_text,
            filename=filename,
            level=level,
            output_language=output_language,
        )
        return {"success": True, "data": result}
    except (VideoLearningRateLimitError, VideoLearningError) as exc:
        await _handle_video_learning_error(exc)
    except Exception as exc:
        await _handle_video_learning_error(exc)
