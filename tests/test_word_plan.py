# -*- coding: utf-8 -*-
from tests.conftest import (
    answer_quiz,
    delete,
    finish_quiz,
    post_json,
    put_json,
    seed_words,
    start_quiz,
)


def test_word_crud_and_validation(client):
    response = post_json(
        client, "/api/words", {"word": "apple", "phonetic": "/ˈæpəl/", "pos": "n.", "meaning": "苹果；1"}
    )
    assert response.status_code == 201
    word = response.get_json()["word"]
    assert word["word"] == "apple"
    assert word["meaning"] == "苹果"
    assert word["status"] == "new"

    duplicate = post_json(client, "/api/words", {"word": "APPLE", "pos": "n.", "meaning": "苹果"})
    assert duplicate.status_code == 409
    for bad in (
        {"word": "苹果", "meaning": "x"},
        {"word": "123", "meaning": "x"},
        {"word": "", "meaning": "x"},
        {"word": "a" * 81, "meaning": "x"},
        {"word": "apple", "meaning": 123},
        {"word": "apple", "meaning": "x" * 501},
    ):
        assert post_json(client, "/api/words", bad).status_code == 400

    updated = put_json(
        client,
        f"/api/words/{word['id']}",
        {"word": "apple", "phonetic": "", "pos": "n.", "meaning": "苹果；苹果公司"},
    )
    assert updated.status_code == 200
    assert updated.get_json()["word"]["meaning"] == "苹果；苹果公司"
    assert put_json(client, "/api/words/99999", {"word": "apple", "meaning": "x"}).status_code == 404
    assert put_json(
        client, f"/api/words/{word['id']}", {"word": "apple", "meaning": 12}
    ).status_code == 400


def test_deleting_last_word_removes_empty_day(client):
    post_json(client, "/api/words", {"word": "apple", "pos": "n.", "meaning": "苹果"})
    today = client.get("/api/today").get_json()
    word_id = today["words"][0]["id"]
    assert delete(client, f"/api/words/{word_id}").status_code == 200
    after = client.get("/api/today").get_json()
    assert after["has_words"] is False
    assert after["day"] is None
    assert client.get("/api/records").get_json()["history"] == []


def test_daily_goal_replits_incomplete_day_but_keeps_completed_history(client):
    seed_words(client, 6)
    first = client.get("/api/today").get_json()
    assert first["plan"]["daily_goal"] == 30
    assert len(first["words"]) == 6

    response = post_json(client, "/api/settings", {"daily_goal": 2})
    assert response.status_code == 200
    assert response.get_json()["daily_goal"] == 2
    today = client.get("/api/today").get_json()
    assert len(today["words"]) == 2
    assert today["stats"]["unassigned"] == 4
    assert today["plan"]["estimate_days"] == 3

    quiz = start_quiz(client).get_json()
    answer_quiz(client, client.application, quiz["quiz_id"])
    result = finish_quiz(client, quiz["quiz_id"]).get_json()
    assert result["correct"] == result["total"]
    assert client.get("/api/records").get_json()["stats"]["completed_days"] == 1

    assert post_json(client, "/api/settings", {"daily_goal": 3}).status_code == 200
    today = client.get("/api/today").get_json()
    assert today["day"]["number"] == 2
    assert len(today["words"]) == 3
    assert today["stats"]["completed_days"] == 1
    history = client.get("/api/records").get_json()["history"]
    assert [item["number"] for item in history] == [1]
    assert history[0]["word_count"] == 2


def test_daily_goal_validation_and_no_secret_override(client):
    for value in (0, 101, 2.5, "abc", True, None):
        response = post_json(client, "/api/settings", {"daily_goal": value})
        assert response.status_code == 400, value
    response = post_json(
        client, "/api/settings", {"daily_goal": 30, "api_key": "should-not-work"}
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "unexpected_setting"
    assert client.get("/api/settings").get_json()["daily_goal"] == 30


def test_words_are_added_as_unassigned_until_next_day(client):
    seed_words(client, 2)
    response = post_json(client, "/api/words", {"word": "addition", "pos": "n.", "meaning": "附加"})
    assert response.status_code == 201
    today = client.get("/api/today").get_json()
    assert len(today["words"]) == 2
    assert today["stats"]["unassigned"] == 1
    quiz = start_quiz(client).get_json()
    answer_quiz(client, client.application, quiz["quiz_id"])
    finish_quiz(client, quiz["quiz_id"])
    next_day = client.get("/api/today").get_json()
    assert next_day["day"]["number"] == 2
    assert [word["word"] for word in next_day["words"]] == ["addition"]


def test_library_search_filters_and_pagination(client, monkeypatch):
    seed_words(client, 3)
    seed_words(client, 3, missing_pos=True, offset=3)
    library = client.get("/api/library").get_json()
    assert library["total_words"] == 6
    assert library["missing_words"] == 3
    missing = client.get("/api/library?filter=missing").get_json()
    assert len(missing["items"]) == 3
    new_only = client.get("/api/library?filter=new").get_json()
    assert len(new_only["items"]) == 6
    words = [item["word"] for item in client.get("/api/library?filter=all").get_json()["items"]]
    searched_word = words[1]
    searched = client.get("/api/library?search=" + searched_word).get_json()
    assert [item["word"] for item in searched["items"]] == [searched_word]

    # A literal quote or wildcard must not change the query semantics.
    injection = client.get("/api/library?search=' OR 1=1 --").get_json()
    assert injection["items"] == []
    wildcard = client.get("/api/library?search=%25").get_json()
    assert wildcard["items"] == []
    assert client.get("/api/library?page=abc").status_code == 400

    seed_words(client, 55, offset=10)
    paged = client.get("/api/library?page=1").get_json()
    assert len(paged["items"]) == 50
    assert paged["pages"] == 2
    second = client.get("/api/library?page=2").get_json()
    assert len(second["items"]) == 11
    assert second["page"] == 2


def test_today_returns_day_and_missing_counts(client):
    seed_words(client, 2, missing_meaning=True)
    data = client.get("/api/today").get_json()
    assert data["has_words"] is True
    assert data["all_done"] is False
    assert data["day"]["number"] == 1
    assert len(data["words"]) == 2
    assert data["stats"]["missing_total"] == 2
    assert data["plan"]["daily_goal"] == 30
    assert data["words"][0]["meaning"] == ""


def test_pagination_and_missing_meaning_checks_in_library(client):
    post_json(client, "/api/words", {"word": "phrase", "pos": "n.", "meaning": ""})
    missing = client.get("/api/library?filter=missing").get_json()
    assert [item["word"] for item in missing["items"]] == ["phrase"]
    # Editing fills the missing field and makes the row no longer "missing".
    word_id = missing["items"][0]["id"]
    put_json(client, f"/api/words/{word_id}", {"word": "phrase", "pos": "n.", "meaning": "短语"})
    assert client.get("/api/library?filter=missing").get_json()["items"] == []
