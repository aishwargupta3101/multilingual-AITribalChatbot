from backend.rag.hybrid_retriever import hybrid_retriever
from backend.document_processing.document_query_planner import (
    context_budget, retrieval_limit, split_document_question,
)
from data.tai_khamti.tai_khamti_retriever import TaiKhamtiRetriever
from backend.llm.llama_service import llama_service


class RAGService:
    def __init__(self):
        print("=" * 70)
        print("INITIALIZING RAG SERVICE")
        print("=" * 70)
        self.tai_khamti_retriever = TaiKhamtiRetriever(top_k=4)
        print("Tai Khamti RAG initialized successfully.")

    @staticmethod
    def _location(metadata):
        fields = []
        for key, label in (
            ("page_number", "Page"), ("slide_number", "Slide"),
            ("sheet_name", "Sheet"), ("section", "Section"),
            ("subsection", "Subsection"), ("table_name", "Table"),
        ):
            value = metadata.get(key)
            if value not in (None, ""):
                fields.append(f"{label}: {value}")
        return " | ".join(fields)

    def build_context(self, question: str, vector_db_path: str = None):
        if vector_db_path:
            queries = split_document_question(question)
            k = retrieval_limit(question)
            if len(queries) > 1 and hasattr(hybrid_retriever, "retrieve_many"):
                documents = hybrid_retriever.retrieve_many(
                    questions=queries, vector_db_path=vector_db_path,
                    k=k, max_total=16 if k >= 7 else 10,
                )
            else:
                documents = hybrid_retriever.retrieve(
                    question=question, vector_db_path=vector_db_path, k=k
                )
            if not documents:
                return {"context": "", "sources": []}

            budget = context_budget(question)
            context_parts, sources = [], []
            seen = set()
            for document in documents:
                metadata = document.metadata or {}
                source = metadata.get("source", "UPLOADED_DOCUMENT")
                chunk = metadata.get("chunk", "Unknown")
                location = self._location(metadata)
                header = f"Source: {source} | Chunk: {chunk}"
                if location:
                    header += f" | {location}"
                excerpt = f"[{header}]\n{document.page_content}"
                identity = (source, chunk, document.page_content)
                if identity in seen:
                    continue
                seen.add(identity)
                remaining = budget - sum(len(part) + 2 for part in context_parts)
                if remaining <= 0:
                    break
                context_parts.append(excerpt[:remaining])
                source_item = {
                    "source": source,
                    "chunk": chunk,
                    "category": metadata.get("category", "Unknown"),
                }
                for key in (
                    "page_number", "section", "subsection", "table_name",
                    "sheet_name", "slide_number", "chunk_index",
                    "section_index", "section_chunk_index", "document_type",
                ):
                    if metadata.get(key) is not None:
                        source_item[key] = metadata[key]
                sources.append(source_item)
            return {"context": "\n\n".join(context_parts), "sources": sources}

        # Dedicated Tai Khamti retrieval path remains separate and unchanged.
        print("=" * 70)
        print("USING TAI KHAMTI KNOWLEDGE BASE")
        print("Question:", question)
        print("=" * 70)
        results = self.tai_khamti_retriever.search(question, top_k=4)
        results = [item for item in results if item.get("score", 0.0) >= 0.55]
        if not results:
            return {"context": "", "sources": []}
        context_parts, sources = [], []
        for result in results:
            context_parts.append(
                f"Category: {result.get('category', 'Unknown')}\n"
                f"English: {result.get('english', '')}"
            )
            sources.append({
                "id": result.get("id", "Unknown"),
                "category": result.get("category", "Unknown"),
                "score": "Tai Khamti Knowledge Base",
                "similarity": result.get("score", 0.0),
            })
        return {"context": "\n\n".join(context_parts), "sources": sources}

    async def generate_answer(
        self, question: str, vector_db_path: str = None,
        context: str = "", sources: list = None
    ):
        if sources is None:
            sources = []
        if not context.strip():
            result = self.build_context(question, vector_db_path)
            context, sources = result.get("context", ""), result.get("sources", [])
        if not context.strip():
            return {
                "answer": "I couldn't find that information in the Tai Khamti knowledge base.",
                "sources": [],
            }
        prompt = f"""
You are a helpful AI assistant for the Tai Khamti community.
Answer using only the supplied knowledge. Do not invent facts or combine
unrelated entries. If the answer is not present, say that the information
could not be found in the Tai Khamti knowledge base. Always answer in English.

KNOWLEDGE:
{context}

QUESTION:
{question}

ANSWER:
"""
        answer = await llama_service.generate_response(
            [{"role": "user", "content": prompt}]
        )
        return {
            "answer": answer or "I couldn't generate an answer.",
            "sources": sources,
        }


rag_service = RAGService()
