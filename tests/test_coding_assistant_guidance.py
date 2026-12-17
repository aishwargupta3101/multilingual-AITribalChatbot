from backend.llm.llama_service import _task_guidance


def test_debugging_guidance_is_specific():
    guidance = _task_guidance("I get this traceback, please debug the error")
    assert "root cause" in guidance
    assert "verification steps" in guidance


def test_multi_file_project_guidance_is_complete():
    guidance = _task_guidance("Build a complete multi-file project from scratch")
    assert "file tree" in guidance
    assert "acceptance criteria" in guidance


def test_code_review_guidance_prioritizes_findings():
    guidance = _task_guidance("Please review my code for security issues")
    assert "confirmed bugs and risks first" in guidance


def test_simple_question_does_not_force_coding_template():
    guidance = _task_guidance("What is photosynthesis?")
    assert "response structure and depth" in guidance
    assert "file tree" not in guidance
