import importlib.util
from pathlib import Path

MODULE = Path(__file__).parents[1] / "frontend" / "components" / "response_formatter.py"
spec = importlib.util.spec_from_file_location("response_formatter", MODULE)
formatter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formatter)


def test_inline_sections_become_real_headings_and_bullets():
    source = (
        "**Key Approaches**- **Symbolic (Rule-Based) AI**– uses explicit logical rules. "
        "- **Machine Learning (ML)**– algorithms learn patterns from data. "
        "- **Deep Learning**– a subset of ML using neural networks."
    )
    result = formatter.format_for_display(source, "english")
    assert "### Key Approaches" in result
    assert "- **Symbolic (Rule-Based) AI**" in result
    assert "- **Machine Learning (ML)**" in result
    assert "- **Deep Learning**" in result


def test_multiple_inline_sections_are_separated():
    source = (
        "**Common Applications-** Computer Vision – image classification.- "
        "Natural Language Processing – chatbots. **Importance with Examples-** "
        "Efficiency Gains: predictive maintenance.- Enhanced Decisions: better risk scoring."
    )
    result = formatter.format_for_display(source, "english")
    assert "### Common Applications" in result
    assert "### Importance with Examples" in result
    assert "- Computer Vision" in result
    assert "- **Efficiency Gains**:" in result


def test_long_bold_spans_are_not_rendered_as_wall_of_bold():
    source = "**Key Differences- Scope: ML is broad. - Output: ML predicts and GenAI creates new content.**"
    result = formatter.format_for_display(source, "english")
    assert "### Key Differences" in result
    assert "**Key Differences" not in result
    assert "**Scope: ML is broad. - Output" not in result


def test_table_cells_do_not_leak_heading_hashes():
    source = "| Aspect | Details |\n|---|---|\n| ### Definition | Learns from data |"
    result = formatter.format_for_display(source, "english")
    assert "| Definition |" in result
    assert "| ### Definition |" not in result


def test_code_fences_are_preserved():
    source = "**Key Approaches- Example.**\n```python\nprint('hello')\n```"
    result = formatter.format_for_display(source, "english")
    assert "```python\nprint('hello')\n```" in result


def test_plain_prose_is_not_changed_into_bullets():
    source = "Machine learning helps computers learn from data and make predictions."
    assert formatter.format_for_display(source, "english") == source


def test_heading_dash_inside_bold_marker_is_supported():
    source = "**Common Applications-** Computer Vision – image classification.- Natural Language Processing – chatbots."
    result = formatter.format_for_display(source, "english")
    assert "### Common Applications" in result
    assert "- Computer Vision" in result
    assert "- Natural Language Processing" in result
