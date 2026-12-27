# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import random
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wordstep import create_app  # noqa: E402
from tests.fakes import FakeAIProvider  # noqa: E402

WRITE_HEADERS = {"X-Requested-With": "Wordstep"}


@pytest.fixture
def fake_ai():
    return FakeAIProvider()


@pytest.fixture
def app(tmp_path, fake_ai):
    application = create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "test.sqlite"),
            "AI_PROVIDER": fake_ai,
            "QUIZ_RNG_FACTORY": lambda: random.Random(20261227),
        }
    )
    application.config["TEST_FAKE_AI"] = fake_ai
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def post_json(client, path, payload=None):
    return client.post(path, json={} if payload is None else payload, headers=WRITE_HEADERS)


def put_json(client, path, payload):
    return client.put(path, json=payload, headers=WRITE_HEADERS)


def delete(client, path):
    return client.delete(path, headers=WRITE_HEADERS)


def import_words(client, entries, mode="append"):
    return post_json(client, "/api/import", {"entries": entries, "mode": mode})


def alphabet_word(index):
    """Return a unique word made only of letters (digits are not valid words)."""
    letters = []
    number = int(index)
    while True:
        letters.append(chr(ord("a") + number % 26))
        number = number // 26 - 1
        if number < 0:
            break
    return "word" + "".join(reversed(letters))


def seed_words(client, count=4, *, missing_pos=False, missing_meaning=False, offset=0):
    entries = []
    for i in range(count):
        entries.append(
            {
                "word": alphabet_word(offset + i),
                "pos": "" if missing_pos else "n.",
                "meaning": "" if missing_meaning else f"释义{i + 1}",
                "phonetic": "",
            }
        )
    response = import_words(client, entries)
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def get_quiz_row(app, quiz_id):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    try:
        row = connection.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def get_word_rows(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute("SELECT * FROM words ORDER BY id").fetchall()]
    finally:
        connection.close()


def start_quiz(client, mode="main", source_quiz_id=None):
    body = {"mode": mode}
    if source_quiz_id:
        body["source_quiz_id"] = source_quiz_id
    return post_json(client, "/api/quiz/start", body)


def answer_quiz(client, app, quiz_id, wrong_word_ids=None, *, begin=True):
    """Answer every question.  Words in wrong_word_ids get one wrong answer."""
    wrong_word_ids = set(wrong_word_ids or [])
    if begin:
        response = post_json(client, f"/api/quiz/{quiz_id}/begin")
        assert response.status_code == 200, response.get_json()
    row = get_quiz_row(app, quiz_id)
    questions = json.loads(row["questions"])
    results = []
    for index, question in enumerate(questions):
        correct = int(question["correct_index"])
        if int(question["word_id"]) in wrong_word_ids:
            option_index = (correct + 1) % len(question["options"])
        else:
            option_index = correct
        response = post_json(
            client,
            f"/api/quiz/{quiz_id}/answer",
            {"index": index, "option_index": option_index},
        )
        assert response.status_code == 200, response.get_json()
        results.append(response.get_json())
    return results


def finish_quiz(client, quiz_id):
    return post_json(client, f"/api/quiz/{quiz_id}/finish")
