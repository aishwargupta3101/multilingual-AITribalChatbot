from backend.tribal_languages.tribal_language_capability_registry import (
    CAPABILITY_KEYS, capability_is_ready, get_capability, get_language,
    languages_with_full_voice_and_chat_candidates, list_languages,
)

def test_registry_contains_existing_and_new_priority_languages():
    keys = {item["key"] for item in list_languages()}
    assert {"gondi", "santali", "tai_khamti", "monpa_tawang",
            "naga_tangkhul", "mishmi_idu", "ho", "mundari", "kurukh",
            "kui", "bhili", "kharia", "garo", "kokborok"} <= keys

def test_naga_and_mishmi_are_split_into_specific_languages():
    assert get_language("Tangkhul")["key"] == "naga_tangkhul"
    assert get_language("Idu Mishmi")["key"] == "mishmi_idu"
    assert "naga" not in {item["key"] for item in list_languages()}

def test_no_candidate_is_misreported_as_ready():
    for item in list_languages():
        for capability in CAPABILITY_KEYS:
            assert item["capabilities"][capability]["status"] != "ready"
            assert capability_is_ready(item["key"], capability) is False

def test_ho_is_stt_candidate_but_tts_not_assumed():
    assert get_capability("ho", "stt")["status"] == "candidate"
    assert get_capability("ho", "tts")["status"] == "research_required"

def test_northeast_speech_corpus_does_not_imply_tts_ready():
    for language in ("khasi", "mizo", "nagamese", "garo", "kokborok"):
        assert get_capability(language, "stt")["status"] == "candidate"
        assert get_capability(language, "tts")["status"] == "research_required"

def test_registry_returns_defensive_copies():
    item = get_language("gondi")
    item["capabilities"]["chat"]["status"] = "ready"
    assert get_capability("gondi", "chat")["status"] == "needs_validation"

def test_invalid_capability_rejected():
    try:
        get_capability("gondi", "asr")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid capability must be rejected")
