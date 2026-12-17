
import logging
import streamlit as st
import requests
from api.endpoints import BASE_URL
import json
logger = logging.getLogger(__name__)

class APIClient:
    @staticmethod
    def _auth_headers():
        token = st.session_state.get("auth_token")
        if not token:
            raise RuntimeError("Please sign in to continue.")
        return {"Authorization": f"Bearer {token}"}


    @staticmethod
    def voice_conversation(
        audio_bytes,
        input_language="english",
        response_language="english",
        session_id="",
    ):
        """Run one voice turn through STT, translation and the existing chat session."""
        if not audio_bytes:
            return {
                "success": False,
                "stage": "upload",
                "error": "Recording is empty.",
            }

        language = (input_language or "english").strip().lower()
        if language == "manipuri_mtei":
            language = "manipuri"

        try:
            response = requests.post(
                f"{BASE_URL}/api/v1/voice/conversation",
                files={
                    "audio": (
                        "voice_recording.wav",
                        audio_bytes,
                        "audio/wav",
                    )
                },
                data={
                    "input_language": language,
                    "response_language": (
                        response_language or "english"
                    ).strip().lower(),
                    "session_id": session_id or "",
                },
                timeout=300,
            )
            response.raise_for_status()
            result = response.json()
            if isinstance(result, dict):
                return result
            return {
                "success": False,
                "stage": "response",
                "error": "Invalid voice response.",
            }

        except requests.HTTPError as exc:
            detail = (
                exc.response.text[:1000]
                if exc.response is not None
                else str(exc)
            )
            logger.exception("Voice conversation HTTP request failed.")
            return {
                "success": False,
                "stage": "request",
                "error": detail,
            }
        except (requests.RequestException, ValueError) as exc:
            logger.exception("Voice conversation request failed.")
            return {
                "success": False,
                "stage": "request",
                "error": str(exc),
            }

    @staticmethod
    def upload_audio(endpoint, audio_path, language="english"):
        """Upload audio for speech recognition."""
        try:
            url = f"{BASE_URL}{endpoint}"
            with open(audio_path, "rb") as audio_file:
                language = language.lower().strip()
                if language == "manipuri_mtei":
                    language = "manipuri"
                response = requests.post(
                    url,
                    files={
                        "audio": (
                            "user_audio.wav",
                            audio_file,
                            "audio/wav",
                        )
                    },
                    data={"language": language},
                    timeout=300,
                )
            logger.info("Speech API Status: %s", response.status_code)
            logger.info("Speech API Response: %s", response.text[:2000])
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as e:
            error_detail = e.response.text if e.response is not None else str(e)
            logger.exception("Audio upload HTTP error: %s", error_detail)
            return {
                "success": False,
                "error": error_detail,
            }
        except (requests.RequestException, OSError, ValueError) as e:
            logger.exception("Audio upload failed.")
            return {
                "success": False,
                "error": str(e),
            }

    @staticmethod
    def translate_audio(
        audio_path,
        input_language="english",
        response_language="hindi",
    ):
        """Upload audio, transcribe it, and translate the transcription."""
        try:
            url = f"{BASE_URL}/api/v1/speech/translate"
            stt_language = input_language.lower().strip()
            if stt_language == "manipuri_mtei":
                stt_language = "manipuri"
            with open(audio_path, "rb") as audio_file:
                response = requests.post(
                    url,
                    files={
                        "audio": (
                            "user_audio.wav",
                            audio_file,
                            "audio/wav",
                        )
                    },
                    data={
                        "input_language": stt_language,
                        "response_language": response_language,
                    },
                    timeout=300,
                )
            logger.info("Audio translation status: %s", response.status_code)
            logger.info("Audio translation response: %s", response.text[:2000])
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as e:
            error_detail = e.response.text if e.response is not None else str(e)
            logger.exception("Audio translation HTTP error: %s", error_detail)
            return {
                "success": False,
                "error": error_detail,
            }
        except (requests.RequestException, OSError, ValueError) as e:
            logger.exception("Audio translation failed.")
            return {
                "success": False,
                "error": str(e),
            }
    @staticmethod
    def text_to_speech(text: str, language: str = "english"):
        """Generate speech and return playable MP3 or WAV bytes."""
        try:
            if not text or not text.strip():
                logger.error("TTS skipped: empty text.")
                return None

            # No trailing slash to avoid a 307 redirect.
            url = f"{BASE_URL}/api/v1/tts"

            logger.info("Sending TTS request to: %s", url)

            response = requests.post(
                url,
                json={
                    "text": text.strip(),
                    "language": language,
                },
                timeout=300,
            )

            logger.info("TTS HTTP Status: %s", response.status_code)
            logger.info(
                "TTS Content-Type: %s",
                response.headers.get("Content-Type"),
            )

            response.raise_for_status()

            # The backend returns raw MP3 bytes, not JSON.
            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if not any(kind in content_type for kind in ("audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav")):
                logger.error(
                    "TTS did not return audio. Content-Type: %s | Response: %s",
                    content_type,
                    response.text[:1000],
                )
                return None

            audio_bytes = response.content

            if not audio_bytes:
                logger.error("TTS returned an empty audio file.")
                return None

            logger.info(
                "Audio retrieved successfully: %s bytes",
                len(audio_bytes),
            )

            return audio_bytes

        except requests.HTTPError as e:
            logger.exception(
                "TTS HTTP error: %s | Response: %s",
                e,
                e.response.text[:1000]
                if e.response is not None
                else "No response",
            )
            return None

        except requests.RequestException as e:
            logger.exception("TTS request failed: %s", e)
            return None

    @staticmethod
    def manipuri_text_to_speech(
        text: str,
        script: str = "bengali",
        speaker: str = "female"
    ):
        """Generate Manipuri speech and return WAV bytes."""
        if not text or not text.strip():
            raise ValueError("Manipuri TTS text is empty.")

        url = f"{BASE_URL}/api/v1/manipuri-tts"
        try:
            response = requests.post(
                url,
                json={
                    "text": text.strip(),
                    "script": script,
                    "speaker": speaker
                },
                timeout=(15, 300)
            )
            content_type = response.headers.get("Content-Type", "").lower()

            if not response.ok:
                try:
                    detail = response.json().get("detail", response.text)
                except ValueError:
                    detail = response.text
                logger.error(
                    "Manipuri TTS failed: HTTP %s: %s",
                    response.status_code,
                    str(detail)[:2000]
                )
                raise RuntimeError(
                    f"Manipuri TTS API returned HTTP "
                    f"{response.status_code}: {str(detail)[:1000]}"
                )

            if "audio/wav" not in content_type and "audio/x-wav" not in content_type:
                raise RuntimeError(
                    f"Expected WAV audio, received Content-Type: "
                    f"{content_type or 'missing'}"
                )

            audio_bytes = response.content
            if not audio_bytes:
                raise RuntimeError("Manipuri TTS returned an empty audio file.")

            if not audio_bytes.startswith(b"RIFF") or audio_bytes[8:12] != b"WAVE":
                raise RuntimeError("Manipuli TTS response is not a valid WAV file.")

            logger.info("Manipuri TTS audio retrieved: %s bytes", len(audio_bytes))
            return audio_bytes

        except requests.Timeout as exc:
            logger.exception("Manipuri TTS timed out.")
            raise RuntimeError("Manipuri TTS timed out after waiting for the backend.") from exc
        except requests.RequestException as exc:
            logger.exception("Manipuri TTS request failed.")
            raise RuntimeError(f"Could not reach Manipuri TTS backend: {exc}") from exc

    @staticmethod
    def chat(
        question: str,
        session_id: str,
        language: str = "english",
    ):
        """Send a question to the Tribal AI chatbot."""
        try:
            url = f"{BASE_URL}/api/v1/chat/"

            logger.info("Sending chat request to: %s", url)
            logger.info("Chat question: %s", question)
            logger.info("Chat language: %s", language)
            logger.info("Chat session ID: %s", session_id)

            response = requests.post(
                url,
                json={
                    "question": question,
                    "session_id": session_id,
                    "language": language,
                },
                headers=APIClient._auth_headers(),
                timeout=300,
            )

            logger.info(
                "Chat HTTP Status: %s",
                response.status_code,
            )

            response.raise_for_status()

            result = response.json()

            logger.info(
                "CHAT API RESPONSE: %s",
                result,
            )

            return result

        except requests.HTTPError as e:
            logger.exception(
                "Chat HTTP error: %s | Response: %s",
                e,
                e.response.text[:2000]
                if e.response is not None
                else "No response",
            )
            return {
                "success": False,
                "error": f"Chat API error: {str(e)}",
            }

        except (requests.RequestException, ValueError) as e:
            logger.exception("Chat API request failed.")
            return {
                "success": False,
                "error": f"Chat API error: {str(e)}",
            }

    @staticmethod
    def upload(endpoint, uploaded_file, session_id, language="english"):
        """Upload and index a document using the deployed backend."""

        try:
            url = f"{BASE_URL}/{endpoint.lstrip('/')}"

            uploaded_file.seek(0)

            response = requests.post(
                url,
                files={
                    "file": (
                        uploaded_file.name,
                        uploaded_file.getvalue(),
                        uploaded_file.type or "application/octet-stream",
                    )
                },
                data={
                    "session_id": session_id,
                    "language": language.lower().strip(),
                },
                headers=APIClient._auth_headers(),
                timeout=(20, 900),
            )

            logger.info("Document upload status: %s", response.status_code)
            logger.info("Document upload response: %s", response.text[:2000])

            response.raise_for_status()
            return response.json()

        except requests.HTTPError as exc:
            detail = (
                exc.response.text
                if exc.response is not None
                else str(exc)
            )
            logger.exception("Document upload HTTP error.")
            return {"success": False, "error": detail}

        except (requests.RequestException, OSError, ValueError) as exc:
            logger.exception("Document upload failed.")
            return {"success": False, "error": str(exc)}

    @staticmethod
    def chat_with_document(
        document_id,
        question,
        session_id,
        language="english",
    ):
        """Ask questions about an uploaded document."""

        try:
            url = f"{BASE_URL}/api/v1/chat/"

            payload = {
                "document_id": document_id,
                "question": question,
                "session_id": session_id,
                "language": language,
            }

            response = requests.post(
                url,
                json=payload,
                headers=APIClient._auth_headers(),
                timeout=(20, 900),
            )

            logger.info(
                "Document chat status: %s",
                response.status_code,
            )

            logger.info(
                "Document chat response: %s",
                response.text[:2000],
            )

            response.raise_for_status()
            return response.json()

        except requests.HTTPError as exc:
            detail = (
                exc.response.text
                if exc.response is not None
                else str(exc)
            )
            logger.exception("Document chat HTTP error.")
            return {"success": False, "error": detail}

        except (requests.RequestException, ValueError) as exc:
            logger.exception("Document chat request failed.")
            return {"success": False, "error": str(exc)}

    @staticmethod
    def chat_stream(
        question: str,
        session_id: str,
        language: str = "english",
    ):
        """Stream chatbot response tokens from the backend."""
        url = f"{BASE_URL}/api/v1/chat/stream"

        try:
            with requests.post(
                url,
                json={
                    "question": question,
                    "session_id": session_id,
                    "language": language,
                },
                headers=APIClient._auth_headers(),
                stream=True,
                timeout=(10, 600),
            ) as response:

                response.raise_for_status()

                for line in response.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data: "):
                        continue

                    event = json.loads(line[6:])
                    yield event

        except requests.RequestException:
            logger.exception("Chat streaming request failed.")
            raise
        except (ValueError, KeyError):
            logger.exception("Invalid streaming response.")
            raise
    @staticmethod
    def translate_text(
        text: str,
        source_language: str,
        target_language: str,
    ):
        """Translate text between supported languages."""
        try:
            response = requests.post(
                f"{BASE_URL}/api/v1/translation/translate",
                json={
                    "text": text,
                    "source_language": source_language,
                    "target_language": target_language,
                },
                timeout=300,
            )

            response.raise_for_status()
            data = response.json()

            return (
                data.get("translated_text")
                or data.get("translation")
                or data.get("text")
                or ""
            )
        except (requests.RequestException, ValueError) as e:
            logger.exception("Text translation failed.")
            return ""

    @staticmethod
    def translate_document(
        uploaded_file,
        source_language,
        target_language,
    ):
        """Translate a document; return JSON for text responses or bytes for files."""
        from urllib.parse import unquote

        url = f"{BASE_URL}/api/v1/document-translation/"
        response = requests.post(
            url,
            files={
                "file": (
                    uploaded_file.name,
                    uploaded_file.getvalue(),
                    uploaded_file.type or "application/octet-stream",
                )
            },
            data={
                "source_language": source_language,
                "target_language": target_language,
            },
            timeout=(15, 900),
        )
        if not response.ok:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text

            raise RuntimeError(
                f"Document translation API failed "
                f"(HTTP {response.status_code}): {detail}"
            )

        content_type = response.headers.get("Content-Type", "").lower()
        if "application/json" in content_type:
            return response.json()

        output_name = response.headers.get("X-Translated-Filename")
        if output_name:
            output_name = unquote(output_name)
        else:
            output_name = f"{uploaded_file.name.rsplit('.', 1)[0]}_{target_language}.pdf"

        return {
            "success": True,
            "filename": output_name,
            "content_type": content_type or "application/octet-stream",
            "file_bytes": response.content,
            "source_language": source_language,
            "target_language": target_language,
        }

    @staticmethod
    def speech_to_text(audio_bytes, language="english"):
        """Transcribe recorded audio using the speech API."""
        try:
            url = f"{BASE_URL}/api/v1/speech/upload"
            language = language.lower().strip()
            if language == "manipuri_mtei":
                language = "manipuri"
            response = requests.post(
                url,
                files={
                    "audio": (
                        "recording.wav",
                        audio_bytes,
                        "audio/wav",
                    )
                },
                data={"language": language},
                timeout=300,
            )
            logger.info("Speech API Status: %s", response.status_code)
            logger.info("Speech API Response: %s", response.text[:2000])
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as e:
            error_detail = e.response.text if e.response is not None else str(e)
            logger.exception("Speech recognition HTTP error: %s", error_detail)
            return {
                "success": False,
                "error": error_detail,
            }
        except (requests.RequestException, OSError, ValueError) as e:
            logger.exception("Speech recognition failed.")
            return {
                "success": False,
                "error": str(e),
            }