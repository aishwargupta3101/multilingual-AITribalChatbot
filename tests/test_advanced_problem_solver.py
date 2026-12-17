import pytest

from backend.services.problem_solver import (
    calculate_simple_arithmetic, classify_problem, prepare_problem_request,
    specialist_system_prompt,
)


@pytest.mark.parametrize("question,kind", [
    ("Research the latest evidence on retrieval augmented generation", "research"),
    ("Analyze this dataset and identify trends", "data_analysis"),
    ("Help me decide which database to choose", "decision"),
    ("Solve this logic puzzle", "logic"),
    ("Differentiate x squared", "math"),
    ("Write code in Python for binary search", "coding"),
    ("What is photosynthesis?", "general"),
])
def test_problem_classification(question, kind):
    assert classify_problem(question).kind == kind


def test_math_prompt_requests_verification():
    prompt = specialist_system_prompt("math")
    assert "independent method" in prompt
    assert "units" in prompt


def test_research_prompt_does_not_allow_fabricated_sources():
    prompt = specialist_system_prompt("research")
    assert "never invent citations" in prompt.lower()
    assert "no sources were retrieved" in prompt.lower()


@pytest.mark.parametrize("question,expected", [
    ("What is 125 * 48?", "125 * 48 = 6000"),
    ("(12 + 8) / 4", "(12 + 8) / 4 = 5"),
    ("2 ** 3", "2 ** 3 = 8"),
])
def test_safe_arithmetic(question, expected):
    result = calculate_simple_arithmetic(question)
    assert result is not None
    assert result["formatted_answer"] == expected
    assert result["verified"] is True


@pytest.mark.parametrize("question", [
    "1 / 0", "2 ** 101", "__import__('os').system('whoami')",
    "1e309 * 2",
])
def test_unsafe_or_unsupported_arithmetic_is_not_evaluated(question):
    assert calculate_simple_arithmetic(question) is None


def test_prepare_problem_request_returns_llm_guidance_for_complex_math():
    result = prepare_problem_request("Solve the quadratic equation x^2 - 5x + 6 = 0")
    assert result["route"] == "llm"
    assert result["kind"] == "math"
    assert "MATHEMATICS DEFAULTS" in result["system_prompt"]
