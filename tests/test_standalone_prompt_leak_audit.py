
from backend.project_builder import standalone_html_generator as module


def test_normal_website_copy_is_not_flagged():
    html = """
    <html><body><main>
    <p>The website should include clear product information.</p>
    </main></body></html>
    """
    assert not module._contains_raw_prompt_leak(html)


def test_prompt_scaffolding_in_visible_copy_is_flagged():
    html = """
    <html><body>
    <p>Design Requirements: use a clean palette.</p>
    </body></html>
    """
    assert module._contains_raw_prompt_leak(html)


def test_prompt_scaffolding_inside_script_is_not_visible_leak():
    html = """
    <html><body>
    <script>
    const x = "Design Requirements: internal text";
    </script>
    <p>Welcome.</p>
    </body></html>
    """
    assert not module._contains_raw_prompt_leak(html)


def test_distinctive_user_instruction_copied_verbatim_is_flagged():
    instruction = (
        "Build a premium storefront with a searchable catalogue "
        "and a detailed customer checkout experience."
    )
    html = f"<html><body><p>{instruction}</p></body></html>"
    assert module._contains_raw_prompt_leak(html, instruction)


def test_generic_should_include_phrase_no_longer_triggers_audit():
    html = """
    <html><body>
    <p>The website should include helpful information for visitors.</p>
    </body></html>
    """
    issues = module._static_quality_audit(html)
    assert (
        "Remove raw user-prompt text from generated page content."
        not in issues
    )
