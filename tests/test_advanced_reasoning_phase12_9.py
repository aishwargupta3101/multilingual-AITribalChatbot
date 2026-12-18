import pytest

from backend.agents.advanced_reasoning import AdvancedReasoningEngine, ReasoningPlan


@pytest.fixture
def engine():
    return AdvancedReasoningEngine()


def test_simple_query_uses_direct_strategy(engine):
    plan = engine.analyze("What is an API?")
    assert plan.strategy == "direct"
    assert plan.complexity == "low"


def test_comparison_uses_consistent_comparison_strategy(engine):
    plan = engine.analyze("Compare PostgreSQL versus MongoDB")
    assert plan.strategy == "comparative"
    assert any("consistent criteria" in item for item in plan.verification)


def test_math_intent_selects_mathematical_strategy(engine):
    plan = engine.analyze("Find the probability of getting two heads", intent="math")
    assert plan.strategy == "mathematical"
    assert plan.complexity == "moderate"


def test_research_requires_evidence(engine):
    plan = engine.analyze("Research the latest AI regulations", intent="research")
    assert plan.strategy == "evidence_based"
    assert plan.needs_evidence is True


def test_multi_domain_long_task_is_high_complexity(engine):
    plan = engine.analyze("Create a complete end to end roadmap and compare the options", context_turns=4)
    assert plan.complexity == "high"
    assert plan.strategy == "comparative"


def test_plan_prompt_does_not_expose_private_chain_of_thought(engine):
    plan = engine.analyze("Compare two approaches")
    prompt = plan.to_prompt_context().casefold()
    assert "private chain-of-thought" in prompt
    assert "reveal your chain of thought" not in prompt
    assert len(plan.steps) <= engine.MAX_STEPS


def test_serialization_is_json_friendly(engine):
    payload = engine.analyze("Should I choose A or B?").to_dict()
    assert payload["strategy"] == "decision_analysis"
    assert isinstance(payload["steps"], list)
    assert isinstance(payload["verification"], list)


@pytest.mark.parametrize("query", ["", "   ", None])
def test_rejects_empty_query(engine, query):
    with pytest.raises(ValueError):
        engine.analyze(query)


def test_rejects_oversized_query(engine):
    with pytest.raises(ValueError):
        engine.analyze("x" * (engine.MAX_QUERY_LENGTH + 1))


def test_rejects_invalid_context_turns(engine):
    with pytest.raises(ValueError):
        engine.analyze("hello", context_turns=-1)
