from backend.project_builder.standalone_html_generator import (
    _repair_known_html_defects,
    _static_quality_audit,
)

def test_repairs_known_cart_and_checkout_markup_drift():
    html = '''<html><body><div id="cart-items"></div><div id="order-success"></div>
    <script>const cartList=document.getElementById('cart-list');
    const done=document.getElementById('checkout-success');</script>
    <button class="btn add-to<button class="btn add-to-cart" data-id="1">Add</button>
    </body></html>'''
    repaired = _repair_known_html_defects(html)
    assert "getElementById('cart-list')" not in repaired
    assert "getElementById('checkout-success')" not in repaired
    assert 'class="btn add-to<button' not in repaired

def test_audit_detects_missing_dom_ids():
    html = '''<!doctype html><html><head><meta name="viewport" content="width=device-width">
    <style>body{font-family:sans-serif}@media(max-width:700px){body{padding:1rem}}
    @media(prefers-reduced-motion:reduce){*{animation:none}}</style></head><body>
    <section><h1>One</h1></section><section>Two</section><section>Three</section>
    <script>document.getElementById('missing-node').textContent='x';</script></body></html>'''
    issues = _static_quality_audit(html, required_routes=[])
    assert any(issue.startswith('Fix JavaScript-to-DOM ID mismatches.') for issue in issues)

def test_prompt_requires_storefront_and_functional_integrity():
    from backend.project_builder.standalone_html_generator import _prompts
    system, _ = _prompts({'project_name': 'Demo Grocery', 'builder_mode': 'business'}, '')
    assert 'FUNCTIONAL INTEGRITY' in system
    assert 'RETAIL DESIGN SYSTEM' in system
