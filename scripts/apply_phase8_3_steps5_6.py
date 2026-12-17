from pathlib import Path
import sys

rag_path = Path("backend/rag/rag_service.py")
chat_path = Path("backend/services/chat_service.py")
planner_path = Path("backend/document_processing/document_query_planner.py")
if not all(p.exists() for p in (rag_path, chat_path, planner_path)):
    sys.exit("STOP: expected RAG, chat service, or query planner file is missing. No changes made.")

rag_original = rag_path.read_text(encoding="utf-8")
chat_original = chat_path.read_text(encoding="utf-8")
rag = rag_original
chat = chat_original

rag_import_anchor = "from backend.rag.hybrid_retriever import hybrid_retriever"
if rag.count(rag_import_anchor) != 1:
    sys.exit("STOP: RAG import anchor mismatch. No changes made.")
rag = rag.replace(
    rag_import_anchor,
    rag_import_anchor + "\nfrom backend.rag.document_citations import (\n"
    "    build_document_source,\n    format_document_excerpt,\n)\n"
    "from backend.document_processing.document_query_planner import (\n"
    "    split_document_question,\n    retrieval_limit,\n)\n",
    1,
)

start_anchor = "        if vector_db_path:"
end_anchor = "        # Existing Tai Khamti retrieval logic."
if rag.count(start_anchor) != 1 or rag.count(end_anchor) != 1:
    sys.exit("STOP: uploaded-document/Tai Khamti RAG boundary mismatch. No changes made.")
start = rag.index(start_anchor)
end = rag.index(end_anchor, start)
replacement = """        if vector_db_path:
            print("=" * 70)
            print("USING UPLOADED DOCUMENT RAG")
            print("Vector DB:", vector_db_path)
            print("=" * 70)

            queries = split_document_question(question)
            retrieval_k = retrieval_limit(question)
            if len(queries) > 1 and hasattr(hybrid_retriever, "retrieve_many"):
                documents = hybrid_retriever.retrieve_many(
                    questions=queries,
                    vector_db_path=vector_db_path,
                    k=retrieval_k,
                    max_queries=4,
                )
            else:
                documents = hybrid_retriever.retrieve(
                    question=question,
                    vector_db_path=vector_db_path,
                    k=retrieval_k,
                )

            if not documents:
                return {"context": "", "sources": []}

            context = "\\n\\n".join(
                format_document_excerpt(document)
                for document in documents
            )
            sources = [
                build_document_source(document)
                for document in documents
            ]
            return {"context": context, "sources": sources}

"""
rag = rag[:start] + replacement + rag[end:]

chat_import_anchor = "from backend.rag.rag_service import rag_service"
if chat.count(chat_import_anchor) != 1:
    sys.exit("STOP: chat service import anchor mismatch. No changes made.")
chat = chat.replace(
    chat_import_anchor,
    chat_import_anchor + "\nfrom backend.document_processing.document_query_planner import context_budget",
    1,
)

limit_anchor = "            context = context[:24000]"
if chat.count(limit_anchor) != 1:
    sys.exit(
        "STOP: expected exactly one context[:24000] line in document chat; "
        f"found {chat.count(limit_anchor)}. No changes made."
    )
chat = chat.replace(
    limit_anchor,
    "            context = context[:context_budget(question_for_search)]",
    1,
)

prompt_anchor = '                "ANSWER STYLE:\\n"'
if chat.count(prompt_anchor) != 1:
    sys.exit("STOP: document-chat ANSWER STYLE prompt anchor mismatch. No changes made.")
citation_rules = (
    '                "7. Cite document locations using only the exact Page, Slide, Sheet, Section, "\n'
    '                "Subsection, or Table labels present in the retrieved excerpts. Never invent "\n'
    '                "a page number, slide, sheet, section, or source.\\n"\n'
    '                "8. For multi-part requests, answer each part in order and use the matching "\n'
    '                "retrieved excerpts. Clearly identify parts for which evidence was not retrieved.\\n"\n'
)
chat = chat.replace(prompt_anchor, citation_rules + prompt_anchor, 1)

if "format_document_excerpt(document)" not in rag:
    sys.exit("STOP: RAG post-validation failed. No changes made.")
if "context_budget(question_for_search)" not in chat or citation_rules.strip() not in chat:
    sys.exit("STOP: chat service post-validation failed. No changes made.")

for path, original in ((rag_path, rag_original), (chat_path, chat_original)):
    backup = path.with_suffix(path.suffix + ".phase8_3_steps5_6_backup")
    if not backup.exists():
        backup.write_text(original, encoding="utf-8")

rag_path.write_text(rag, encoding="utf-8")
chat_path.write_text(chat, encoding="utf-8")
print("Phase 8.3 Steps 5-6 integration applied.")
print("Backups created (if absent) for rag_service.py and chat_service.py.")
print("Tai Khamti branch was not edited.")
