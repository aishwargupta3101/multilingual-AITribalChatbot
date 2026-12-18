from pathlib import Path
import importlib.util
from markdown_it import MarkdownIt

MODULE = Path(__file__).resolve().parents[1] / "frontend" / "components" / "response_formatter.py"
spec = importlib.util.spec_from_file_location("response_formatter_under_test", MODULE)
formatter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formatter)

def render(source):
    normalized = formatter.format_for_display(source, "english")
    return normalized, MarkdownIt("default", {"html": False, "breaks": True}).enable("table").render(normalized)

def test_comparison_table_caption_joined_to_header_becomes_real_table():
    source = (
        "Comparison Table| Aspect | Machine Learning | Deep Learning | Generative AI |\n"
        "|---|---|---|---|\n"
        "| Core idea | Learn patterns | Learn features | Create content |"
    )
    normalized, html = render(source)
    assert "### Comparison Table" in normalized
    assert "<table>" in html
    assert "<th>Aspect</th>" in html
    assert "<td>Core idea</td>" in html

def test_comparison_caption_with_space_is_separated_from_header():
    source = "Comparison Table Aspect | Machine Learning | Deep Learning |\n|---|---|---|\n| Goal | Predict | Learn |"
    normalized, html = render(source)
    assert "### Comparison Table" in normalized
    assert "<table>" in html

def test_bold_summary_glued_to_paragraph_is_separated():
    normalized, html = render("**Summary**Machine Learning provides the foundation.")
    assert "### Summary\n\nMachine Learning" in normalized
    assert "<h3>Summary</h3>" in html
    assert "<p>Machine Learning" in html

def test_plain_summary_glued_to_paragraph_is_separated():
    normalized, _ = render("SummaryMachine Learning provides the foundation.")
    assert "Summary\n\nMachine Learning" in normalized

def test_inline_sections_and_table_cells_are_preserved():
    source = (
        "**Common Applications-** Computer Vision – image classification.- Natural Language Processing – chatbots.\n\n"
        "| Aspect | Details |\n|---|---|\n| ### Definition | Learns from data |"
    )
    normalized, html = render(source)
    assert "### Common Applications" in normalized
    assert "<table>" in html
    assert "<td>Definition</td>" in html
    assert "### Definition" not in normalized.split("| Aspect")[1]

def test_code_fences_are_not_modified():
    source = "```python\nprint('SummaryMachine Learning')\n```"
    normalized = formatter.format_for_display(source, "english")
    assert "print('SummaryMachine Learning')" in normalized
    assert "### Summary" not in normalized
