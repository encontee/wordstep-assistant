# -*- coding: utf-8 -*-
from pathlib import Path

from tests.conftest import WRITE_HEADERS, post_json


def test_mutating_api_requires_custom_header(client):
    checks = [
        ("post", "/api/settings", {"daily_goal": 10}),
        ("post", "/api/import", {"entries": [], "mode": "append"}),
        ("post", "/api/import/sample", {}),
        ("post", "/api/import/preview", {"text": "apple n. 苹果"}),
        ("post", "/api/words", {"word": "apple", "meaning": "苹果"}),
        ("post", "/api/quiz/start", {"mode": "main"}),
        ("post", "/api/ai/test", {}),
        ("post", "/api/ai/fill", {}),
        ("post", "/api/backup/import", {"backup": {"words": []}}),
        ("post", "/api/reset", {}),
    ]
    for method, path, body in checks:
        response = getattr(client, method)(path, json=body)
        assert response.status_code == 403, (method, path)
        assert response.get_json()["error"]["code"] == "csrf_header_required"
    # Safe GET endpoints and the explicit write header continue to work.
    assert client.get("/api/health").status_code == 200
    assert post_json(client, "/api/settings", {"daily_goal": 10}).status_code == 200


def test_security_headers_and_no_cors_on_api(client):
    page = client.get("/")
    csp = page.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp
    assert "default-src 'self'" in csp
    assert "object-src" not in page.headers.get("Content-Security-Policy", "object-src")
    assert page.headers["Referrer-Policy"] == "no-referrer"
    api = client.get("/api/today")
    assert "Access-Control-Allow-Origin" not in api.headers
    assert api.headers["Cache-Control"] == "no-store"


def test_api_errors_are_json_and_do_not_leak_stack_traces(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.is_json
    assert response.get_json()["error"]["code"] == "http_404"
    assert "Traceback" not in response.get_data(as_text=True)


def test_html_has_no_inline_script_and_loads_local_assets(client):
    html = client.get("/").get_data(as_text=True)
    assert "<script src=\"/static/js/theme-init.js\"></script>" in html
    assert "<script src=\"/static/js/app.js\"></script>" in html
    assert "<script>" not in html
    assert "theme-init.js" in html
    assert 'id="apiKey"' not in html
    assert 'id="apiEndpoint"' not in html
    assert 'id="apiProvider"' not in html
    assert "例" in html  # template is rendered, not a bare error page


def test_static_assets_are_served(client):
    assert client.get("/static/js/app.js").status_code == 200
    assert client.get("/static/js/theme-init.js").status_code == 200
    assert client.get("/static/css/styles.css").status_code == 200


def test_repository_ignores_secrets_and_database_files():
    root = Path(__file__).resolve().parent.parent
    ignored = (root / ".gitignore").read_text(encoding="utf-8")
    for needle in (".env", "*.sqlite", "*.sqlite3", "__pycache__", ".venv"):
        assert needle in ignored
    example = (root / ".env.example").read_text(encoding="utf-8")
    assert "AI_API_KEY=" in example
    assert "sk-" not in example
    # A real .env file must not be present in the submitted repository.
    assert not (root / ".env").exists()


def test_oversized_json_request_is_rejected(app, client):
    app.config["MAX_CONTENT_LENGTH"] = 200
    response = client.post(
        "/api/import",
        data='{"entries":"' + "x" * 500 + '","mode":"append"}',
        content_type="application/json",
        headers=WRITE_HEADERS,
    )
    assert response.status_code == 413
    assert response.is_json
