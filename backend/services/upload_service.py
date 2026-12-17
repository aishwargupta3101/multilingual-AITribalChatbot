from pathlib import Path
from uuid import uuid4
from fastapi import UploadFile, HTTPException
from backend.config.settings import settings
from backend.document_processing.structured_document_loader import structured_document_loader
from backend.document_processing.text_splitter import document_splitter
from backend.rag.faiss_manager import faiss_manager
from backend.repositories.document_repository import document_repository


class UploadService:
    async def upload_document(
        self,
        session_id: str,
        user_id: str,
        language: str,
        file: UploadFile,
    ):
        language = language.lower().strip()
        allowed_languages = [
            "english", "hindi", "manipuri", "tai_khamti",
            "monpa", "naga", "mishmi"
        ]
        if language not in allowed_languages:
            raise HTTPException(status_code=400, detail=f"Unsupported language: {language}")

        extension = Path(file.filename or "").suffix.lower().lstrip(".")
        allowed_types = {
            item.strip().lower().lstrip(".")
            for item in settings.ALLOWED_FILE_TYPES.split(",")
            if item.strip()
        }
        if extension not in allowed_types:
            raise HTTPException(status_code=400, detail="Unsupported file type.")

        content = await file.read()
        if len(content) > settings.MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail="File exceeds maximum size.")

        document_id = str(uuid4())
        unique_filename = f"{document_id}.{extension}"
        upload_path = Path(settings.UPLOAD_DIR) / unique_filename
        upload_path.parent.mkdir(parents=True, exist_ok=True)
        upload_path.write_bytes(content)

        try:
            sections = structured_document_loader.load_sections(str(upload_path))
            documents = document_splitter.split_structured(
                sections=sections,
                source=file.filename
            )
            if not documents:
                raise ValueError("No readable text could be extracted from this document.")
            vector_db_path = f"vector_db/{language}/{document_id}"
            faiss_manager.create_and_save(
                documents=documents,
                vector_db_path=vector_db_path
            )
            await document_repository.save_document(
                session_id=session_id,
                user_id=user_id,
                document_id=document_id,
                filename=unique_filename,
                original_filename=file.filename,
                file_path=str(upload_path),
                vector_db_path=vector_db_path,
                file_size=len(content),
                file_type=extension,
                language=language
            )
        except HTTPException:
            upload_path.unlink(missing_ok=True)
            raise
        except Exception as exc:
            upload_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=400,
                detail=f"Document processing failed: {exc}"
            ) from exc

        return {
            "status": "success",
            "message": "Document uploaded successfully.",
            "document_id": document_id,
            "filename": unique_filename,
            "language": language,
            "vector_db_path": vector_db_path,
            "chunks_indexed": len(documents)
        }


upload_service = UploadService()
