import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "frontend"))
from components.response_formatter import format_for_display

def test_compact_learning_sections_are_separated_and_structured():
    source = (
        "Machine learning (ML) is a branch of artificial intelligence.\n"
        "### DefinitionML algorithms build models from training data.\n"
        "**How It Works**- Data collection: Gather labeled examples.\n"
        "**Common Types**- Supervised learning: Learns from input-output pairs.\n"
        "### Typical Applications\n"
        "Spam detection in email- Speech and language translation- Recommendation systems (movies, products)\n"
        "- Medical diagnosis from imaging- Autonomous vehicle perception## SummaryMachine learning improves performance by learning from data."
    )
    result = format_for_display(source, "english")
    assert "### Definition\n\nML algorithms" in result
    assert "### How It Works\n\nData collection" in result
    assert "### Common Types\n\nSupervised learning" in result
    assert "### Typical Applications" in result
    assert "- Spam detection in email\n- Speech and language translation\n- Recommendation systems" in result
    assert "- Medical diagnosis from imaging\n- Autonomous vehicle perception" in result
    assert "### Summary\n\nMachine learning" in result
    assert "perception##" not in result

def test_fenced_code_is_not_reformatted():
    source = "```python\nx = '## Summary'\nprint(x)\n```"
    assert format_for_display(source, "english") == source

def test_markdown_table_is_preserved():
    source = "| A | B |\n|---|---|\n| 1 | 2 |"
    assert format_for_display(source, "english") == source

def test_existing_bullets_are_preserved():
    source = "### Features\n- First item\n- Second item"
    result = format_for_display(source, "english")
    assert "- First item" in result and "- Second item" in result
