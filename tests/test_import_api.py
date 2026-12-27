# -*- coding: utf-8 -*-
from io import BytesIO
from pathlib import Path

from tests.conftest import WRITE_HEADERS, import_words, post_json, seed_words
from wordstep import store

SAMPLE_DOCX = Path(__file__).resolve().parent.parent / "samples" / "示例词表.docx"


def test_index_page_is_served_with_security_headers(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "词阶" in html
    assert "Content-Security-Policy" in response.headers
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "Access-Control-Allow-Origin" not in response.headers


def test_health_and_empty_today(client):
    assert client.get("/api/health").get_json() == {"ok": True, "service": "wordstep"}
    data = client.get("/api/today").get_json()
    assert data["has_words"] is False
    assert data["day"] is None
    assert data["stats"]["total"] == 0
    assert data["ai"]["configured"] is True


def test_paste_preview_parses_without_changing_library(client):
    response = post_json(client, "/api/import/preview", {"text": "apple n. 苹果\nbanana n. 香蕉"})
    assert response.status_code == 200
    assert [entry["word"] for entry in response.get_json()["entries"]] == ["apple", "banana"]
    assert client.get("/api/today").get_json()["stats"]["total"] == 0


def test_word_preview_from_docx(client):
    with open(SAMPLE_DOCX, "rb") as handle:
        response = client.post(
            "/api/import/preview",
            data={"file": (handle, "示例词表.docx")},
            content_type="multipart/form-data",
            headers=WRITE_HEADERS,
        )
    assert response.status_code == 200
    data = response.get_json()
    assert len(data["entries"]) == 10
    assert data["source"] == "示例词表.docx"


def test_preview_rejects_empty_paste_and_missing_file(client):
    assert post_json(client, "/api/import/preview", {"text": "   "}).status_code == 400
    response = client.post(
        "/api/import/preview", data={}, content_type="multipart/form-data", headers=WRITE_HEADERS
    )
    assert response.status_code == 400


def test_upload_limit_and_type_validation(app, client):
    app.config["MAX_UPLOAD_BYTES"] = 100
    response = client.post(
        "/api/import/preview",
        data={"file": (BytesIO(b"a" * 101), "words.txt")},
        content_type="multipart/form-data",
        headers=WRITE_HEADERS,
    )
    assert response.status_code == 413
    app.config["MAX_UPLOAD_BYTES"] = 5 * 1024 * 1024
    response = client.post(
        "/api/import/preview",
        data={"file": (BytesIO(b"hello"), "words.pdf")},
        content_type="multipart/form-data",
        headers=WRITE_HEADERS,
    )
    assert response.status_code == 400


def test_preview_text_limit(app, client):
    app.config["MAX_PASTE_CHARS"] = 10
    response = post_json(client, "/api/import/preview", {"text": "apple n. 苹果"})
    assert response.status_code == 413


def test_import_append_merges_without_overwriting(client):
    assert import_words(client, [{"word": "apple", "pos": "n.", "meaning": "苹果"}]).status_code == 200
    response = import_words(
        client,
        [
            {"word": "apple", "phonetic": "ˈæpəl", "pos": "adj.", "meaning": "苹果公司"},
            {"word": "banana", "pos": "n.", "meaning": "香蕉"},
        ],
    )
    assert response.status_code == 200
    result = response.get_json()
    assert result["added"] == 1
    assert result["merged"] == 1
    words = {item["word"]: item for item in client.get("/api/library").get_json()["items"]}
    assert set(words) == {"apple", "banana"}
    assert words["apple"]["phonetic"] == "ˈæpəl"
    assert words["apple"]["pos"] == "n."
    assert words["apple"]["meaning"] == "苹果"


def test_import_replace_clears_old_learning_data(client):
    seed_words(client, 3)
    first = client.get("/api/today").get_json()
    assert first["day"]["number"] == 1
    response = import_words(
        client,
        [{"word": "newone", "pos": "n.", "meaning": "新词"}],
        mode="replace",
    )
    assert response.status_code == 200
    today = client.get("/api/today").get_json()
    assert today["stats"]["total"] == 1
    assert today["words"][0]["word"] == "newone"
    assert today["stats"]["completed_days"] == 0


def test_import_ignores_invalid_rows_and_rejects_all_invalid(client):
    response = import_words(
        client,
        [
            {"word": "apple", "pos": "n.", "meaning": "苹果"},
            {"word": "中文", "pos": "n.", "meaning": "不是英文"},
            {"word": "", "pos": "n.", "meaning": "空"},
        ],
    )
    assert response.status_code == 200
    assert response.get_json()["invalid"] == 2
    assert response.get_json()["added"] == 1
    response = import_words(client, [{"word": "中文", "pos": "n.", "meaning": "x"}])
    assert response.status_code == 400


def test_import_batch_limit_and_total_limit(client, monkeypatch):
    monkeypatch.setattr(store, "MAX_IMPORT_ENTRIES", 2)
    too_many = [
        {"word": "alpha", "pos": "n.", "meaning": "甲"},
        {"word": "bravo", "pos": "n.", "meaning": "乙"},
        {"word": "charlie", "pos": "n.", "meaning": "丙"},
    ]
    assert import_words(client, too_many).status_code == 400
    monkeypatch.setattr(store, "MAX_IMPORT_ENTRIES", 2000)

    monkeypatch.setattr(store, "MAX_WORDS", 2)
    response = import_words(
        client,
        [
            {"word": "one", "pos": "n.", "meaning": "一"},
            {"word": "two", "pos": "n.", "meaning": "二"},
            {"word": "three", "pos": "n.", "meaning": "三"},
        ],
    )
    assert response.status_code == 200
    result = response.get_json()
    assert result["added"] == 2
    assert result["skipped"] == 1
    assert result["truncated"] is True


def test_import_mode_validation(client):
    response = post_json(
        client,
        "/api/import",
        {"entries": [{"word": "apple", "pos": "n.", "meaning": "苹果"}], "mode": "weird"},
    )
    assert response.status_code == 400
    assert post_json(client, "/api/import", {"entries": [], "mode": "append"}).status_code == 400


def test_sample_import_and_preview_without_secret(client):
    response = post_json(client, "/api/import/sample", {"mode": "append"})
    assert response.status_code == 200
    assert response.get_json()["added"] == 10
    data = client.get("/api/today").get_json()
    assert data["stats"]["total"] == 10
    assert data["stats"]["missing_total"] == 5
    assert "api_key" not in response.get_data(as_text=True).lower()
