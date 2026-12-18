from backend.project_builder.design_context import (
    build_generation_design_context,
    merge_generation_instructions,
)


def test_builds_design_context_from_existing_blueprint_fields():
    blueprint = {
        "project_name": "Fresh Basket",
        "summary": "Online grocery store",
        "target_users": ["Local families", "Working professionals"],
        "design_style": "Fresh and premium",
        "color_palette": ["#174D35", "#F4F7EF"],
        "typography": "Inter",
        "motion_direction": "Subtle transitions",
        "visual_direction": "Editorial product photography",
        "page_sections": ["Hero", "Categories", "Best sellers"],
        "design_notes": "Mobile-first layout",
    }
    context = build_generation_design_context(blueprint)
    assert "Fresh Basket" in context
    assert "Local families" in context
    assert "#174D35" in context
    assert "Hero" in context
    assert "implement it" in context


def test_omits_empty_fields_and_accepts_minimal_blueprint():
    context = build_generation_design_context({"project_name": "Demo"})
    assert "Demo" in context
    assert "Color palette:" not in context


def test_rejects_non_dictionary_blueprint():
    try:
        build_generation_design_context("not-a-dict")
    except TypeError as exc:
        assert "blueprint must be a dictionary" in str(exc)
    else:
        raise AssertionError("Expected TypeError")


def test_bounds_context_size():
    context = build_generation_design_context({
        "design_notes": "x" * 100_000,
        "visual_direction": "y" * 100_000,
    })
    assert len(context) <= 8_000


def test_merges_user_instructions_without_mutating_blueprint():
    blueprint = {"project_name": "Demo", "design_style": "Minimal"}
    original = dict(blueprint)
    result = merge_generation_instructions(blueprint, "Keep the contact form.")
    assert "Minimal" in result
    assert "Keep the contact form." in result
    assert blueprint == original


def test_limits_user_instruction_length():
    result = merge_generation_instructions({"project_name": "Demo"}, "a" * 20_000)
    assert len(result) <= 8_000


def test_handles_list_values_and_whitespace():
    context = build_generation_design_context({
        "target_users": ["  students ", "teachers"],
        "page_sections": ["Intro", "  Pricing  "],
    })
    assert "students, teachers" in context
    assert "Intro, Pricing" in context
