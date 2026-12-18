import ast
from pathlib import Path
from markdown_it import MarkdownIt

MODULE = Path(__file__).resolve().parents[1] / 'frontend' / 'components' / 'message.py'
TREE = ast.parse(MODULE.read_text(encoding='utf-8'))
FUNCTION = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == 'normalize_assistant_markdown')
NAMESPACE = {'re': __import__('re')}
exec(compile(ast.Module(body=[FUNCTION], type_ignores=[]), str(MODULE), 'exec'), NAMESPACE)
normalize_assistant_markdown = NAMESPACE['normalize_assistant_markdown']

def test_heading_with_sentence_glued_after_title():
    value = normalize_assistant_markdown('### Anti-Money LaunderingA set of laws prevent crime.')
    assert '### Anti-Money Laundering\n\nA set of laws' in value

def test_heading_with_acronym_glued_after_title():
    value = normalize_assistant_markdown('### DefinitionAI involves learning from data.')
    assert '### Definition\n\nAI involves' in value

def test_code_fence_is_untouched():
    value = normalize_assistant_markdown('```text\n### AMLA set\n```')
    assert '### AMLA set' in value

def test_normalized_markdown_renders_separate_heading_and_paragraph():
    value = normalize_assistant_markdown('### Acute Myeloid LeukemiaA fast-growing blood cancer.')
    html = MarkdownIt('default').render(value)
    assert '<h3>Acute Myeloid Leukemia</h3>' in html
    assert '<p>A fast-growing blood cancer.</p>' in html
