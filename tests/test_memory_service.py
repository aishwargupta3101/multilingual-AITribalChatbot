
import asyncio
import importlib
import sys
import types
import pytest

# Prevent MongoDB initialization during isolated unit tests.
if "backend.database.connection" not in sys.modules:
    connection_stub = types.ModuleType("backend.database.connection")
    connection_stub.mongodb = types.SimpleNamespace(database=None)
    sys.modules["backend.database.connection"] = connection_stub

memory_service_module = importlib.import_module(
    "backend.services.memory_service"
)

class FakeRepository:
    def __init__(self):
        self.saved = []
        self.memories = []
        self.summary = ""
        self.deleted = []

    async def save_memory(self, user_id, memory, category):
        self.saved.append((user_id, memory, category))
        return "memory-1"

    async def get_memories(self, user_id, limit=30):
        return self.memories[:limit]

    async def delete_memory(self, user_id, memory_id):
        self.deleted.append((user_id, memory_id))
        return 1

    async def delete_all_memories(self, user_id):
        self.deleted.append((user_id, "all"))
        return 2

    async def save_summary(self, user_id, session_id, summary):
        self.summary = summary

    async def get_summary(self, user_id, session_id):
        return self.summary

@pytest.fixture
def service(monkeypatch):
    fake = FakeRepository()
    monkeypatch.setitem(
        memory_service_module.__dict__,
        "memory_repository",
        fake
    )
    return memory_service_module.memory_service, fake
def test_remember_requires_explicit_valid_user_and_category(service):
    svc, fake = service
    result = asyncio.run(
        svc.remember("u1", "Prefers concise answers", "preference")
    )
    assert result == "memory-1"
    assert fake.saved == [("u1", "Prefers concise answers", "preference")]

    with pytest.raises(ValueError):
        asyncio.run(svc.remember("", "something"))

    with pytest.raises(ValueError):
        asyncio.run(svc.remember("u1", "something", "unknown"))

def test_memory_length_is_bounded(service):
    svc, _ = service
    with pytest.raises(ValueError):
        asyncio.run(svc.remember("u1", "x" * 501))

def test_memory_context_is_user_scoped_and_bounded(service):
    svc, fake = service
    fake.memories = [
        {"memory": "Works on Tribal AI", "category": "project"}
    ]
    context = asyncio.run(svc.build_context("u1", "s1"))
    assert "Works on Tribal AI" in context
    assert len(context) <= svc.MAX_CONTEXT_CHARS

def test_memory_delete_operations_are_account_scoped(service):
    svc, fake = service
    assert asyncio.run(svc.forget("u1", "m1")) == 1
    assert asyncio.run(svc.forget_all("u2")) == 2
    assert fake.deleted == [("u1", "m1"), ("u2", "all")]

def test_summary_validation_and_context_inclusion(service):
    svc, fake = service
    summary = "Earlier we discussed the project architecture."

    asyncio.run(svc.save_summary("u1", "s1", summary))
    fake.summary = summary

    context = asyncio.run(svc.build_context("u1", "s1"))
    assert "CURRENT CONVERSATION SUMMARY" in context
    assert "project architecture" in context

    with pytest.raises(ValueError):
        asyncio.run(svc.save_summary("u1", "s1", "  "))
