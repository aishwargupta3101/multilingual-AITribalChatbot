"""Safe memory operations. Persistent memories are saved only on explicit request."""
import re
from backend.repositories.memory_repository import memory_repository


class MemoryService:
    ALLOWED_CATEGORIES = {"general", "preference", "project", "learning", "workflow"}
    MAX_MEMORY_LENGTH = 500
    MAX_CONTEXT_CHARS = 2400

    @staticmethod
    def _user_key(user_id):
        if user_id is None or not str(user_id).strip():
            raise ValueError("A valid user_id is required for memory operations.")
        return str(user_id)

    async def remember(self, user_id: str, memory: str, category: str = "general"):
        user_id = self._user_key(user_id)
        value = re.sub(r"\s+", " ", str(memory or "")).strip()
        if not value or len(value) > self.MAX_MEMORY_LENGTH:
            raise ValueError(f"Memory must contain 1 to {self.MAX_MEMORY_LENGTH} characters.")
        category = str(category or "general").lower().strip()
        if category not in self.ALLOWED_CATEGORIES:
            raise ValueError(f"Category must be one of: {', '.join(sorted(self.ALLOWED_CATEGORIES))}.")
        return await memory_repository.save_memory(user_id, value, category)

    async def list_memories(self, user_id: str, limit: int = 30):
        return await memory_repository.get_memories(self._user_key(user_id), limit)

    async def forget(self, user_id: str, memory_id: str):
        return await memory_repository.delete_memory(self._user_key(user_id), str(memory_id))

    async def forget_all(self, user_id: str):
        return await memory_repository.delete_all_memories(self._user_key(user_id))

    async def save_summary(self, user_id: str, session_id: str, summary: str):
        user_id = self._user_key(user_id)
        summary = re.sub(r"\s+", " ", str(summary or "")).strip()
        if not session_id or not summary:
            raise ValueError("session_id and a non-empty summary are required.")
        await memory_repository.save_summary(user_id, session_id, summary[:4000])

    async def build_context(self, user_id: str, session_id: str = None):
        user_id = self._user_key(user_id)
        memories = await memory_repository.get_memories(user_id, limit=30)
        lines = ["USER-PROVIDED LONG-TERM MEMORY (use only when relevant; current instructions take priority):"]
        used = len(lines[0])
        for item in memories:
            memory = str(item.get("memory", "")).strip()
            if not memory:
                continue
            line = f"- [{item.get('category', 'general')}] {memory}"
            if used + len(line) + 1 > self.MAX_CONTEXT_CHARS:
                break
            lines.append(line)
            used += len(line) + 1
        if session_id:
            summary = await memory_repository.get_summary(user_id, session_id)
            if summary and used + len(summary) + 30 <= self.MAX_CONTEXT_CHARS:
                lines.extend(["CURRENT CONVERSATION SUMMARY:", summary])
        return "\n".join(lines) if len(lines) > 1 else ""


memory_service = MemoryService()
