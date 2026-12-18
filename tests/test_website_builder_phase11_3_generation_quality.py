from backend.project_builder.generation_quality import audit_generation_coverage


def test_reports_feature_and_page_text_signals():
    blueprint = {
        "core_features": ["Product catalogue", "Shopping cart", "Customer login"],
        "pages": ["Products", "Checkout"],
    }
    files = {
        "src/App.jsx": "function ProductCatalogue() { return <main>Products Shopping Cart Customer Login</main> }",
        "README.md": "Checkout page",
    }
    result = audit_generation_coverage(blueprint, files)
    assert result["requirements_checked"] == 5
    assert result["score"] == 100
    assert result["not_found"] == []
    assert "not proof" in result["notice"]


def test_reports_missing_requirements_without_claiming_failure():
    blueprint = {"core_features": ["Inventory management", "GST invoices"]}
    result = audit_generation_coverage(blueprint, {"index.html": "<h1>Welcome</h1>"})
    assert result["status"] == "signals_available"
    assert result["score"] == 0
    assert result["not_found"] == ["Inventory management", "GST invoices"]


def test_empty_requirements_are_not_misreported_as_zero_percent():
    result = audit_generation_coverage({}, {"index.html": "<html></html>"})
    assert result["status"] == "no_requirements"
    assert result["score"] is None
    assert result["requirements_checked"] == 0


def test_audit_does_not_mutate_blueprint_or_files():
    blueprint = {"features": ["Search and filtering"]}
    files = {"index.html": "<button>Search</button>"}
    original_blueprint = {"features": list(blueprint["features"])}
    original_files = dict(files)
    audit_generation_coverage(blueprint, files)
    assert blueprint == original_blueprint
    assert files == original_files


def test_limits_number_of_requirements():
    blueprint = {"features": [f"Feature {i}" for i in range(40)]}
    result = audit_generation_coverage(blueprint, {"index.html": ""})
    assert result["requirements_checked"] == 24
