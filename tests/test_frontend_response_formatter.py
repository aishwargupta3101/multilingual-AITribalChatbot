from frontend.components.response_formatter import format_response


def test_repairs_screenshot_style_glued_sections():
    source = (
        "Artificial intelligence is a branch of computer science.\n"
        "DefinitionAI encompasses techniques that enable machines to learn.\n"
        "How it works- Machine learningbuilds statistical models. "
        "-Deep learninguses neural networks. -Symbolic AI employs logical rules.\n"
        "Examples- Voice assistants understand commands. - Image-recognition systems identify objects.\n"
        "ApplicationsAI is used in healthcare and education.\n"
        "**SummaryIn short, AI enables intelligent tasks.**"
    )
    result = format_response(source, "english")
    assert "### Definition\n\nAI encompasses" in result
    assert "### How it works" in result
    assert "Machine learning builds" in result
    assert "- Deep learning uses" in result
    assert "### Examples" in result
    assert "- Image-recognition systems" in result
    assert "### Applications\n\nAI is used" in result
    assert "### Summary\n\nIn short" in result
    assert "\n\n### Definition" in result


def test_does_not_rewrite_fenced_code_or_tables():
    source = (
        "```text\nDefinitionAI should remain literal\n```\n"
        "| DefinitionAI | Value |\n|---|---|\n| Examples- literal | 1 |"
    )
    result = format_response(source, "english")
    assert "DefinitionAI should remain literal" in result
    assert "| DefinitionAI | Value |" in result
    assert "Examples- literal" in result


def test_heading_label_inside_normal_sentence_is_not_promoted():
    source = "The definition of AI is useful when studying this topic."
    assert format_response(source, "english") == source
