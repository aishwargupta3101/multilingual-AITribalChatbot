from backend.translation.supported_languages import (
    SUPPORTED_LANGUAGES,
    GENERIC_TRANSLATION_LANGUAGES,
    EXPERIMENTAL_LANGUAGES,
    DEDICATED_PIPELINE_LANGUAGES,
)
from backend.translation.indictrans_service_lru_cache import IndicTransService
from backend.services.translation_service import TranslationService


def _canonical_indictrans_languages():
    # IndicTrans keeps three backward-compatible script aliases as map keys.
    # They intentionally are not separate entries in the central registry.
    aliases = {"manipuri_beng", "manipuri_bengali", "manipuri_mayek"}
    return frozenset(set(IndicTransService.LANGUAGE_CODES) - aliases)


def test_registry_and_indictrans_language_sets_are_aligned():
    assert GENERIC_TRANSLATION_LANGUAGES == _canonical_indictrans_languages()
    assert TranslationService.SUPPORTED_LANGUAGES == set(GENERIC_TRANSLATION_LANGUAGES)


def test_model_specific_codes_are_explicit_and_match_indictrans():
    for language in _canonical_indictrans_languages():
        assert SUPPORTED_LANGUAGES[language]["indictrans_code"] == (
            IndicTransService.LANGUAGE_CODES[language]
        )


def test_experimental_languages_are_not_generic_translation_languages():
    assert {"monpa", "naga", "mishmi"}.issubset(EXPERIMENTAL_LANGUAGES)
    assert not ({"monpa", "naga", "mishmi"} & GENERIC_TRANSLATION_LANGUAGES)
    assert "gondi" in EXPERIMENTAL_LANGUAGES
    assert "gondi" not in GENERIC_TRANSLATION_LANGUAGES


def test_tai_khamti_remains_on_dedicated_pipeline():
    assert "tai_khamti" in DEDICATED_PIPELINE_LANGUAGES
    assert "tai_khamti" not in GENERIC_TRANSLATION_LANGUAGES


def test_script_variant_aliases_normalize_to_supported_keys():
    assert TranslationService.normalize_language("kas-Deva") == "kashmiri_deva"
    assert TranslationService.normalize_language("kashmiri devanagari") == "kashmiri_deva"
    assert TranslationService.normalize_language("snd-Deva") == "sindhi_deva"
    assert TranslationService.normalize_language("sindhi devanagari") == "sindhi_deva"
    for alias, canonical in TranslationService.LANGUAGE_ALIASES.items():
        assert canonical in TranslationService.SUPPORTED_LANGUAGES, (alias, canonical)


def test_registry_keeps_existing_language_keys_and_nllb_code_field():
    required = {
        "english", "hindi", "manipuri", "manipuri_mtei", "tai_khamti",
        "monpa", "naga", "mishmi", "santali", "gondi",
    }
    assert required.issubset(SUPPORTED_LANGUAGES)
    assert SUPPORTED_LANGUAGES["manipuri"]["code"] == "mni_Beng"
    assert SUPPORTED_LANGUAGES["tai_khamti"]["code"] is None
