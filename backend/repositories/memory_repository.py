"""Account-scoped persistence for explicit long-term memories and summaries."""
from datetime import datetime, timezone
from uuid import uuid4
from backend.database.collections import collections


class MemoryRepository:
    async def save_memory(self, user_id: str, memory: str, category: str = "general", memory_id: str = None):
        now = datetime.now(timezone.utc)
        memory_id = str(memory_id or uuid4().hex)
        query = {"user_id": str(user_id), "memory_id": memory_id}
        update = {"$set": {"memory": memory.strip(), "category": category, "updated_at": now, "active": True}, "$setOnInsert": {"created_at": now}}
        await collections.user_memories.update_one(query, update, upsert=True)
        return memory_id

    async def get_memories(self, user_id: str, limit: int = 30):
        safe_limit = max(1, min(int(limit), 100))
        cursor = collections.user_memories.find({"user_id": str(user_id), "active": True}).sort("updated_at", -1).limit(safe_limit)
        items = await cursor.to_list(length=safe_limit)
        for item in items:
            item["_id"] = str(item["_id"])
        return items

    async def delete_memory(self, user_id: str, memory_id: str):
        result = await collections.user_memories.delete_one({"user_id": str(user_id), "memory_id": memory_id})
        return result.deleted_count

    async def delete_all_memories(self, user_id: str):
        result = await collections.user_memories.delete_many({"user_id": str(user_id)})
        return result.deleted_count

    async def save_summary(self, user_id: str, session_id: str, summary: str):
        now = datetime.now(timezone.utc)
        await collections.conversation_summaries.update_one(
            {"user_id": str(user_id), "session_id": session_id},
            {"$set": {"summary": summary.strip(), "updated_at": now}, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )

    async def get_summary(self, user_id: str, session_id: str):
        item = await collections.conversation_summaries.find_one({"user_id": str(user_id), "session_id": session_id})
        return item.get("summary", "") if item else ""

    async def delete_session_summary(self, user_id: str, session_id: str):
        result = await collections.conversation_summaries.delete_one({"user_id": str(user_id), "session_id": session_id})
        return result.deleted_count


memory_repository = MemoryRepository()
