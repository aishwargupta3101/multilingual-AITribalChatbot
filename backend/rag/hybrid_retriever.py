
from backend.rag.retriever import retriever
from backend.rag.bm25_retriever import bm25_search


class HybridRetriever:
    """Combine FAISS semantic retrieval and BM25 keyword retrieval."""

    STRUCTURAL_FIELDS = (
        "source", "chunk", "chunk_index", "page_number",
        "slide_number", "sheet_name", "section",
        "subsection", "table_name",
    )

    @classmethod
    def _identity(cls, document):
        metadata = document.metadata or {}
        return (
            document.page_content,
            tuple(
                (key, str(metadata.get(key, "")))
                for key in cls.STRUCTURAL_FIELDS
            ),
        )

    def _retrieve_one(self, question, vector_db_path, k):
        scores = {}

        # FAISS semantic retrieval
        try:
            faiss_documents = retriever.retrieve(
                question=question,
                vector_db_path=vector_db_path,
                k=k,
            ) or []
        except Exception as exc:
            print(f"FAISS retrieval warning: {exc}")
            faiss_documents = []

        # BM25 keyword retrieval
        try:
            bm25_documents = bm25_search.retrieve(
                question=question,
                vector_db_path=vector_db_path,
                k=k,
            ) or []
        except Exception as exc:
            print(f"BM25 retrieval warning: {exc}")
            bm25_documents = []

        # Reciprocal-rank-style fusion
        for rank, document in enumerate(faiss_documents):
            key = self._identity(document)
            scores.setdefault(
                key, {"document": document, "score": 0}
            )
            scores[key]["score"] += 2 * (k - rank)

        for rank, document in enumerate(bm25_documents):
            key = self._identity(document)
            scores.setdefault(
                key, {"document": document, "score": 0}
            )
            scores[key]["score"] += k - rank

        ranked = sorted(
            scores.values(),
            key=lambda item: item["score"],
            reverse=True,
        )

        results = []
        for item in ranked[:k]:
            document = item["document"]
            metadata = document.metadata or {}

            metadata.setdefault("source", "UPLOADED_DOCUMENT")
            metadata.setdefault("chunk", metadata.get("chunk_index", "Unknown"))
            metadata.setdefault("category", "Unknown")

            document.metadata = metadata
            results.append(document)

        return results

    def retrieve(self, question, vector_db_path, k=4):
        """Backward-compatible single-question retrieval."""
        if not vector_db_path or not question:
            return []

        return self._retrieve_one(
            question=question,
            vector_db_path=vector_db_path,
            k=max(1, min(int(k), 20)),
        )

    def retrieve_many(
        self,
        questions,
        vector_db_path,
        k=7,
        max_queries=4,
    ):
        """Retrieve for multiple questions and merge duplicate chunks."""
        if not vector_db_path:
            return []

        queries = []
        for question in questions or []:
            cleaned = str(question).strip()
            if cleaned and cleaned.lower() not in {
                query.lower() for query in queries
            }:
                queries.append(cleaned)

            if len(queries) >= max(1, min(int(max_queries), 4)):
                break

        if not queries:
            return []

        merged = {}
        per_query_k = max(1, min(int(k), 20))

        for question in queries:
            documents = self._retrieve_one(
                question=question,
                vector_db_path=vector_db_path,
                k=per_query_k,
            )

            for rank, document in enumerate(documents):
                key = self._identity(document)
                merged.setdefault(
                    key, {"document": document, "score": 0}
                )
                merged[key]["score"] += per_query_k - rank

        ranked = sorted(
            merged.values(),
            key=lambda item: item["score"],
            reverse=True,
        )

        return [
            item["document"]
            for item in ranked[:max(1, min(int(k), 20))]
        ]


hybrid_retriever = HybridRetriever()
