"""Provider-agnostic, zero-token intent classification for Tribal AI.

This module only classifies a request. It does not call an LLM, choose credentials,
execute tools, mutate chat history, or replace the existing provider router.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class IntentDecision:
    intent: str
    confidence: float
    matched_rule: str
    requires_retrieval: bool = False
    requires_web: bool = False
    requires_tool: bool = False
    response_mode: str = "conversational"

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


# Phrase rules are intentionally deterministic: no API calls and no token usage.
_RULES: Final[tuple[tuple[str, tuple[str, ...], float, bool, bool, bool, str], ...]] = (
    ("web_search", (
        "search the web", "search online", "look up", "latest news", "current price",
        "today's", "today", "right now", "find sources", "वेब पर खोज", "ताज़ा खबर",
        "आज की खबर", "अभी का",
    ), 0.96, False, True, True, "research"),
    ("translation", (
        "translate", "translation", "convert into hindi", "convert to english",
        "अनुवाद", "अनुवाद करो", "हिंदी में बदलो", "अंग्रेज़ी में बदलो",
    ), 0.97, False, False, False, "translation"),
    ("summarization", (
        "summarize", "summary", "give me a summary", "key points", "संक्षेप में",
        "सारांश", "मुख्य बिंदु",
    ), 0.95, False, False, False, "summary"),
    ("coding", (
        "write code", "debug", "fix this code", "programming", "leetcode",
        "time complexity", "stack trace", "compile error", "python code",
        "java code", "c++ code", "javascript code", "sql query", "कोड लिखो",
        "प्रोग्राम बनाओ", "बग ठीक",
    ), 0.95, False, False, True, "technical"),
    ("math", (
        "calculate", "solve this equation", "differentiate", "integrate",
        "probability", "percentage", "square root", "simplify", "गणना करो",
        "हल करो", "गणित", "प्रतिशत",
    ), 0.93, False, False, False, "step_by_step"),
    ("education", (
        "explain this chapter", "teach me", "make a quiz", "create a quiz",
        "flashcards", "lesson plan", "jee", "neet", "class 12", "class 10",
        "homework", "समझाओ", "पढ़ाओ", "प्रश्नोत्तरी", "अध्याय",
    ), 0.93, True, False, False, "educational"),
    ("tribal_knowledge", (
        "tribal language", "tribal culture", "tai khamti", "tai khamti",
        "gondi", "santali", "monpa", "tribal community", "local tradition",
        "जनजातीय भाषा", "आदिवासी भाषा", "जनजातीय संस्कृति",
    ), 0.94, True, False, False, "knowledge_grounded"),
    ("data_analysis", (
        "analyze this data", "data analysis", "analyze the spreadsheet",
        "excel file", "csv file", "make a chart", "create a graph",
        "डेटा का विश्लेषण", "आंकड़ों का विश्लेषण",
    ), 0.93, False, False, True, "analytical"),
    ("voice_audio", (
        "transcribe this audio", "speech to text", "text to speech",
        "read this aloud", "generate audio", "voice message", "आवाज़ में",
        "बोलकर बताओ", "ऑडियो लिखो",
    ), 0.92, False, False, True, "audio"),
    ("website_builder", (
        "build a website", "create a website", "make a website",
        "website builder", "build an app", "create an application",
        "वेबसाइट बनाओ", "ऐप बनाओ",
    ), 0.94, False, False, True, "project_creation"),
    ("image_generation", (
        "generate an image", "create an image", "draw an image",
        "make a logo", "design a poster", "चित्र बनाओ", "तस्वीर बनाओ",
    ), 0.94, False, False, True, "image"),
)

# Only treat mathematical notation as math when it resembles a standalone
# arithmetic request; avoid classifying ordinary dates, IDs or version strings.
_MATH_EXPRESSION: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:what is\s+|calculate\s+)?"
    r"-?\d+(?:\.\d+)?\s*[+\-*/%]\s*-?\d+(?:\.\d+)?\s*[?=]?\s*$",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "").casefold()
    return re.sub(r"\s+", " ", value).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    # English/Latin phrases use word boundaries; Indic phrases use substring
    # matching because whitespace-delimited tokenization is not always reliable.
    if phrase and phrase[0].isascii() and phrase[-1].isascii():
        return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text) is not None
    return phrase in text


def classify_intent(message: str) -> IntentDecision:
    """Return a deterministic intent decision without contacting any provider."""
    text = _normalize(message)
    if not text:
        return IntentDecision("general", 0.0, "empty_input")

    if _MATH_EXPRESSION.fullmatch(text):
        return IntentDecision("math", 0.98, "standalone_arithmetic", response_mode="step_by_step")

    for intent, phrases, confidence, retrieval, web, tool, mode in _RULES:
        for phrase in phrases:
            if _contains_phrase(text, phrase):
                return IntentDecision(
                    intent=intent,
                    confidence=confidence,
                    matched_rule=f"{intent}:{phrase}",
                    requires_retrieval=retrieval,
                    requires_web=web,
                    requires_tool=tool,
                    response_mode=mode,
                )

    return IntentDecision("general", 0.60, "default_general")


def classify_intent_dict(message: str) -> dict[str, object]:
    """Convenience adapter for existing code expecting a plain dictionary."""
    return classify_intent(message).to_dict()
