# -*- coding: utf-8 -*-
"""Two-way multiple-choice quizzes, server-side grading and mastery updates."""
from __future__ import annotations

import json
import random
import uuid
from typing import Any

from . import store
from .errors import ApiError

DIRECTIONS = ("en-zh", "zh-en")


def _shuffled(items: list[Any], rng: random.Random) -> list[Any]:
    result = list(items)
    rng.shuffle(result)
    return result


def build_questions(
    word_ids: list[int], all_words: list[dict[str, Any]], rng: random.Random | None = None
) -> list[dict[str, Any]]:
    """Build two shuffled rounds.  A wrong answer must never equal the key."""
    rng = rng or random.Random()
    word_map = {int(word["id"]): word for word in all_words}
    words = [word_map[word_id] for word_id in word_ids if word_id in word_map]
    words = [word for word in words if store.clean_spaces(word.get("meaning"))]
    pool = [word for word in all_words if store.clean_spaces(word.get("meaning"))]
    if not words:
        return []

    questions: list[dict[str, Any]] = []
    for direction in DIRECTIONS:
        en_to_zh = direction == "en-zh"
        for word in _shuffled(words, rng):
            answer = word["meaning"] if en_to_zh else word["word"]
            seen = {answer.lower()}
            candidates: list[str] = []
            for other in pool:
                if int(other["id"]) == int(word["id"]):
                    continue
                text = other["meaning"] if en_to_zh else other["word"]
                key = text.lower()
                if not text or key in seen:
                    continue
                seen.add(key)
                candidates.append(text)
            distractors = _shuffled(candidates, rng)[:3]
            options = _shuffled([answer] + distractors, rng)
            questions.append(
                {
                    "word_id": int(word["id"]),
                    "direction": direction,
                    "round": 1 if en_to_zh else 2,
                    "prompt": word["word"] if en_to_zh else word["meaning"],
                    "sub": word.get("phonetic", "") if en_to_zh else "",
                    "options": options,
                    "answer": answer,
                    "correct_index": options.index(answer),
                    "explain": f"{word['word']} — {word['meaning']}",
                }
            )
    return questions


def public_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "index": index,
            "round": question["round"],
            "direction": question["direction"],
            "prompt": question["prompt"],
            "sub": question.get("sub", ""),
            "options": list(question["options"]),
        }
        for index, question in enumerate(questions)
    ]


def _load_quiz(db, quiz_id: str):
    row = db.execute("SELECT * FROM quizzes WHERE id = ?", (str(quiz_id),)).fetchone()
    if not row:
        raise ApiError("找不到这次测验，可能已经过期", 404, "quiz_not_found")
    return row


def _quiz_payload(row) -> dict[str, Any]:
    try:
        questions = json.loads(row["questions"])
        answers = json.loads(row["answers"] or "[]")
        review_ids = json.loads(row["review_word_ids"])
    except Exception:  # noqa: BLE001
        raise ApiError("测验数据损坏，请重新开始", 409, "quiz_corrupt") from None
    result = json.loads(row["result"]) if row["result"] else None
    return {
        "row": row,
        "questions": questions,
        "answers": answers,
        "review_ids": review_ids,
        "result": result,
    }


def start_quiz(
    db,
    mode: str,
    *,
    source_quiz_id: str | None = None,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    if mode not in {"main", "retry"}:
        raise ApiError("测验类型不正确", 400, "invalid_quiz_mode")

    if mode == "main":
        day = store.ensure_day(db)
        if day is None:
            if db.execute("SELECT 1 FROM words LIMIT 1").fetchone() is not None:
                raise ApiError("所有单词都已经排进学习计划了，可以导入新词表", 409, "all_done")
            raise ApiError("词库还是空的，请先导入词表", 409, "empty_library")
        target_ids = [word["id"] for word in store.day_words(db, day["id"])]
        missing = [
            word for word in store.day_words(db, day["id"]) if not store.clean_spaces(word["meaning"])
        ]
        if missing:
            raise ApiError(
                f"有 {len(missing)} 个单词缺少释义，请先补全", 409, "missing_meaning"
            )
        day_id = int(day["id"])
        day_number = int(day["number"])
        source_quiz_id = None
    else:
        if not source_quiz_id:
            raise ApiError("缺少要重练的来源测验", 400, "missing_source_quiz")
        source = _load_quiz(db, source_quiz_id)
        source_data = _quiz_payload(source)
        if not source_data["row"]["result"]:
            raise ApiError("来源测验还没有完成", 409, "quiz_not_finished")
        source_result = source_data["result"] or {}
        target_ids = [int(value) for value in source_result.get("wrong_ids", [])]
        if not target_ids:
            raise ApiError("这次测验没有错词需要重练", 409, "no_wrong_words")
        target_ids = list(dict.fromkeys(target_ids))
        day_id = source_data["row"]["day_id"]
        day = store._day_row(db, day_id) if day_id is not None else None
        if day is None:
            raise ApiError("原来的学习计划已经变更，请重新开始测验", 409, "plan_changed")
        day_number = int(day["number"])
        missing = [
            word for word in store.words_by_ids(db, target_ids) if not store.clean_spaces(word["meaning"])
        ]
        if missing:
            raise ApiError("错词中有缺失释义的单词，请先补全", 409, "missing_meaning")

    all_words = store.all_words(db)
    questions = build_questions(target_ids, all_words, rng)
    if not questions:
        raise ApiError("这些单词缺少释义，暂时无法生成题目", 409, "missing_meaning")

    review_words = store.words_by_ids(db, target_ids)
    quiz_id = uuid.uuid4().hex
    db.execute(
        "INSERT INTO quizzes (id, mode, day_id, source_quiz_id, review_word_ids, questions, "
        "answers, total) VALUES (?, ?, ?, ?, ?, ?, '[]', ?)",
        (
            quiz_id,
            mode,
            day_id,
            source_quiz_id,
            json.dumps(target_ids),
            json.dumps(questions, ensure_ascii=False),
            len(questions),
        ),
    )
    db.commit()
    return {
        "quiz_id": quiz_id,
        "mode": mode,
        "day_id": day_id,
        "day_number": day_number,
        "review_words": review_words,
        "total_questions": len(questions),
        "total_words": len(review_words),
        "questions": public_questions(questions),
    }


def begin_quiz(db, quiz_id: str) -> dict[str, Any]:
    row = _load_quiz(db, quiz_id)
    if row["finished_at"] is not None:
        raise ApiError("这次测验已经结束", 409, "quiz_finished")
    started_at = row["started_at"]
    if started_at is None:
        started_at = store.now_ms()
        db.execute("UPDATE quizzes SET started_at = ? WHERE id = ?", (started_at, quiz_id))
        db.commit()
    return {"quiz_id": quiz_id, "started_at": int(started_at)}


def answer_quiz(db, quiz_id: str, index: Any, option_index: Any) -> dict[str, Any]:
    if isinstance(index, bool) or isinstance(option_index, bool):
        raise ApiError("答案格式不正确", 400, "invalid_answer")
    try:
        index = int(index)
        option_index = int(option_index)
    except (TypeError, ValueError):
        raise ApiError("答案格式不正确", 400, "invalid_answer") from None
    row = _load_quiz(db, quiz_id)
    data = _quiz_payload(row)
    if row["finished_at"] is not None:
        raise ApiError("这次测验已经结束", 409, "quiz_finished")
    if row["started_at"] is None:
        raise ApiError("请先开始测验", 409, "quiz_not_started")
    answers = data["answers"]
    if index != len(answers):
        raise ApiError("题目顺序异常，请刷新后重新开始", 409, "out_of_order_answer")
    questions = data["questions"]
    if index < 0 or index >= len(questions):
        raise ApiError("题目编号超出范围", 400, "invalid_question_index")
    question = questions[index]
    options = question["options"]
    if option_index < 0 or option_index >= len(options):
        raise ApiError("选项不存在", 400, "invalid_option_index")

    correct = option_index == int(question["correct_index"])
    answers.append(
        {
            "index": index,
            "option_index": option_index,
            "correct": correct,
        }
    )
    db.execute(
        "UPDATE quizzes SET answers = ? WHERE id = ?",
        (json.dumps(answers, ensure_ascii=False), quiz_id),
    )
    db.commit()
    return {
        "correct": correct,
        "correct_index": int(question["correct_index"]),
        "answer": question["answer"],
        "explain": question["explain"],
        "answered_count": len(answers),
        "correct_count": sum(1 for answer in answers if answer["correct"]),
        "total": len(questions),
    }


def finish_quiz(db, quiz_id: str) -> dict[str, Any]:
    row = _load_quiz(db, quiz_id)
    data = _quiz_payload(row)
    if row["finished_at"] is not None:
        if data["result"]:
            return data["result"]
        raise ApiError("这次测验已经结束", 409, "quiz_finished")

    questions = data["questions"]
    answers = data["answers"]
    if row["started_at"] is None:
        raise ApiError("请先开始测验", 409, "quiz_not_started")
    if len(answers) != len(questions):
        raise ApiError("还有题目没有作答，完成后才能交卷", 400, "quiz_incomplete")

    mode = row["mode"]
    day_id = row["day_id"]
    day = store._day_row(db, day_id) if day_id is not None else None
    if day_id is not None and day is None:
        raise ApiError("学习计划已经变更，请重新开始测验", 409, "plan_changed")
    if mode == "main" and day is not None and day["completed_at"] is not None:
        raise ApiError("这一天的测验已经完成了", 409, "day_already_completed")

    correct_count = 0
    grouped: dict[int, dict[str, int]] = {}
    wrong_word_ids: list[int] = []
    for position, question in enumerate(questions):
        answer = answers[position] if position < len(answers) else {}
        is_correct = int(answer.get("option_index", -1)) == int(question["correct_index"])
        if is_correct:
            correct_count += 1
        word_id = int(question["word_id"])
        group = grouped.setdefault(word_id, {"correct": 0, "wrong": 0})
        if is_correct:
            group["correct"] += 1
        else:
            group["wrong"] += 1
            if word_id not in wrong_word_ids:
                wrong_word_ids.append(word_id)
    total = len(questions)
    finished_at = store.now_ms()
    elapsed = max(0, int(round((finished_at - int(row["started_at"])) / 1000)))
    percent = int(round(correct_count * 100 / total)) if total else 0

    try:
        for word_id, group in grouped.items():
            word = store.get_word(db, word_id)
            if not word:
                continue
            status = "mastered" if group["wrong"] == 0 else "learning"
            db.execute(
                "UPDATE words SET correct = correct + ?, wrong = wrong + ?, status = ?, "
                "last_seen = ? WHERE id = ?",
                (group["correct"], group["wrong"], status, finished_at, word_id),
            )
        if mode == "main" and day is not None:
            db.execute(
                "UPDATE days SET completed_at = ?, score_correct = ?, score_total = ?, "
                "wrong_ids = ? WHERE id = ?",
                (
                    finished_at,
                    correct_count,
                    total,
                    json.dumps(wrong_word_ids),
                    int(day["id"]),
                ),
            )
        elif mode == "retry" and day is not None:
            db.execute(
                "UPDATE days SET retry_correct = ?, retry_total = ?, retry_at = ? WHERE id = ?",
                (correct_count, total, finished_at, int(day["id"])),
            )

        wrong_words = []
        for word_id in wrong_word_ids:
            word = store.get_word(db, word_id)
            if word:
                wrong_words.append(
                    {"id": word["id"], "word": word["word"], "meaning": word["meaning"]}
                )
        result = {
            "quiz_id": quiz_id,
            "mode": mode,
            "day_id": day_id,
            "day_number": int(day["number"]) if day is not None else None,
            "correct": correct_count,
            "total": total,
            "wrong_count": len(wrong_word_ids),
            "wrong_ids": wrong_word_ids,
            "wrong_words": wrong_words,
            "elapsed": elapsed,
            "percent": percent,
        }
        db.execute(
            "UPDATE quizzes SET finished_at = ?, correct = ?, total = ?, result = ? WHERE id = ?",
            (finished_at, correct_count, total, json.dumps(result, ensure_ascii=False), quiz_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return result
