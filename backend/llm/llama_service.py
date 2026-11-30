from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from backend.llm.prompt import SYSTEM_PROMPT
from backend.config.logger import logger
from backend.config.settings import settings
from backend.llm.runpod_client import RunPodLLM

MAX_HISTORY_MESSAGES = 8
MAX_RAG_CONTEXT_CHARS = 3000

# Initialize providers lazily/safely so a missing optional Groq key does not
# prevent the FastAPI application from starting.
runpod_llm = RunPodLLM()
try:
    from backend.llm.groq_client import GroqLLM
    groq_llm = GroqLLM() if settings.GROQ_API_KEY.strip() else None
except Exception:
    logger.exception("Groq client could not be initialized; RunPod remains available.")
    groq_llm = None


class LlamaService:
    def _build_messages(self, conversation, rag_context=None, system_prompt=None):
        combined_system_prompt = SYSTEM_PROMPT.rstrip()
        if system_prompt and str(system_prompt).strip():
            combined_system_prompt += "\n\n" + str(system_prompt).strip()
        messages = [SystemMessage(content=combined_system_prompt)]

        if rag_context and rag_context.strip():
            rag_context = rag_context.strip()[:MAX_RAG_CONTEXT_CHARS]
            rag_message = (
                "Use the following retrieved knowledge when relevant.\n"
                "Do not invent information that is not present in the knowledge.\n\n"
                "RETRIEVED KNOWLEDGE:\n"
                f"{rag_context}\nEND OF RETRIEVED KNOWLEDGE."
            )
            messages.append(SystemMessage(content=rag_message))

        for item in conversation[-MAX_HISTORY_MESSAGES:]:
            role = item.get("role")
            content = item.get("content", "")
            if not isinstance(content, str):
                content = str(content)
            content = content.strip()
            if not content:
                continue
            if role == "assistant" and content.lower().startswith("ai error"):
                logger.warning("Skipping failed assistant response from history.")
                continue
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))

        logger.info(
            "LLM prompt prepared | messages=%s | chars=%s | RAG chars=%s",
            len(messages),
            sum(len(str(message.content)) for message in messages),
            len(rag_context) if rag_context else 0,
        )
        return messages

    async def _invoke_with_fallback(self, messages):
        if runpod_llm.configured:
            try:
                return await runpod_llm.ainvoke(messages)
            except Exception:
                logger.exception("RunPod LLM failed; attempting Groq fallback.")
        if groq_llm is not None:
            return await groq_llm.ainvoke(messages)
        raise RuntimeError(
            "No LLM provider succeeded. Check RUNPOD_ENDPOINT_ID/RUNPOD_API_KEY "
            "and configure GROQ_API_KEY for fallback."
        )

    async def generate_response(self, conversation, rag_context=None, system_prompt=None):
        messages = self._build_messages(conversation, rag_context, system_prompt)
        try:
            response = await self._invoke_with_fallback(messages)
            if not response.content:
                raise ValueError("LLM returned an empty response.")
            return response.content
        except Exception:
            logger.exception("LLM generation failed.")
            raise

    async def stream_response(self, conversation, rag_context=None, system_prompt=None):
        messages = self._build_messages(conversation, rag_context, system_prompt)
        # RunPod's current Queue endpoint returns a completed job, so its
        # compatibility stream is buffered. Groq retains real token streaming
        # when RunPod is not configured or fails before yielding any content.
        if runpod_llm.configured:
            try:
                response = await runpod_llm.ainvoke(messages)
                if response.content:
                    yield response.content
                return
            except Exception:
                logger.exception("RunPod streaming-compatible request failed; falling back to Groq.")
        if groq_llm is not None:
            async for chunk in groq_llm.astream(messages):
                if chunk.content:
                    yield chunk.content
            return
        raise RuntimeError("No LLM provider available for streaming.")

llama_service = LlamaService()
