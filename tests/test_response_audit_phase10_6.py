import json
import pytest

from backend.agents.response_aggregator import ResponseAggregator
from backend.agents.agent_audit import AgentAuditLogger


def test_aggregates_successful_tool_results():
    result = ResponseAggregator().aggregate({
        "success": True,
        "goal": "Find scholarships",
        "step_results": [
            {"tool_name": "search_education", "success": True, "output": {"items": ["A"]}}
        ],
    })
    assert result["success"] is True
    assert result["successful_steps"] == 1
    assert "search_education" in result["response"]


def test_marks_partial_results_incomplete():
    result = ResponseAggregator().aggregate({
        "success": False,
        "goal": "Find scholarships and jobs",
        "step_results": [
            {"tool_name": "search_education", "success": True, "output": "Scholarship A"},
            {"tool_name": "search_employment", "success": False, "error": "timeout"},
        ],
    })
    assert result["success"] is False
    assert result["successful_steps"] == 1
    assert result["failed_steps"] == 1
    assert "incomplete" in result["response"]


def test_handles_no_results():
    result = ResponseAggregator().aggregate({"success": False, "step_results": []})
    assert "No usable information" in result["response"]


def test_rejects_invalid_execution():
    with pytest.raises(TypeError):
        ResponseAggregator().aggregate("not-an-object")


def test_rejects_invalid_step_results():
    with pytest.raises(ValueError):
        ResponseAggregator().aggregate({"step_results": {}})


def test_limits_number_of_aggregated_steps():
    steps = [
        {"tool_name": f"tool_{i}", "success": True, "output": f"result_{i}"}
        for i in range(8)
    ]
    result = ResponseAggregator().aggregate({"success": True, "step_results": steps})
    assert len(result["step_results"]) == 3


def test_clips_oversized_tool_output():
    result = ResponseAggregator().aggregate({
        "success": True,
        "step_results": [{"tool_name": "tool", "success": True, "output": "x" * 15000}],
    })
    assert len(result["response"]) <= 36000


def test_writes_audit_record(tmp_path):
    path = tmp_path / "logs" / "agent.jsonl"
    logger = AgentAuditLogger(str(path))
    entry = logger.record(
        "tool_execution",
        plan_id="plan-1",
        goal="Find scholarship",
        details={"tool": "search_education", "limit": 10},
    )
    saved = json.loads(path.read_text(encoding="utf-8").strip())
    assert saved["event_id"] == entry["event_id"]
    assert saved["event"] == "tool_execution"


def test_redacts_sensitive_audit_fields(tmp_path):
    path = tmp_path / "agent.jsonl"
    logger = AgentAuditLogger(str(path))
    logger.record(
        "request",
        details={"api_key": "do-not-log", "nested": {"access_token": "also-secret", "query": "hello"}},
    )
    saved_text = path.read_text(encoding="utf-8")
    saved = json.loads(saved_text)
    assert "do-not-log" not in saved_text
    assert "also-secret" not in saved_text
    assert saved["details"]["api_key"] == "[REDACTED]"
    assert saved["details"]["nested"]["query"] == "hello"


def test_audit_record_without_path_is_returned_without_disk_write():
    entry = AgentAuditLogger().record("plan_created", goal="test")
    assert entry["event"] == "plan_created"
    assert entry["event_id"]
