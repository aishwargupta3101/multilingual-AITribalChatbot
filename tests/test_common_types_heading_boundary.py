from pathlib import Path
import importlib.util
from markdown_it import MarkdownIt

MODULE = Path(__file__).parents[1] / "frontend" / "components" / "response_formatter.py"
spec = importlib.util.spec_from_file_location("response_formatter", MODULE)
formatter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formatter)
renderer = MarkdownIt("default", {"html": False, "breaks": True}).enable("table")

def test_common_types_heading_is_separated_from_first_numbered_item():
    source = (
        "Machine learning enables computers to learn.\\n"
        "Common types1. Supervised learning – learns from input-output pairs.\\n"
        "2. Unsupervised learning – discovers patterns without labels.\\n"
        "3. Reinforcement learning – learns through rewards."
    )
    result = formatter.format_for_display(source, "english")
    html = renderer.render(result)
    assert "### Common types\n\n1. Supervised learning" in result
    assert "<h3>Common types</h3>" in html
    assert "<ol>" in html and "<li>Supervised learning" in html
    assert html.count("<li>") == 3

def test_common_types_with_existing_heading_prefix_is_not_duplicated():
    result = formatter.format_for_display("### Common types1. Supervised learning – learns from examples.", "english")
    assert result.startswith("### Common types\n\n1. Supervised learning")
    assert "### ###" not in result

def test_common_types_phrase_in_normal_sentence_is_unchanged():
    source = "There are 3 common types of machine learning in this overview."
    assert formatter.format_for_display(source, "english") == source
