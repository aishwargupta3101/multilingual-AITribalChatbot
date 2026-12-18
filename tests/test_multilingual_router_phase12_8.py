import unittest

from backend.translation.multilingual_router import MultilingualRouter


REGISTRY = {
    "english": {"translation_status": "supported"},
    "hindi": {"translation_status": "supported"},
    "tai_khamti": {"translation_status": "dedicated_rag"},
    "monpa": {"translation_status": "experimental"},
}


class MultilingualRouterTests(unittest.TestCase):
    def setUp(self):
        self.router = MultilingualRouter(
            registry=REGISTRY,
            detector=lambda text: "hindi" if "नमस्ते" in text else "english",
        )

    def test_explicit_supported_language_is_preserved(self):
        route = self.router.resolve("hello", "hindi")
        self.assertEqual(route.language, "hindi")
        self.assertEqual(route.pipeline, "generic_translation")
        self.assertTrue(route.should_translate_input)
        self.assertTrue(route.should_translate_output)
        self.assertEqual(route.reason, "user_selected")

    def test_tai_khamti_uses_dedicated_pipeline(self):
        route = self.router.resolve("hello", "tai_khamti")
        self.assertEqual(route.pipeline, "dedicated_rag")
        self.assertFalse(route.should_translate_input)
        self.assertFalse(route.should_translate_output)

    def test_experimental_language_is_not_misrepresented_as_generic_translation(self):
        route = self.router.resolve("hello", "monpa")
        self.assertEqual(route.pipeline, "experimental_language")
        self.assertEqual(route.translation_status, "experimental")
        self.assertFalse(route.should_translate_output)

    def test_auto_mode_uses_detector(self):
        route = self.router.resolve("नमस्ते", "auto")
        self.assertEqual(route.language, "hindi")
        self.assertEqual(route.detected_language, "hindi")
        self.assertEqual(route.reason, "automatic_detection")

    def test_unsupported_selection_falls_back_safely(self):
        route = self.router.resolve("hello", "made_up_language")
        self.assertEqual(route.language, "english")
        self.assertEqual(route.pipeline, "generic_translation")
        self.assertEqual(route.reason, "unsupported_selection_fallback")

    def test_empty_auto_input_defaults_to_english(self):
        route = self.router.resolve("", "auto")
        self.assertEqual(route.language, "english")
        self.assertEqual(route.reason, "detection_default")


if __name__ == "__main__":
    unittest.main()
