# -*- coding: utf-8 -*-
from tests.conftest import answer_quiz, finish_quiz, post_json, seed_words, start_quiz


def _library(client):
    return client.get("/api/library?page_size=100").get_json()


def test_backup_export_contains_no_key_and_round_trips(client):
    seed_words(client, 4)
    assert post_json(client, "/api/settings", {"daily_goal": 2}).status_code == 200
    quiz = start_quiz(client).get_json()
    answer_quiz(client, client.application, quiz["quiz_id"], wrong_word_ids={1})
    finish_quiz(client, quiz["quiz_id"])
    before_today = client.get("/api/today").get_json()
    before_records = client.get("/api/records").get_json()
    before_library = _library(client)

    backup = client.get("/api/backup").get_json()
    assert backup["app"] == "wordstep"
    assert backup["version"] == 1
    assert len(backup["words"]) == 4
    assert backup["settings"]["daily_goal"] == 2
    raw = client.get("/api/backup").get_data(as_text=True).lower()
    assert "api_key" not in raw
    assert "secret" not in raw

    assert post_json(client, "/api/reset").status_code == 200
    assert client.get("/api/today").get_json()["stats"]["total"] == 0
    assert client.get("/api/settings").get_json()["daily_goal"] == 30

    response = post_json(client, "/api/backup/import", {"backup": backup})
    assert response.status_code == 200
    assert response.get_json() == {"words": 4, "days": 2}
    after_today = client.get("/api/today").get_json()
    after_records = client.get("/api/records").get_json()
    after_library = _library(client)
    assert after_today["day"]["number"] == before_today["day"]["number"]
    assert [word["word"] for word in after_today["words"]] == [
        word["word"] for word in before_today["words"]
    ]
    assert after_records["stats"] == before_records["stats"]
    assert [
        {key: value for key, value in item.items() if key != "id"}
        for item in after_records["history"]
    ] == [
        {key: value for key, value in item.items() if key != "id"}
        for item in before_records["history"]
    ]
    assert [(word["word"], word["status"]) for word in after_library["items"]] == [
        (word["word"], word["status"]) for word in before_library["items"]
    ]


def test_invalid_backup_is_rejected_without_changing_data(client):
    seed_words(client, 2)
    before = client.get("/api/today").get_json()["stats"]
    for bad in (
        {"foo": []},
        {"words": "not-a-list", "days": []},
        {"words": [{"word": "中文"}], "days": []},
        {"words": [{"word": "apple", "meaning": "苹果"}], "days": [{"number": 1, "word_ids": [999]}]},
        {"words": [{"word": "a", "meaning": "甲"}, {"word": "A", "meaning": "甲"}], "days": []},
        {"words": [{"word": "a", "meaning": "甲"}], "days": [], "settings": {"daily_goal": 999}},
    ):
        response = post_json(client, "/api/backup/import", {"backup": bad})
        assert response.status_code == 400, bad
    after = client.get("/api/today").get_json()["stats"]
    assert after == before
    assert client.get("/api/library").get_json()["total_words"] == 2


def test_reset_clears_everything_but_keeps_ai_configuration(client):
    seed_words(client, 3)
    quiz = start_quiz(client).get_json()
    answer_quiz(client, client.application, quiz["quiz_id"])
    finish_quiz(client, quiz["quiz_id"])
    assert post_json(client, "/api/settings", {"daily_goal": 12}).status_code == 200
    assert client.get("/api/settings").get_json()["daily_goal"] == 12
    assert post_json(client, "/api/reset").status_code == 200
    today = client.get("/api/today").get_json()
    assert today["has_words"] is False
    assert today["stats"]["total"] == 0
    assert client.get("/api/records").get_json()["history"] == []
    assert client.get("/api/settings").get_json()["daily_goal"] == 30
    assert client.get("/api/ai/status").get_json()["configured"] is True


def test_backup_import_preserves_ids_as_new_internal_ids(client):
    seed_words(client, 2)
    backup = client.get("/api/backup").get_json()
    old_ids = sorted(word["id"] for word in backup["words"])
    imported = post_json(client, "/api/backup/import", {"backup": backup})
    assert imported.status_code == 200
    new_ids = sorted(word["id"] for word in client.get("/api/backup").get_json()["words"])
    assert new_ids != old_ids
    assert len(client.get("/api/library").get_json()["items"]) == 2
