"""Hosted Gemini adapter used only as general-chat fallback behind Groq."""
from __future__ import annotations
import os
from typing import Any, AsyncIterator
from langchain_core.messages import AIMessage
from backend.config.logger import logger


def _message_parts(messages):
    system=[]
    contents=[]
    for message in messages or []:
        role=getattr(message,"type",None)
        content=getattr(message,"content",message if isinstance(message,str) else "")
        if not isinstance(content,str):
            if isinstance(content,list):
                content="\n".join(str(x.get("text","")) if isinstance(x,dict) else str(x) for x in content)
            else:
                content=str(content or "")
        if not content.strip():
            continue
        if role=="system":
            system.append(content)
        else:
            contents.append({"role":"model" if role=="ai" else "user","parts":[{"text":content}]})
    return "\n\n".join(system), contents


class GeminiFallbackLLM:
    """Async Google Gen AI SDK adapter returning LangChain AIMessage objects."""

    def __init__(self, model: str | None = None, client=None, api_key: str | None = None):
        from backend.config.settings import settings

        self.model = (
                model
                or settings.EDUCATION_GEMINI_MODEL
                or os.getenv("GEMINI_FALLBACK_MODEL")
                or "gemini-3.5-flash-lite"
        ).strip()

        api_key = (
                api_key
                or settings.EDUCATION_GEMINI_API_KEY
                or os.getenv("GEMINI_API_KEY")
                or os.getenv("GOOGLE_API_KEY")
        ).strip()

        if client is None:
            if not api_key:
                raise RuntimeError("Gemini API key is not configured.")

            from google import genai
            client = genai.Client(api_key=api_key)

        self.client = client
        self.async_client = getattr(client, "aio", client)
    def _request(self,messages):
        from google.genai import types
        system,contents=_message_parts(messages)
        if not contents:
            contents=[{"role":"user","parts":[{"text":"Continue."}]}]
        config=types.GenerateContentConfig(system_instruction=system or None)
        return contents,config

    async def ainvoke(self,messages):
        contents,config=self._request(messages)
        response=await self.async_client.models.generate_content(model=self.model,contents=contents,config=config)
        text=(getattr(response,"text",None) or "").strip()
        if not text:
            raise RuntimeError("Gemini fallback returned an empty response.")
        logger.info("General-chat request completed with Gemini fallback | model=%s",self.model)
        return AIMessage(content=text)

    async def astream(self,messages) -> AsyncIterator[Any]:
        contents,config=self._request(messages)
        stream=await self.async_client.models.generate_content_stream(model=self.model,contents=contents,config=config)
        yielded=False
        async for chunk in stream:
            text=(getattr(chunk,"text",None) or "")
            if text:
                yielded=True
                yield AIMessage(content=text)
        if not yielded:
            raise RuntimeError("Gemini fallback returned an empty stream.")
        logger.info("General-chat stream completed with Gemini fallback | model=%s",self.model)
