import importlib.util
from pathlib import Path

MODULE = Path(__file__).parents[1] / "frontend" / "components" / "response_formatter.py"
spec = importlib.util.spec_from_file_location("response_formatter_patch", MODULE)
formatter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formatter)


def test_heading_glued_to_sentence():
    result = formatter.format_response("DefinitionAI involves learning from data.")
    assert "### Definition\n\nAI involves" in result


def test_heading_with_hashes_glued_to_sentence():
    result = formatter.format_response("## DefinitionAI involves learning from data.")
    assert "### Definition\n\nAI involves" in result


def test_common_types_and_numbered_items():
    result = formatter.format_response("Common types1. Supervised learning 2. Unsupervised learning")
    assert "### Common types" in result
    assert "1. Supervised learning\n2. Unsupervised learning" in result


def test_table_caption_and_cells_are_preserved():
    source = "Comparison Table| Aspect | Details |\n|---|---|\n| Definition | Learns from data |"
    result = formatter.format_response(source)
    assert "### Comparison Table" in result
    assert "| Definition | Learns from data |" in result


def test_bold_section_label_and_bullets():
    result = formatter.format_response("**Key Approaches**- **Symbolic AI** – uses rules. - **Machine Learning** – learns.")
    assert "### Key Approaches" in result
    assert "- **Symbolic AI**" in result
    assert "- **Machine Learning**" in result


def test_fenced_code_is_untouched():
    source = "```python\nDefinitionAI = 1\n```"
    result = formatter.format_response(source)
    assert "DefinitionAI = 1" in result
