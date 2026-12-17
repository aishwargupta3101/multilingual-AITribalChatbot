from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.router import api_router
from backend.auth.auth_routes import router as auth_router
from backend.api.translation import router as translation_router
from backend.config.logger import logger
from backend.config.settings import settings
from backend.database.connection import mongodb
from backend.database.indexes import create_indexes
from backend.api.manipuri_tts import router as manipuri_tts_router
from backend.middleware import (
    LoggingMiddleware,
    TimerMiddleware,
    RequestIDMiddleware
)
from backend.translation.capability_router import router as translation_capability_router
from backend.project_builder.router import router as website_builder_router
from backend.routes.presentation_router import router as presentation_router
from backend.routes.education_router import router as education_router
from backend.routes.chapter_study_router import router as chapter_study_router
from backend.routes.education_lesson_router import (
    router as education_lesson_router,
)
from backend.tribal_languages.indian_language_router import router as indian_language_router
from backend.tribal_languages.gondi_language_router import router as gondi_language_router
from backend.exceptions import (
    TribalAIException,
    tribal_exception_handler,
    generic_exception_handler,
)
from backend.speech.voice_capability_router import (
    router as voice_capability_router,
)

from backend.tribal_languages.santali_onnx_router import router as santali_onnx_stt_router
from backend.speech.speech_router import router as speech_router
from backend.tts.tts_router import router as tts_router
from backend.tribal_languages.router import router as tribal_language_lab_router
from backend.tribal_languages.santali_language_router import router as santali_language_router
from backend.tribal_languages.santali_router import router as santali_experimental_router
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Tribal AI Chatbot Backend...")
    await mongodb.connect()
    await create_indexes()
    yield
    await mongodb.disconnect()
    logger.info("Stopping Tribal AI Chatbot Backend...")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(TimerMiddleware)
app.add_middleware(LoggingMiddleware)
app.include_router(
    website_builder_router,
    prefix="/api/v1",
)
app.include_router(api_router)
from backend.speech.voice_capability_router import (
    router as voice_capability_router,
)

app.include_router(voice_capability_router)
app.include_router(translation_capability_router)
app.include_router(auth_router)
app.include_router(translation_router)
app.include_router(speech_router)
app.include_router(tts_router)
app.include_router(education_lesson_router)
app.include_router(education_router)
app.include_router(chapter_study_router)
app.include_router(presentation_router)
app.include_router(indian_language_router)
app.include_router(gondi_language_router)
app.include_router(santali_onnx_stt_router)
app.include_router(manipuri_tts_router,prefix="/api/v1")
app.include_router(tribal_language_lab_router)
app.include_router(santali_onnx_stt_router)
app.include_router(santali_language_router)
#app.include_router(santali_experimental_router)
app.add_exception_handler(
    Exception,
    generic_exception_handler
)
app.add_exception_handler(
    TribalAIException,
    tribal_exception_handler
)
@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "status": "running",
        "version": settings.APP_VERSION,
    }