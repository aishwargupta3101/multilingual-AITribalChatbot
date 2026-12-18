from backend.intent.universal_intent_router import classify_intent

def test_empty_and_general_input():
    assert classify_intent("").intent == "general"
    assert classify_intent("Hello, how are you?").intent == "general"

def test_realtime_intents_are_separated():
    assert classify_intent("What is the weather in Kanpur?").realtime_tool == "weather"
    assert classify_intent("What time is it?").realtime_tool == "time"
    assert classify_intent("What is today's date?").realtime_tool == "date"

def test_existing_knowledge_domains_are_detected():
    assert classify_intent("Find scholarships for college students").knowledge_domain == "education"
    assert classify_intent("Latest government schemes for farmers").knowledge_domain == "government"
    assert classify_intent("Current job vacancies").knowledge_domain == "employment"
    assert classify_intent("Nearby hospital and healthcare information").knowledge_domain == "daily_life"

def test_task_intents_are_detected_without_llm_calls():
    assert classify_intent("Debug this Python code").task_kind == "coding"
    assert classify_intent("Calculate 125 multiplied by 4").task_kind == "math"
    assert classify_intent("Do deep research on retrieval augmented generation").task_kind == "research"
    assert classify_intent("Analyze this CSV file").task_kind == "data_analysis"

def test_education_and_web_flags_can_coexist_with_domain():
    decision = classify_intent("Search online for latest college scholarships")
    assert decision.requires_web_search is True
    assert decision.knowledge_domain == "education"

def test_tribal_knowledge_is_identified():
    assert classify_intent("Tell me about Gondi tribal language").intent == "tribal_knowledge"

def test_decision_metadata_is_serializable():
    result = classify_intent("Explain binary search")
    payload = result.to_dict()
    assert payload["intent"] == "coding"
    assert payload["is_educational"] is True
    assert payload["confidence"] > 0
