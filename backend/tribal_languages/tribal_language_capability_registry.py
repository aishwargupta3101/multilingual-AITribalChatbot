"""Evidence-aware capability registry for tribal-language development.

This registry is an inventory and planning source, not an inference engine.
A capability is production-ready only after local integration, licensing checks,
and language-specific evaluation have been completed.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

READY_STATES = {"ready"}
CAPABILITY_KEYS = {"chat", "stt", "tts", "translation", "rag"}
VALID_STATUSES = {
    "planned", "research_required", "candidate", "experimental",
    "needs_validation", "ready", "temporarily_unavailable",
}

def _cap(status: str, *, dataset: str | None = None, model: str | None = None,
         notes: str = "", source: str | None = None, license_status: str = "unverified") -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid capability status: {status}")
    return {
        "status": status,
        "dataset": dataset,
        "model": model,
        "license_status": license_status,
        "source": source,
        "notes": notes,
    }

_LANGUAGES: dict[str, dict[str, Any]] = {
    "gondi": {
        "display_name": "Gondi", "iso_639_3": "gon",
        "varieties": ["Adilabad Gondi (wsg)", "other varieties require separate review"],
        "scripts": ["Devanagari", "Gunjala Gondi", "Telugu (regional use)"],
        "sources": ["project_dataset:gondi-train.csv", "AdiBhashaa", "AdiVaani"],
        "capabilities": {
            "chat": _cap("needs_validation", dataset="gondi-train.csv", notes="Dataset is present locally; chatbot grounding and answer quality need tests."),
            "stt": _cap("candidate", dataset="local MMS-related assets; exact audio/transcript inventory pending", model="facebook/mms-1b-all", license_status="noncommercial_candidate", notes="Experimental; verify exact Gondi variety and model adapter."),
            "tts": _cap("candidate", dataset="local MMS-related assets; exact paired-data inventory pending", model="facebook/mms-tts-wsg", license_status="noncommercial_candidate", notes="Adilabad Gondi candidate only; verify voice quality and rights."),
            "translation": _cap("needs_validation", dataset="gondi-train.csv", notes="Validate direction, dialect, and human reference translations."),
            "rag": _cap("planned", notes="Build a source-attributed Gondi knowledge collection after corpus cleaning and rights review."),
        },
    },
    "santali": {
        "display_name": "Santali", "iso_639_3": "sat",
        "varieties": ["Ol Chiki corpus/script; other script use requires explicit metadata"],
        "scripts": ["Ol Chiki", "Devanagari", "Bengali", "Odia"],
        "sources": ["local Santali modules", "AdiBhashaa", "AdiVaani", "AI4Bharat"],
        "capabilities": {
            "chat": _cap("needs_validation", dataset="Santali resources and local modules; exact chatbot corpus inventory pending", notes="Dedicated routes exist; verify the chatbot consumes vetted Santali content."),
            "stt": _cap("needs_validation", dataset="speech module/model assets require local runtime check", model="ai4bharat/indic-conformer-600m-multilingual", license_status="candidate_access_gated", notes="Model card lists Santali; access, Ol Chiki compatibility and local route must be tested."),
            "tts": _cap("needs_validation", dataset="local Piper/VITS integration; exact voice corpus provenance pending", model="ai4bharat/indic-parler-tts", license_status="candidate_access_gated", notes="Existing TTS route and external candidate must be tested separately."),
            "translation": _cap("needs_validation", dataset="AdiBhashaa/local translation resources", model="AI4Bharat IndicTrans2", license_status="dataset_license_review_required", notes="Validate Ol Chiki tokens, direction and corpus licence."),
            "rag": _cap("planned", notes="Build educational RAG from verified Santali primers and academic material."),
        },
    },
    "tai_khamti": {
        "display_name": "Tai Khamti", "iso_639_3": "kht",
        "varieties": ["India Tai Khamti; Myanmar varieties must remain separate"],
        "scripts": ["Tai Khamti script conventions require community review"],
        "sources": ["local:TAI_KHAMTI_500.json", "local:tribal_knowledge_phase2_4.json"],
        "capabilities": {
            "chat": _cap("needs_validation", dataset="TAI_KHAMTI_500.json; tribal_knowledge_phase2_4.json", notes="Dedicated RAG path is connected; test actual retrieval-grounded chat."),
            "stt": _cap("research_required", notes="No validated India Tai Khamti speech corpus/model established in this archive."),
            "tts": _cap("research_required", notes="No validated India Tai Khamti voice corpus/model established in this archive."),
            "translation": _cap("research_required", notes="Do not infer translation from RAG records."),
            "rag": _cap("needs_validation", dataset="550 source records plus FAISS index", notes="Lazy-loaded retriever exists; run retrieval and source-faithfulness tests."),
        },
    },
    "monpa_tawang": {
        "display_name": "Tawang Monpa", "iso_639_3": "twm",
        "varieties": ["Tawang Monpa"],
        "scripts": ["community-confirmed script required"],
        "sources": ["existing Monpa configuration; no dedicated dataset confirmed in archive"],
        "capabilities": {k: _cap("research_required", notes="No language-specific dataset/model integration verified in the uploaded archive.") for k in ("chat","stt","tts","translation","rag")},
    },
    "monpa_kalaktang": {
        "display_name": "Kalaktang Monpa", "iso_639_3": "kkf",
        "varieties": ["Kalaktang Monpa"],
        "scripts": ["community-confirmed script required"],
        "sources": ["existing Monpa configuration; no dedicated dataset confirmed in archive"],
        "capabilities": {k: _cap("research_required", notes="Keep separate from Tawang Monpa; no language-specific dataset/model integration verified.") for k in ("chat","stt","tts","translation","rag")},
    },
    "naga_tangkhul": {
        "display_name": "Tangkhul", "iso_639_3": "nmf",
        "varieties": ["specific Tangkhul variety to be selected with community"],
        "scripts": ["Latin"],
        "sources": ["AdiVaani; community collection required"],
        "capabilities": {
            "chat": _cap("research_required", notes="AdiVaani lists Tangkhul as coming/under development; no local corpus confirmed."),
            "stt": _cap("research_required", notes="Speech data and model access need confirmation."),
            "tts": _cap("research_required", notes="No validated voice dataset/model confirmed."),
            "translation": _cap("research_required", notes="No local translation corpus confirmed."),
            "rag": _cap("research_required", notes="Collect community-approved educational material first."),
        },
    },
    "naga_ao": {
        "display_name": "Ao", "iso_639_3": "njo",
        "varieties": ["Ao variety must be specified"],
        "scripts": ["Latin"],
        "sources": ["AdiVaani community catalogue; university/community documentation"],
        "capabilities": {k: _cap("research_required", notes="No verified Ao-specific dataset or runtime capability confirmed in the uploaded archive.") for k in ("chat","stt","tts","translation","rag")},
    },
    "mishmi_idu": {
        "display_name": "Idu Mishmi", "iso_639_3": "clk",
        "varieties": ["Idu Mishmi"],
        "scripts": ["community-confirmed orthography required"],
        "sources": ["linguistic documentation and community collection required"],
        "capabilities": {k: _cap("research_required", notes="No verified Idu-specific dataset or runtime capability confirmed in the uploaded archive.") for k in ("chat","stt","tts","translation","rag")},
    },
    "mishmi_digaru": {
        "display_name": "Digaru Mishmi", "iso_639_3": "mhu",
        "varieties": ["Digaru Mishmi"],
        "scripts": ["community-confirmed orthography required"],
        "sources": ["linguistic documentation and community collection required"],
        "capabilities": {k: _cap("research_required", notes="No verified Digaru-specific dataset or runtime capability confirmed in the uploaded archive.") for k in ("chat","stt","tts","translation","rag")},
    },
    "mishmi_miju": {
        "display_name": "Miju Mishmi", "iso_639_3": "mxj",
        "varieties": ["Miju Mishmi"],
        "scripts": ["community-confirmed orthography required"],
        "sources": ["linguistic documentation and community collection required"],
        "capabilities": {k: _cap("research_required", notes="No verified Miju-specific dataset or runtime capability confirmed in the uploaded archive.") for k in ("chat","stt","tts","translation","rag")},
    },
    "ho": {
        "display_name": "Ho", "iso_639_3": "hoc",
        "varieties": ["community variety and script must be confirmed"],
        "scripts": ["Warang Citi", "Devanagari (where used; verify)"],
        "sources": ["Project BoLI Ho ASR dataset"],
        "capabilities": {
            "chat": _cap("candidate", dataset="Project BoLI Ho transcription dataset", license_status="CC-BY-NC-SA-4.0", notes="Text/transcription resource exists; commercial use is not permitted under the listed licence."),
            "stt": _cap("candidate", dataset="Project BoLI Ho audio-text corpus", license_status="CC-BY-NC-SA-4.0", notes="ASR-labelled audio dataset exists; inspect access gate, size, split and script before integration."),
            "tts": _cap("research_required", notes="ASR audio-text data is not automatically a validated TTS corpus; speaker consent and audio suitability need review."),
            "translation": _cap("research_required", notes="Parallel Hindi/English pairs need separate confirmation."),
            "rag": _cap("planned", notes="Create only after educational corpus acquisition and rights review."),
        },
    },
    "mundari": {
        "display_name": "Mundari", "iso_639_3": "unr",
        "varieties": ["community variety and script to be recorded per source"],
        "scripts": ["Devanagari", "Tolong Siki (community use)"],
        "sources": ["AdiVaani", "AdiBhashaa", "Karya TTS corpus"],
        "capabilities": {
            "chat": _cap("candidate", dataset="AdiVaani/AdiBhashaa resources", license_status="dataset_license_review_required", notes="Text resources are reported; exact downloadable corpus and rights must be checked."),
            "stt": _cap("research_required", notes="No verified Mundari ASR-labelled audio corpus confirmed in this archive."),
            "tts": _cap("candidate", dataset="Karya Mundari TTS corpus", license_status="noncommercial_or_sharealike_review_required", notes="Verify current terms and consent; do not use commercially without permission."),
            "translation": _cap("candidate", dataset="AdiBhashaa Hindi-Mundari parallel corpus", license_status="CC-BY-NC-SA-4.0", notes="Non-commercial/share-alike constraints require legal review."),
            "rag": _cap("planned", notes="Build educational RAG from verified primers and lessons."),
        },
    },
    "kurukh": {
        "display_name": "Kurukh", "iso_639_3": "kru",
        "varieties": ["community variety to be specified"],
        "scripts": ["Devanagari", "Tolong Siki"],
        "sources": ["Project BoLI Kurukh resources; AdiVaani"],
        "capabilities": {k: _cap("research_required", notes="Verify corpus availability, access, licensing and modality before integration.") for k in ("chat","stt","tts","translation","rag")},
    },
    "kui": {
        "display_name": "Kui", "iso_639_3": "kxu",
        "varieties": ["community variety to be specified"],
        "scripts": ["Odia"],
        "sources": ["AdiVaani"],
        "capabilities": {k: _cap("candidate" if k in {"chat","translation"} else "research_required", dataset="AdiVaani language resources" if k in {"chat","translation"} else None, notes="Official portal reports text translation/dictionary resources; speech capability is not yet established.") for k in ("chat","stt","tts","translation","rag")},
    },
    "bhili": {
        "display_name": "Bhili", "iso_639_3": "bhb",
        "varieties": ["regional varieties must be recorded"],
        "scripts": ["Devanagari"],
        "sources": ["AdiBhashaa", "AdiVaani"],
        "capabilities": {k: _cap("candidate" if k in {"chat","translation"} else "research_required", dataset="AdiBhashaa/AdiVaani text resources" if k in {"chat","translation"} else None, license_status="CC-BY-NC-SA-4.0_or_source_specific" if k in {"chat","translation"} else "unverified", notes="Text corpus/resource lead; do not infer STT/TTS availability from translation support.") for k in ("chat","stt","tts","translation","rag")},
    },
    "kharia": {
        "display_name": "Kharia", "iso_639_3": "khr",
        "varieties": ["variety and orthography require community confirmation"],
        "scripts": ["verify with community"],
        "sources": ["TRIs, CIIL, universities and community documentation"],
        "capabilities": {k: _cap("research_required", notes="No verified dataset in the uploaded archive.") for k in ("chat","stt","tts","translation","rag")},
    },
    "garo": {
        "display_name": "Garo (A'chik)", "iso_639_3": "grt",
        "varieties": ["A'chik varieties to be recorded"],
        "scripts": ["Latin", "Devanagari (AdiVaani resource listing)"],
        "sources": ["AdiVaani", "Northeast India Voices audio-text corpus"],
        "capabilities": {
            "chat": _cap("candidate", dataset="AdiVaani text corpus/resources", notes="Official corpus listing; obtain actual files and verify licence."),
            "stt": _cap("candidate", dataset="Northeast India Voices (1,612 utterances)", license_status="CC-BY-4.0", notes="ASR-labelled audio-text resource; validate dialect and recording quality."),
            "tts": _cap("research_required", dataset="Northeast India Voices audio-text corpus", license_status="CC-BY-4.0", notes="ASR corpus is not automatically TTS-ready; speaker balance and consent scope must be checked."),
            "translation": _cap("candidate", dataset="AdiVaani text corpus/resources", notes="Verify exact language variety and pair-level references."),
            "rag": _cap("planned", notes="Requires verified educational sources."),
        },
    },
    "kokborok": {
        "display_name": "Kokborok", "iso_639_3": "trp",
        "varieties": ["community variety to be specified"],
        "scripts": ["Bengali", "Latin"],
        "sources": ["AdiVaani", "Northeast India Voices audio-text corpus"],
        "capabilities": {
            "chat": _cap("candidate", dataset="AdiVaani text corpus/resources", notes="Obtain actual educational resources and verify licence."),
            "stt": _cap("candidate", dataset="Northeast India Voices (3,278 utterances)", license_status="CC-BY-4.0", notes="ASR-labelled audio-text resource; verify variety and orthography."),
            "tts": _cap("research_required", dataset="Northeast India Voices audio-text corpus", license_status="CC-BY-4.0", notes="TTS suitability and speaker consent require separate review."),
            "translation": _cap("candidate", dataset="AdiVaani text corpus/resources", notes="Verify exact script and translation directions."),
            "rag": _cap("planned", notes="Requires verified educational sources."),
        },
    },
    "betta_kuruba": {
        "display_name": "Betta Kuruba", "iso_639_3": "xub",
        "varieties": ["community variety to be specified"],
        "scripts": ["Kannada"],
        "sources": ["AdiVaani"],
        "capabilities": {k: _cap("candidate" if k in {"chat","translation"} else "research_required", dataset="AdiVaani text resources" if k in {"chat","translation"} else None, notes="Text resource listed; STT/TTS corpora not established.") for k in ("chat","stt","tts","translation","rag")},
    },
    "koya": {
        "display_name": "Koya", "iso_639_3": "kff",
        "varieties": ["community variety to be specified"],
        "scripts": ["Telugu"],
        "sources": ["AdiVaani"],
        "capabilities": {k: _cap("candidate" if k in {"chat","translation"} else "research_required", dataset="AdiVaani text resources" if k in {"chat","translation"} else None, notes="Official portal reports text translation resources; it currently lists speech as coming, not live.") for k in ("chat","stt","tts","translation","rag")},
    },
    "katkari": {
        "display_name": "Katkari", "iso_639_3": "kfu",
        "varieties": ["community variety to be specified"],
        "scripts": ["Devanagari"],
        "sources": ["AdiVaani"],
        "capabilities": {k: _cap("candidate" if k in {"chat","translation"} else "research_required", dataset="AdiVaani text resources" if k in {"chat","translation"} else None, notes="Corpus listing is a lead; speech dataset not established.") for k in ("chat","stt","tts","translation","rag")},
    },
    "chodri": {
        "display_name": "Chodri", "iso_639_3": "cdi",
        "varieties": ["community variety to be specified"],
        "scripts": ["Gujarati"],
        "sources": ["AdiVaani"],
        "capabilities": {k: _cap("research_required", notes="AdiVaani lists language; TRI corpus and speech-data availability are pending.") for k in ("chat","stt","tts","translation","rag")},
    },
    "thadou_kuki": {
        "display_name": "Thadou Kuki", "iso_639_3": "tcz",
        "varieties": ["community variety to be specified"],
        "scripts": ["Latin"],
        "sources": ["AdiVaani"],
        "capabilities": {k: _cap("research_required", notes="AdiVaani lists language; corpus availability is awaiting TRI data.") for k in ("chat","stt","tts","translation","rag")},
    },
    "khasi": {
        "display_name": "Khasi", "iso_639_3": "kha",
        "varieties": ["community variety to be specified"],
        "scripts": ["Latin"],
        "sources": ["Northeast India Voices"],
        "capabilities": {
            "chat": _cap("research_required", notes="Speech corpus alone does not provide a vetted educational knowledge base."),
            "stt": _cap("candidate", dataset="Northeast India Voices (14,974 utterances)", license_status="CC-BY-4.0", notes="ASR-labelled audio-text corpus; validate dialect and transcripts."),
            "tts": _cap("research_required", dataset="Northeast India Voices audio-text corpus", license_status="CC-BY-4.0", notes="TTS suitability needs separate speaker/audio review."),
            "translation": _cap("research_required", notes="No validated translation corpus confirmed in this audit."),
            "rag": _cap("planned", notes="Requires educational corpus and community review."),
        },
    },
    "mizo": {
        "display_name": "Mizo", "iso_639_3": "lus",
        "varieties": ["community variety to be specified"],
        "scripts": ["Latin"],
        "sources": ["Northeast India Voices"],
        "capabilities": {
            "chat": _cap("research_required", notes="Speech corpus alone does not provide a vetted educational knowledge base."),
            "stt": _cap("candidate", dataset="Northeast India Voices (7,250 utterances)", license_status="CC-BY-4.0", notes="ASR-labelled audio-text corpus; validate dialect and transcripts."),
            "tts": _cap("research_required", dataset="Northeast India Voices audio-text corpus", license_status="CC-BY-4.0", notes="TTS suitability needs separate speaker/audio review."),
            "translation": _cap("research_required", notes="No validated translation corpus confirmed in this audit."),
            "rag": _cap("planned", notes="Requires educational corpus and community review."),
        },
    },
    "nagamese": {
        "display_name": "Nagamese", "iso_639_3": "nag",
        "varieties": ["community variety to be specified"],
        "scripts": ["Latin"],
        "sources": ["Northeast India Voices"],
        "capabilities": {
            "chat": _cap("research_required", notes="Speech corpus alone does not provide a vetted educational knowledge base."),
            "stt": _cap("candidate", dataset="Northeast India Voices (7,386 utterances)", license_status="CC-BY-4.0", notes="Nagamese is a contact language/creole; keep separate from Naga language varieties."),
            "tts": _cap("research_required", dataset="Northeast India Voices audio-text corpus", license_status="CC-BY-4.0", notes="TTS suitability needs separate speaker/audio review."),
            "translation": _cap("research_required", notes="No validated translation corpus confirmed in this audit."),
            "rag": _cap("planned", notes="Requires educational corpus and community review."),
        },
    },
}

def list_languages() -> list[dict[str, Any]]:
    """Return defensive copies of all tracked tribal-language records."""
    return [{"key": key, **deepcopy(value)} for key, value in sorted(_LANGUAGES.items())]

def get_language(language_key: str) -> dict[str, Any]:
    """Get a language by canonical key, display name, or ISO 639-3 code."""
    if not isinstance(language_key, str) or not language_key.strip():
        raise ValueError("language_key must be a non-empty string")
    needle = language_key.strip().lower().replace("-", "_").replace(" ", "_")
    for key, item in _LANGUAGES.items():
        aliases = {key, item["display_name"].lower().replace(" ", "_"), str(item.get("iso_639_3") or "").strip()}
        if needle in aliases:
            return {"key": key, **deepcopy(item)}
    raise ValueError(f"Unknown tribal language: {language_key}")

def get_capability(language_key: str, capability: str) -> dict[str, Any]:
    capability = capability.strip().lower()
    if capability not in CAPABILITY_KEYS:
        raise ValueError(f"capability must be one of: {', '.join(sorted(CAPABILITY_KEYS))}")
    return deepcopy(get_language(language_key)["capabilities"][capability])

def capability_is_ready(language_key: str, capability: str) -> bool:
    """Only an explicitly validated ready state is considered production-ready."""
    return get_capability(language_key, capability)["status"] in READY_STATES

def languages_with_capability_candidates(capability: str) -> list[str]:
    """List candidates without claiming they are production-ready."""
    capability = capability.strip().lower()
    if capability not in CAPABILITY_KEYS:
        raise ValueError(f"Unknown capability: {capability}")
    return [key for key, item in _LANGUAGES.items()
            if item["capabilities"][capability]["status"] in {"candidate", "experimental", "needs_validation"}]

def languages_with_full_voice_and_chat_candidates() -> list[str]:
    """Languages with at least candidate-level STT, TTS and chat (not necessarily ready)."""
    required = ("chat", "stt", "tts")
    return [key for key, item in _LANGUAGES.items()
            if all(item["capabilities"][cap]["status"] in {"candidate", "experimental", "needs_validation"}
                   for cap in required)]
