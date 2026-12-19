import numpy as np

from data.tai_khamti.tai_khamti_retriever import TaiKhamtiRetriever
from data.tai_khamti.tai_khamti_rag import TaiKhamtiRAG


class FakeIndex:
    def __init__(self, scores, indices):
        self.ntotal = len(indices)
        self._scores = np.asarray([scores], dtype="float32")
        self._indices = np.asarray([indices], dtype="int64")
        self.last_k = None

    def search(self, _embedding, k):
        self.last_k = k
        return self._scores[:, :k], self._indices[:, :k]


class FakeModel:
    def encode(self, _texts, **_kwargs):
        return np.asarray([[1.0, 0.0]], dtype="float32")


def make_retriever(documents, scores=None):
    retriever = TaiKhamtiRetriever(top_k=5, similarity_threshold=0.50)
    retriever.documents = documents
    retriever.index = FakeIndex(
        scores or [0.80] * len(documents), list(range(len(documents)))
    )
    retriever.model = FakeModel()
    retriever.load_database = lambda: None
    retriever.load_model = lambda: None
    return retriever


def test_factual_question_does_not_retrieve_unrelated_phrasebook_rows():
    documents = [
        {
            "id": 1,
            "source": "TAI_KHAMTI_500",
            "category": "Daily Conversation",
            "english": "They are talking.",
            "tai_khamti": "Khao lat kwam yu.",
        },
        {
            "id": 2,
            "source": "PHASE_2_4",
            "category": "Computer Science & Artificial Intelligence",
            "instruction": "What is artificial intelligence?",
            "english": "Artificial intelligence is a field of computer science.",
            "tai_khamti": "Tai Khamti answer",
        },
    ]
    retriever = make_retriever(documents)

    results = retriever.semantic_search(
        "What language do Tai Khamti people speak?", top_k=5
    )

    assert results == []


def test_factual_question_can_retrieve_matching_educational_knowledge():
    documents = [
        {
            "id": "phase2_4_1",
            "source": "PHASE_2_4",
            "category": "Computer Science & Artificial Intelligence",
            "instruction": "What is artificial intelligence?",
            "english": "Artificial intelligence enables computers to perform tasks.",
            "tai_khamti": "Tai Khamti answer",
        }
    ]
    retriever = make_retriever(documents)

    results = retriever.semantic_search("What is artificial intelligence?", top_k=5)

    assert len(results) == 1
    assert results[0]["id"] == "phase2_4_1"
    assert results[0]["dataset_source"] == "PHASE_2_4"
    assert results[0]["retrieval_method"] == "semantic"


def test_translation_query_can_search_phrasebook_documents():
    documents = [
        {
            "id": 12,
            "source": "TAI_KHAMTI_500",
            "category": "Greetings",
            "english": "Good morning.",
            "tai_khamti": "Mai suung taang caw.",
        }
    ]
    retriever = make_retriever(documents)

    results = retriever.semantic_search(
        "How do you say good morning in Tai Khamti?", top_k=5
    )

    assert len(results) == 1
    assert results[0]["id"] == 12


def test_query_intent_defaults_to_knowledge_unless_translation_is_explicit():
    assert TaiKhamtiRetriever.query_type("Tell me about Tai Khamti culture") == "knowledge"
    assert TaiKhamtiRetriever.query_type("Translate good morning into Tai Khamti") == "translation"


def test_rag_context_preserves_question_and_dataset_provenance():
    rag = TaiKhamtiRAG()
    rag.retriever = type("FakeRetriever", (), {
        "search": lambda self, question, top_k: [{
            "id": "phase2_4_1",
            "source": "PHASE_2_4",
            "dataset_source": "PHASE_2_4",
            "instruction": "What is artificial intelligence?",
            "category": "Computer Science",
            "english": "AI is a field of computer science.",
            "tai_khamti": "Tai Khamti answer",
            "transliteration": "",
            "score": 0.9,
            "semantic_score": 0.9,
            "lexical_score": 1.0,
        }]
    })()

    result = rag.build_context("What is artificial intelligence?")

    assert "QUESTION / INSTRUCTION:\nWhat is artificial intelligence?" in result["context"]
    assert result["sources"][0]["source"] == "PHASE_2_4"
