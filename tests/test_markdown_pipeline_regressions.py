from pathlib import Path
import importlib.util
from markdown_it import MarkdownIt

MODULE = Path(__file__).resolve().parents[1] / "frontend" / "components" / "response_formatter.py"
spec = importlib.util.spec_from_file_location("response_formatter_under_test", MODULE)
formatter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formatter)
renderer = MarkdownIt("default", {"html": False, "breaks": True}).enable("table")

def render(source):
    normalized = formatter.format_for_display(source, "english")
    return normalized, renderer.render(normalized)

def test_comparison_table_caption_joined_to_header_becomes_real_table():
    source = ("Comparison Table| Aspect | Machine Learning | Deep Learning | Generative AI |\\n"
              "|---|---|---|---|\\n"
              "| Core idea | Learn patterns | Learn features | Create content |")
    normalized, html = render(source)
    assert "### Comparison Table" in normalized
    assert "<table>" in html
    assert "<th>Aspect</th>" in html

def test_comparison_caption_with_space_is_separated_from_header():
    normalized, html = render("Comparison Table Aspect | Machine Learning | Deep Learning |\\n|---|---|---|\\n| Goal | Predict | Learn |")
    assert "### Comparison Table" in normalized
    assert "<table>" in html

def test_plain_summary_glued_to_paragraph_is_separated():
    normalized, html = render("SummaryMachine Learning provides the foundation.")
    assert normalized.startswith("### Summary") and "Machine Learning provides" in normalized
    assert "<h3>Summary</h3>" in html

def test_inline_sections_and_table_cells_are_preserved():
    source = ("**Common Applications-** Computer Vision – image classification.- Natural Language Processing – chatbots.\\n\\n"
              "| Aspect | Details |\\n|---|---|\\n| ### Definition | Learns from data |")
    normalized, html = render(source)
    assert "### Common Applications" in normalized
    assert "<table>" in html
    assert "<td>Definition</td>" in html
    assert "### Definition" not in normalized.split("| Aspect")[1]

def test_bold_first_list_item_stays_bold_and_bulleted():
    normalized, _ = render("**Key Approaches-**\\n**Symbolic (Rule-Based) AI** – uses rules.\\n**Machine Learning** – learns.")
    assert "- **Symbolic (Rule-Based) AI**" in normalized
    assert "- **Machine Learning**" in normalized

def test_inline_section_labels_keep_bold_lead_ins():
    normalized, _ = render("**Common Applications-** Computer Vision – image classification.- Natural Language Processing – chatbots. **Importance with Examples-** Efficiency Gains: predictive maintenance.- Enhanced Decisions: better risk scoring.")
    assert "### Importance with Examples" in normalized
    assert "- **Efficiency Gains**:" in normalized
    assert "- **Enhanced Decisions**:" in normalized

def test_code_fences_are_not_modified():
    source = "```python\\nprint('SummaryMachine Learning')\\n```"
    normalized = formatter.format_for_display(source, "english")
    assert "print('SummaryMachine Learning')" in normalized
    assert "### Summary" not in normalized
