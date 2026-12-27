# -*- coding: utf-8 -*-
import json

from tests.conftest import (
    answer_quiz,
    finish_quiz,
    get_quiz_row,
    get_word_rows,
    import_words,
    post_json,
    put_json,
    seed_words,
    start_quiz,
)


def _questions(app, quiz_id):
    return json.loads(get_quiz_row(app, quiz_id)["questions"])


def test_quiz_start_requires_words_and_all_meanings(client):
    assert start_quiz(client).status_code == 409
    assert start_quiz(client).get_json()["error"]["code"] == "empty_library"

    import_words(
        client,
        [
            {"word": "apple", "pos": "n.", "meaning": "苹果"},
            {"word": "mystery", "pos": "n.", "meaning": ""},
        ],
    )
    blocked = start_quiz(client)
    assert blocked.status_code == 409
    assert blocked.get_json()["error"]["code"] == "missing_meaning"

    # The same day becomes usable as soon as the missing meaning is filled.
    words = {word["word"]: word for word in client.get("/api/library").get_json()["items"]}
    assert put_json(
        client,
        f"/api/words/{words['mystery']['id']}",
        {"word": "mystery", "pos": "n.", "meaning": "神秘"},
    ).status_code == 200
    assert start_quiz(client).status_code == 200


def test_quiz_payload_hides_answers_and_contains_both_rounds(app, client):
    seed_words(client, 4)
    response = start_quiz(client)
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["total_words"] == 4
    assert payload["total_questions"] == 8
    assert len(payload["review_words"]) == 4
    questions = payload["questions"]
    assert [q["round"] for q in questions] == [1, 1, 1, 1, 2, 2, 2, 2]
    for question in questions:
        assert "correct_index" not in question
        assert "answer" not in question
        assert "explain" not in question
        assert len(question["options"]) == 4
        assert len(set(question["options"])) == 4
    # Each word appears once in each round, and every stored key is an option.
    internal = _questions(app, payload["quiz_id"])
    word_ids = [q["word_id"] for q in internal]
    for word_id in set(word_ids):
        assert word_ids.count(word_id) == 2
    for question in internal:
        assert question["options"][question["correct_index"]] == question["answer"]


def test_begin_answer_order_and_feedback(client, app):
    seed_words(client, 3)
    payload = start_quiz(client).get_json()
    quiz_id = payload["quiz_id"]
    assert post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": 0, "option_index": 0}).status_code == 409
    assert post_json(client, f"/api/quiz/{quiz_id}/begin").status_code == 200
    assert post_json(client, f"/api/quiz/{quiz_id}/begin").status_code == 200

    internal = _questions(app, quiz_id)
    assert post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": 1, "option_index": 0}).status_code == 409
    assert post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": 0, "option_index": 99}).status_code == 400
    assert post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": True, "option_index": 0}).status_code == 400

    correct_index = internal[0]["correct_index"]
    response = post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": 0, "option_index": correct_index})
    assert response.status_code == 200
    body = response.get_json()
    assert body["correct"] is True
    assert body["correct_index"] == correct_index
    assert body["answered_count"] == 1
    assert body["correct_count"] == 1
    assert body["answer"] == internal[0]["answer"]
    assert post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": 0, "option_index": 0}).status_code == 409

    wrong_choice = (correct_index + 1) % len(internal[1]["options"])
    response = post_json(client, f"/api/quiz/{quiz_id}/answer", {"index": 1, "option_index": wrong_choice})
    assert response.status_code == 200
    assert response.get_json()["correct"] is False
    assert response.get_json()["correct_count"] == 1


def test_finish_requires_all_answers_and_is_idempotent(app, client):
    seed_words(client, 2)
    payload = start_quiz(client).get_json()
    quiz_id = payload["quiz_id"]
    post_json(client, f"/api/quiz/{quiz_id}/begin")
    assert finish_quiz(client, quiz_id).status_code == 400
    internal = _questions(app, quiz_id)
    post_json(
        client,
        f"/api/quiz/{quiz_id}/answer",
        {"index": 0, "option_index": internal[0]["correct_index"]},
    )
    assert finish_quiz(client, quiz_id).status_code == 400
    for index in range(1, len(internal)):
        post_json(
            client,
            f"/api/quiz/{quiz_id}/answer",
            {"index": index, "option_index": internal[index]["correct_index"]},
        )
    first = finish_quiz(client, quiz_id)
    assert first.status_code == 200
    assert first.get_json()["correct"] == 4
    assert first.get_json()["percent"] == 100
    second = finish_quiz(client, quiz_id)
    assert second.status_code == 200
    assert second.get_json() == first.get_json()
    words = get_word_rows(app)
    assert sum(word["correct"] + word["wrong"] for word in words) == 4
    assert all(word["status"] == "mastered" for word in words)
    assert post_json(
        client, f"/api/quiz/{quiz_id}/answer", {"index": 0, "option_index": 0}
    ).status_code == 409


def test_mastery_needs_both_directions_and_retry_updates_only_wrong_words(app, client):
    seed_words(client, 3)
    words = get_word_rows(app)
    target = words[1]
    response = start_quiz(client)
    quiz_id = response.get_json()["quiz_id"]
    answer_quiz(client, app, quiz_id, wrong_word_ids={target["id"]})
    result = finish_quiz(client, quiz_id).get_json()
    assert result["correct"] == 4
    assert result["total"] == 6
    assert result["wrong_ids"] == [target["id"]]
    assert [item["word"] for item in result["wrong_words"]] == [target["word"]]

    after = {word["id"]: word for word in get_word_rows(app)}
    assert after[words[0]["id"]]["status"] == "mastered"
    assert after[words[2]["id"]]["status"] == "mastered"
    assert after[target["id"]]["status"] == "learning"
    records = client.get("/api/records").get_json()
    assert records["stats"]["completed_days"] == 1
    assert records["history"][0]["score"] == {"correct": 4, "total": 6}

    retry = start_quiz(client, "retry", quiz_id)
    assert retry.status_code == 200
    retry_data = retry.get_json()
    assert retry_data["mode"] == "retry"
    assert [word["id"] for word in retry_data["review_words"]] == [target["id"]]
    assert retry_data["total_questions"] == 2
    answer_quiz(client, app, retry_data["quiz_id"])
    retry_result = finish_quiz(client, retry_data["quiz_id"]).get_json()
    assert retry_result["mode"] == "retry"
    assert retry_result["correct"] == 2

    final = {word["id"]: word for word in get_word_rows(app)}
    assert final[target["id"]]["status"] == "mastered"
    assert client.get("/api/records").get_json()["history"][0]["score"] == {
        "correct": 4,
        "total": 6,
    }
    assert start_quiz(client, "retry", retry_data["quiz_id"]).status_code == 409


def test_retry_requires_finished_source_with_wrong_words(client):
    seed_words(client, 2)
    quiz_id = start_quiz(client).get_json()["quiz_id"]
    assert start_quiz(client, "retry").status_code == 400
    assert start_quiz(client, "retry", "missing").status_code == 404
    assert start_quiz(client, "retry", quiz_id).status_code == 409
    answer_quiz(client, client.application, quiz_id)
    finish_quiz(client, quiz_id)
    completed = finish_quiz(client, quiz_id)
    assert completed.status_code == 200
    response = start_quiz(client, "retry", quiz_id)
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "no_wrong_words"


def test_completed_day_advances_and_all_done_state(client):
    seed_words(client, 2)
    quiz_id = start_quiz(client).get_json()["quiz_id"]
    answer_quiz(client, client.application, quiz_id)
    finish_quiz(client, quiz_id)
    today = client.get("/api/today").get_json()
    assert today["all_done"] is True
    assert today["day"] is None
    blocked = start_quiz(client)
    assert blocked.status_code == 409
    assert blocked.get_json()["error"]["code"] == "all_done"


def test_two_words_give_two_options_each_and_duplicate_meaning_never_duplicates(client, app):
    seed_words(client, 2)
    payload = start_quiz(client).get_json()
    internal = _questions(app, payload["quiz_id"])
    for question in internal:
        assert len(question["options"]) == 2
        assert len(set(question["options"])) == 2


def test_duplicate_answers_are_rejected_and_result_finish_times_are_safe(client, app):
    post_json(
        client,
        "/api/import",
        {
            "entries": [
                {"word": "sameness", "pos": "n.", "meaning": "相同释义"},
                {"word": "similar", "pos": "n.", "meaning": "相同释义"},
                {"word": "other", "pos": "n.", "meaning": "另一个"},
            ],
            "mode": "append",
        },
    )
    payload = start_quiz(client).get_json()
    internal = _questions(app, payload["quiz_id"])
    for question in internal:
        texts = question["options"]
        assert len(set(texts)) == len(texts)
        assert question["options"][question["correct_index"]] == question["answer"]
    # Retrying wrong words from a completely correct quiz has nothing to retry.
    answer_quiz(client, app, payload["quiz_id"])
    finished = finish_quiz(client, payload["quiz_id"]).get_json()
    assert finished["wrong_ids"] == []
    assert finished["elapsed"] >= 0
