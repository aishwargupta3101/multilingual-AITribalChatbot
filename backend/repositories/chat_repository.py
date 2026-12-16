
"""MongoDB chat-history access with bounded recent-context retrieval."""

from datetime import datetime, timezone
from backend.database.collections import collections


class ChatRepository:

    async def save_message(
        self,
        session_id: str,
        role: str,
        message: str,
        language: str,
        user_id: str = None,
    ):
        """Save a chat message, optionally associating it with a user."""

        document = {
            "session_id": session_id,
            "role": role,
            "message": message,
            "language": language,
            "created_at": datetime.now(timezone.utc),
        }

        if user_id is not None:
            document["user_id"] = str(user_id)

        result = await collections.chat_history.insert_one(document)

        return str(result.inserted_id)

    async def get_chat_history(self, session_id: str):
        """Retrieve the complete history for a session."""

        cursor = (
            collections.chat_history
            .find({"session_id": session_id})
            .sort("created_at", 1)
        )

        history = await cursor.to_list(length=500)

        for message in history:
            message["_id"] = str(message["_id"])

        return history

    async def get_recent_message(
        self,
        session_id: str,
        user_id=None,
        limit: int = 16,
    ):
        """
        Retrieve recent messages in chronological order.

        Supports both calling conventions:
        get_recent_message(session_id, user_id)
        get_recent_message(session_id, limit)
        """

        # Backward compatibility with older positional limit calls.
        if isinstance(user_id, int) and not isinstance(user_id, bool):
            limit = user_id

        safe_limit = max(2, min(int(limit), 40))

        cursor = (
            collections.chat_history
            .find(
                {"session_id": session_id},
                {"session_id": 0},
            )
            .sort("created_at", -1)
            .limit(safe_limit)
        )

        messages = await cursor.to_list(length=safe_limit)

        # Restore chronological order.
        messages.reverse()

        for message in messages:
            message["_id"] = str(message["_id"])

        return messages

    async def get_recent_sessions(self, limit: int = 10):
        """Retrieve recent chat sessions."""

        safe_limit = max(1, min(int(limit), 100))

        pipeline = [
            {"$sort": {"created_at": -1}},
            {
                "$group": {
                    "_id": "$session_id",
                    "last_message": {"$first": "$message"},
                    "last_activity": {"$first": "$created_at"},
                    "language": {"$first": "$language"},
                    "messages": {
                        "$push": {
                            "role": "$role",
                            "message": "$message",
                            "language": "$language",
                            "created_at": "$created_at",
                        }
                    },
                }
            },
            {"$sort": {"last_activity": -1}},
            {"$limit": safe_limit},
        ]

        cursor = collections.chat_history.aggregate(pipeline)

        return await cursor.to_list(length=safe_limit)


chat_repository = ChatRepository()
