from backend.database.connection import mongodb


class Collections:
    @property
    def users(self):
        return mongodb.database.users

    @property
    def sessions(self):
        return mongodb.database.sessions

    @property
    def chat_history(self):
        return mongodb.database.chat_history

    @property
    def documents(self):
        return mongodb.database.documents

    @property
    def logs(self):
        return mongodb.database.logs

    @property
    def user_memories(self):
        if mongodb.database is None:
            raise RuntimeError("MongoDB is not connected")
        return mongodb.database["user_memories"]

    @property
    def conversation_summaries(self):
        if mongodb.database is None:
            raise RuntimeError("MongoDB is not connected")
        return mongodb.database["conversation_summaries"]

    @property
    def website_builder_projects(self):
        if mongodb.database is None:
            raise RuntimeError("MongoDB is not connected")
        return mongodb.database["website_builder_projects"]


collections = Collections()
