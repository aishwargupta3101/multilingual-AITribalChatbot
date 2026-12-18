"""Universal, zero-token intent analysis for Tribal AI.

This is a lightweight routing signal layer. It never calls an LLM, selects a
provider, executes a tool, or changes persistence. Existing application
services remain responsible for those actions.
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
    knowledge_domain: str | None = None
    task_kind: str = "general"
    requires_web_search: bool = False
    realtime_tool: str | None = None
    is_educational: bool = False
    def to_dict(self) -> dict[str, object]:
        return asdict(self)

_DOMAIN_RULES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("education", (
        "scholarship", "scholarships", "education", "school", "college",
        "student", "students", "study", "studies", "पढ़ाई", "छात्रवृत्ति",
        "शिक्षा", "स्कूल", "कॉलेज", "छात्र",
    )),
    ("government", (
        "scheme", "schemes", "government", "policy", "policies", "benefit",
        "benefits", "subsidy", "welfare", "government scheme", "योजना",
        "सरकार", "नीति", "लाभ", "सब्सिडी", "कल्याण",
    )),
    ("employment", (
        "job", "jobs", "employment", "career", "careers", "skill", "skills",
        "vacancy", "vacancies", "recruitment", "नौकरी", "रोजगार", "करियर",
        "कौशल", "भर्ती",
    )),
    ("daily_life", (
        "daily life", "health", "travel", "communication", "hospital", "doctor",
        "transport", "healthcare", "स्वास्थ्य", "यात्रा", "संचार", "अस्पताल",
        "डॉक्टर",
    )),
)

_WEB_CUES: Final[tuple[str, ...]] = (
    "search the web", "search online", "web search", "internet", "look up",
    "latest", "current", "currently", "recent", "today", "yesterday",
    "this week", "this month", "this year", "2025", "2026", "news",
    "source", "sources", "citation", "citations", "reference", "references",
    "official website", "official source", "link to", "links to",
    "detailed information", "in detail", "research", "latest update",
    "newly released", "updated information", "compare current",
)

_EDUCATION_CUES: Final[tuple[str, ...]] = (
    "explain", "what is", "what are", "how does", "how do", "difference between",
    "compare", "example of", "examples of", "teach me", "study", "exam",
    "practice question", "quiz me", "mcq", "summarize these notes",
    "summarise these notes", "step by step", "solve this", "define ",
    "meaning of", "advantages of", "disadvantages of", "importance of",
    "short notes", "revision", "समझाओ", "क्या है", "अंतर बताओ",
    "उदाहरण", "पढ़ाई", "परीक्षा",
)

_TRIBAL_CUES: Final[tuple[str, ...]] = (
    "tribal language", "tribal culture", "tai khamti", "gondi", "santali",
    "monpa", "tribal community", "local tradition", "जनजातीय भाषा",
    "आदिवासी भाषा", "जनजातीय संस्कृति",
)

_REALTIME_RULES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("weather", (
        "weather", "temperature", "forecast", "will it rain",
        "is it raining", "humidity", "मौसम", "तापमान",
    )),
    ("time", (
        "what time is it", "current time", "time right now", "local time",
        "अभी कितने बजे", "समय क्या है",
    )),
    ("date", (
        "what date is it", "today's date", "current date", "what day is it",
        "आज की तारीख", "आज कौन सा दिन",
    )),
)

_TASK_RULES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("coding", (
        "three sum", "two sum", "leetcode", "write code", "write a program",
        "code in", "program in", "debug", "stack trace", "compile error",
        "runtime error", "algorithm", "time complexity", "space complexity",
        "implement", "linked list", "binary search", "recursion", "कोड लिखो",
    )),
    ("math", (
        "calculate", "solve", "evaluate", "simplify", "equation",
        "differentiate", "integrate", "derivative", "integral", "probability",
        "percentage", "percent", "square root", "quadratic", "arithmetic",
        "multiply", "divide", "plus", "minus", "sum of", "गणना करो", "हल करो",
    )),
    ("research", (
        "deep research", "research", "literature review", "research paper",
        "compare studies", "evidence", "citations", "cite sources",
        "references", "latest findings",
    )),
    ("data_analysis", (
        "analyze this data", "analyse this data", "data analysis",
        "spreadsheet", "excel file", "csv file", "interpret this dataset",
        "trend analysis", "statistical analysis", "correlation", "regression",
    )),
    ("decision", (
        "help me decide", "which should i choose", "decision matrix",
        "evaluate these options", "pros and cons", "trade-off", "tradeoff",
        "recommend the best option",
    )),
)

def _normalize(message: str) -> str:
    value = unicodedata.normalize("NFKC", message or "").casefold()
    return re.sub(r"\s+", " ", value).strip()

def _matches(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


def classify_intent(message: str) -> IntentDecision:
    """Analyze a message with deterministic rules; safe to call on every turn."""
    text = _normalize(message)
    if not text:
        return IntentDecision("general", 0.0)

    realtime_tool = next(
        (tool for tool, phrases in _REALTIME_RULES if _matches(text, phrases)),
        None,
    )
    knowledge_domain = next(
        (domain for domain, phrases in _DOMAIN_RULES if _matches(text, phrases)),
        None,
    )
    task_kind = next(
        (kind for kind, phrases in _TASK_RULES if _matches(text, phrases)),
        "general",
    )
    is_educational = _matches(text, _EDUCATION_CUES)
    requires_web_search = _matches(text, _WEB_CUES)
    tribal = _matches(text, _TRIBAL_CUES)
    if realtime_tool:
        intent, confidence = f"realtime_{realtime_tool}", 0.98
    elif requires_web_search:
        intent, confidence = "web_research", 0.95
    elif tribal:
        intent, confidence = "tribal_knowledge", 0.94
    elif knowledge_domain:
        intent, confidence = f"{knowledge_domain}_knowledge", 0.92
    elif task_kind != "general":
        intent, confidence = task_kind, 0.93
    elif is_educational:
        intent, confidence = "education", 0.90
    else:
        intent, confidence = "general", 0.60

    return IntentDecision(
        intent=intent,
        confidence=confidence,
        knowledge_domain=knowledge_domain,
        task_kind=task_kind,
        requires_web_search=requires_web_search,
        realtime_tool=realtime_tool,
        is_educational=is_educational,
    )

def classify_intent_dict(message: str) -> dict[str, object]:
    return classify_intent(message).to_dict()
