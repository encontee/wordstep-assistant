# -*- coding: utf-8 -*-
"""Words, daily plan, records and backup logic.

This module deliberately knows nothing about HTTP or LLM calls.  Routes call
these functions with a SQLite connection; tests can exercise them directly.
"""
from __future__ import annotations

import json
import math
import time
from typing import Any

from .errors import ApiError
from .parser import clean_meaning, clean_spaces, normalize_phonetic, normalize_pos, valid_word

DEFAULT_DAILY_GOAL = 30
MAX_WORDS = 3000
MAX_IMPORT_ENTRIES = 2000
MAX_DAYS = 10000
VALID_FILTERS = {"all", "new", "learning", "mastered", "missing"}
VALID_STATUS = {"new", "learning", "mastered"}


def now_ms() -> int:
    return int(time.time() * 1000)


def normalize_key(word: str) -> str:
    return clean_spaces(word).lower()


def clamp_goal(value: Any) -> int:
    if isinstance(value, bool):
        raise ApiError("每日数量必须是 1–100 的整数", 400, "invalid_daily_goal")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError("每日数量必须是 1–100 的整数", 400, "invalid_daily_goal") from None
    # Reject fractional values such as 30.5 from JSON.
    try:
        if float(value) != number:
            raise ApiError("每日数量必须是 1–100 的整数", 400, "invalid_daily_goal")
    except (TypeError, ValueError):
        pass
    if not 1 <= number <= 100:
        raise ApiError("每日数量必须是 1–100 的整数", 400, "invalid_daily_goal")
    return number


def word_from_row(row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "word": row["word"],
        "phonetic": row["phonetic"],
        "pos": row["pos"],
        "meaning": row["meaning"],
        "status": row["status"],
        "correct": int(row["correct"]),
        "wrong": int(row["wrong"]),
        "created_at": int(row["created_at"]),
        "last_seen": int(row["last_seen"]) if row["last_seen"] is not None else None,
    }


def _get_setting(db, key: str, default: str) -> str:
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def _set_setting(db, key: str, value: str) -> None:
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_daily_goal(db) -> int:
    raw = _get_setting(db, "daily_goal", str(DEFAULT_DAILY_GOAL))
    try:
        goal = int(raw)
    except (TypeError, ValueError):
        goal = DEFAULT_DAILY_GOAL
    return min(100, max(1, goal))


def all_words(db) -> list[dict[str, Any]]:
    rows = db.execute("SELECT * FROM words ORDER BY id").fetchall()
    return [word_from_row(row) for row in rows]


def get_word(db, word_id: int) -> dict[str, Any] | None:
    row = db.execute("SELECT * FROM words WHERE id = ?", (int(word_id),)).fetchone()
    return word_from_row(row) if row else None


def _word_by_key(db, key: str):
    return db.execute("SELECT * FROM words WHERE word_key = ?", (key,)).fetchone()


def _day_row(db, day_id: int):
    return db.execute("SELECT * FROM days WHERE id = ?", (int(day_id),)).fetchone()


def _day_word_ids(db, day_id: int) -> list[int]:
    rows = db.execute(
        "SELECT word_id FROM day_words WHERE day_id = ? ORDER BY position, word_id",
        (int(day_id),),
    ).fetchall()
    return [int(row["word_id"]) for row in rows]


def day_words(db, day_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT w.* FROM day_words dw JOIN words w ON w.id = dw.word_id "
        "WHERE dw.day_id = ? ORDER BY dw.position, dw.word_id",
        (int(day_id),),
    ).fetchall()
    return [word_from_row(row) for row in rows]


def day_from_row(db, row) -> dict[str, Any]:
    score = None
    if row["score_total"] is not None:
        score = {"correct": int(row["score_correct"] or 0), "total": int(row["score_total"])}
    try:
        wrong_ids = [int(value) for value in json.loads(row["wrong_ids"] or "[]")]
    except Exception:  # noqa: BLE001 - old or damaged data should not break the page
        wrong_ids = []
    return {
        "id": int(row["id"]),
        "number": int(row["number"]),
        "created_at": int(row["created_at"]),
        "completed_at": int(row["completed_at"]) if row["completed_at"] is not None else None,
        "score": score,
        "wrong_ids": wrong_ids,
        "word_ids": _day_word_ids(db, row["id"]),
    }


def current_day(db):
    row = db.execute(
        "SELECT * FROM days WHERE completed_at IS NULL ORDER BY number, id LIMIT 1"
    ).fetchone()
    return row


def unassigned_words(db) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT w.* FROM words w WHERE NOT EXISTS "
        "(SELECT 1 FROM day_words dw WHERE dw.word_id = w.id) ORDER BY w.id"
    ).fetchall()
    return [word_from_row(row) for row in rows]


def unassigned_count(db) -> int:
    row = db.execute(
        "SELECT COUNT(*) AS c FROM words w WHERE NOT EXISTS "
        "(SELECT 1 FROM day_words dw WHERE dw.word_id = w.id)"
    ).fetchone()
    return int(row["c"])


def _clean_empty_incomplete_days(db) -> None:
    empty = db.execute(
        "SELECT d.id FROM days d WHERE d.completed_at IS NULL AND NOT EXISTS "
        "(SELECT 1 FROM day_words dw WHERE dw.day_id = d.id)"
    ).fetchall()
    for row in empty:
        db.execute("DELETE FROM quizzes WHERE day_id = ?", (row["id"],))
        db.execute("DELETE FROM days WHERE id = ?", (row["id"],))


def ensure_day(db):
    """Return the first unfinished day, creating one from unassigned words if needed."""
    _clean_empty_incomplete_days(db)
    row = current_day(db)
    if row is not None:
        db.commit()
        return row

    pool = unassigned_words(db)
    if not pool:
        db.commit()
        return None

    max_row = db.execute("SELECT COALESCE(MAX(number), 0) AS n FROM days").fetchone()
    number = int(max_row["n"]) + 1
    goal = get_daily_goal(db)
    chosen = pool[:goal]
    cursor = db.execute(
        "INSERT INTO days (number, created_at) VALUES (?, ?)",
        (number, now_ms()),
    )
    day_id = int(cursor.lastrowid)
    for position, word in enumerate(chosen):
        db.execute(
            "INSERT INTO day_words (day_id, word_id, position) VALUES (?, ?, ?)",
            (day_id, word["id"], position),
        )
    db.commit()
    return _day_row(db, day_id)


def set_daily_goal(db, value: Any) -> int:
    goal = clamp_goal(value)
    old = get_daily_goal(db)
    if goal == old:
        return goal
    _set_setting(db, "daily_goal", str(goal))
    removed_days = db.execute(
        "SELECT id FROM days WHERE completed_at IS NULL"
    ).fetchall()
    for row in removed_days:
        db.execute("DELETE FROM quizzes WHERE day_id = ?", (row["id"],))
    db.execute("DELETE FROM days WHERE completed_at IS NULL")
    db.commit()
    ensure_day(db)
    return goal


def daily_stats(db) -> dict[str, Any]:
    word_rows = db.execute(
        "SELECT status, correct, wrong, pos, meaning FROM words"
    ).fetchall()
    total = len(word_rows)
    mastered = sum(1 for row in word_rows if row["status"] == "mastered")
    learning = sum(1 for row in word_rows if row["status"] == "learning")
    fresh = total - mastered - learning
    correct = sum(int(row["correct"]) for row in word_rows)
    wrong = sum(int(row["wrong"]) for row in word_rows)
    missing_pos = sum(1 for row in word_rows if not row["pos"])
    missing_meaning = sum(1 for row in word_rows if not row["meaning"])
    missing_total = sum(1 for row in word_rows if not row["pos"] or not row["meaning"])

    completed = db.execute(
        "SELECT COUNT(*) AS c FROM days WHERE completed_at IS NOT NULL"
    ).fetchone()["c"]
    incomplete = db.execute(
        "SELECT COUNT(*) AS c FROM days WHERE completed_at IS NULL"
    ).fetchone()["c"]
    unassigned = unassigned_count(db)
    goal = get_daily_goal(db)
    estimate_days = int(completed) + int(incomplete) + math.ceil(unassigned / goal) if total else 0
    answered = correct + wrong
    accuracy_percent = round(correct * 100 / answered) if answered else None
    return {
        "total": total,
        "mastered": mastered,
        "learning": learning,
        "new": fresh,
        "correct": correct,
        "wrong": wrong,
        "accuracy": {
            "correct": correct,
            "total": answered,
            "percent": accuracy_percent,
        },
        "unassigned": unassigned,
        "completed_days": int(completed),
        "estimate_days": estimate_days,
        "missing_total": missing_total,
        "missing_pos": missing_pos,
        "missing_meaning": missing_meaning,
    }


def day_payload(db, row) -> dict[str, Any] | None:
    if row is None:
        return None
    return day_from_row(db, row)


def today_payload(db) -> dict[str, Any]:
    has_words = db.execute("SELECT 1 FROM words LIMIT 1").fetchone() is not None
    row = ensure_day(db) if has_words else None
    goal = get_daily_goal(db)
    stats = daily_stats(db)
    day = day_payload(db, row) if row is not None else None
    words = day_words(db, row["id"]) if row is not None else []
    return {
        "has_words": has_words,
        "all_done": bool(has_words and row is None),
        "day": day,
        "words": words,
        "stats": stats,
        "plan": {
            "daily_goal": goal,
            "unassigned": stats["unassigned"],
            "estimate_days": stats["estimate_days"],
        },
        "settings": {"daily_goal": goal},
    }


def library_payload(db, *, search: str = "", filter_name: str = "all", page: int = 1,
                    page_size: int = 50) -> dict[str, Any]:
    search = clean_spaces(search)[:100]
    filter_name = filter_name if filter_name in VALID_FILTERS else "all"
    page = max(1, int(page))
    page_size = max(1, min(100, int(page_size)))

    where: list[str] = []
    params: list[Any] = []
    if filter_name in {"new", "learning", "mastered"}:
        where.append("status = ?")
        params.append(filter_name)
    elif filter_name == "missing":
        where.append("(pos = '' OR meaning = '')")
    if search:
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append(
            "(LOWER(word) LIKE ? ESCAPE '\\' OR meaning LIKE ? ESCAPE '\\' "
            "OR LOWER(pos) LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])

    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total_all = int(db.execute("SELECT COUNT(*) AS c FROM words").fetchone()["c"])
    missing_all = int(
        db.execute("SELECT COUNT(*) AS c FROM words WHERE pos = '' OR meaning = ''").fetchone()["c"]
    )
    filtered = int(
        db.execute("SELECT COUNT(*) AS c FROM words" + clause, params).fetchone()["c"]
    )
    pages = max(1, math.ceil(filtered / page_size))
    page = min(page, pages)
    offset = (page - 1) * page_size
    rows = db.execute(
        "SELECT * FROM words" + clause + " ORDER BY id LIMIT ? OFFSET ?",
        params + [page_size, offset],
    ).fetchall()
    return {
        "items": [word_from_row(row) for row in rows],
        "total_words": total_all,
        "missing_words": missing_all,
        "filtered_total": filtered,
        "page": page,
        "pages": pages,
        "page_size": page_size,
    }


def _validate_text(value: Any, field: str, max_length: int, *, allow_empty: bool = True) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ApiError(f"{field}必须是文本", 400, "invalid_field")
    value = value.strip()
    if len(value) > max_length:
        raise ApiError(f"{field}不能超过 {max_length} 个字符", 400, "field_too_long")
    if not allow_empty and not value:
        raise ApiError(f"{field}不能为空", 400, "missing_field")
    return value


def normalize_word_fields(data: dict[str, Any], *, strict: bool = True) -> dict[str, str]:
    if not isinstance(data, dict):
        raise ApiError("请求体必须是对象", 400, "invalid_json")
    word = _validate_text(data.get("word"), "单词", 80, allow_empty=False)
    word = clean_spaces(word)
    if not valid_word(word):
        raise ApiError("请输入有效的英文单词或短语（最多 80 个字符）", 400, "invalid_word")
    phonetic = _validate_text(data.get("phonetic", ""), "音标", 60)
    pos = _validate_text(data.get("pos", ""), "词性", 24)
    meaning_raw = _validate_text(data.get("meaning", ""), "释义", 500)
    if strict:
        phonetic = normalize_phonetic(phonetic)
        pos = normalize_pos(pos)
        meaning = clean_meaning(meaning_raw)
    else:
        phonetic = normalize_phonetic(phonetic)[:60]
        pos = normalize_pos(pos)[:24]
        meaning = clean_meaning(meaning_raw)[:500]
    return {"word": word, "phonetic": phonetic, "pos": pos, "meaning": meaning}


def add_word(db, data: dict[str, Any]) -> dict[str, Any]:
    fields = normalize_word_fields(data)
    if db.execute("SELECT COUNT(*) AS c FROM words").fetchone()["c"] >= MAX_WORDS:
        raise ApiError(f"词库最多保留 {MAX_WORDS} 个单词", 409, "library_full")
    key = normalize_key(fields["word"])
    if _word_by_key(db, key):
        raise ApiError("词库中已经有这个单词了", 409, "duplicate_word")
    cursor = db.execute(
        "INSERT INTO words (word, word_key, phonetic, pos, meaning, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (fields["word"], key, fields["phonetic"], fields["pos"], fields["meaning"], now_ms()),
    )
    db.commit()
    return get_word(db, int(cursor.lastrowid))


def update_word(db, word_id: int, data: dict[str, Any]) -> dict[str, Any]:
    existing = get_word(db, word_id)
    if not existing:
        raise ApiError("找不到这个单词", 404, "word_not_found")
    fields = normalize_word_fields(data)
    key = normalize_key(fields["word"])
    clash = db.execute(
        "SELECT id FROM words WHERE word_key = ? AND id != ?", (key, int(word_id))
    ).fetchone()
    if clash:
        raise ApiError("词库中已经有这个单词了", 409, "duplicate_word")
    db.execute(
        "UPDATE words SET word = ?, word_key = ?, phonetic = ?, pos = ?, meaning = ? WHERE id = ?",
        (fields["word"], key, fields["phonetic"], fields["pos"], fields["meaning"], int(word_id)),
    )
    db.commit()
    return get_word(db, word_id)


def delete_word(db, word_id: int) -> None:
    word = get_word(db, word_id)
    if not word:
        raise ApiError("找不到这个单词", 404, "word_not_found")
    affected = [
        int(row["day_id"])
        for row in db.execute("SELECT day_id FROM day_words WHERE word_id = ?", (int(word_id),)).fetchall()
    ]
    db.execute("DELETE FROM words WHERE id = ?", (int(word_id),))
    for day_id in affected:
        count = db.execute(
            "SELECT COUNT(*) AS c FROM day_words WHERE day_id = ?", (day_id,)
        ).fetchone()["c"]
        row = _day_row(db, day_id)
        if count == 0:
            db.execute("DELETE FROM quizzes WHERE day_id = ?", (day_id,))
            db.execute("DELETE FROM days WHERE id = ?", (day_id,))
        elif row is not None:
            try:
                wrong_ids = [
                    int(value)
                    for value in json.loads(row["wrong_ids"] or "[]")
                    if int(value) != int(word_id)
                ]
            except Exception:  # noqa: BLE001
                wrong_ids = []
            db.execute("UPDATE days SET wrong_ids = ? WHERE id = ?", (json.dumps(wrong_ids), day_id))
    db.commit()
    if db.execute("SELECT 1 FROM words LIMIT 1").fetchone() is not None:
        ensure_day(db)


def clear_all(db) -> None:
    db.execute("DELETE FROM quizzes")
    db.execute("DELETE FROM day_words")
    db.execute("DELETE FROM days")
    db.execute("DELETE FROM words")
    _set_setting(db, "daily_goal", str(DEFAULT_DAILY_GOAL))
    db.commit()


def reset_all(db) -> None:
    clear_all(db)


def _entry_for_import(entry: Any) -> dict[str, str] | None:
    if not isinstance(entry, dict):
        return None
    try:
        fields = normalize_word_fields(
            {
                "word": entry.get("word"),
                "phonetic": entry.get("phonetic", ""),
                "pos": entry.get("pos", ""),
                "meaning": entry.get("meaning", ""),
            },
            strict=False,
        )
    except ApiError:
        return None
    return fields


def apply_import(db, entries: Any, mode: str = "append") -> dict[str, Any]:
    if mode not in {"append", "replace"}:
        raise ApiError("导入方式只能是追加或替换", 400, "invalid_import_mode")
    if not isinstance(entries, list):
        raise ApiError("词条列表格式不正确", 400, "invalid_entries")
    if len(entries) > MAX_IMPORT_ENTRIES:
        raise ApiError(f"单次最多导入 {MAX_IMPORT_ENTRIES} 个单词", 400, "too_many_entries")
    if not entries:
        raise ApiError("没有可以导入的单词", 400, "empty_entries")

    incoming: list[dict[str, str]] = []
    invalid = 0
    seen: dict[str, dict[str, str]] = {}
    for raw in entries:
        fields = _entry_for_import(raw)
        if not fields:
            invalid += 1
            continue
        key = normalize_key(fields["word"])
        if key in seen:
            existing = seen[key]
            if not existing["phonetic"] and fields["phonetic"]:
                existing["phonetic"] = fields["phonetic"]
            if not existing["pos"] and fields["pos"]:
                existing["pos"] = fields["pos"]
            if fields["meaning"] and not existing["meaning"]:
                existing["meaning"] = fields["meaning"]
            elif fields["meaning"] and fields["meaning"] not in existing["meaning"]:
                existing["meaning"] = clean_meaning(existing["meaning"] + "；" + fields["meaning"])
            continue
        seen[key] = fields
        incoming.append(fields)
    if not incoming:
        raise ApiError("没有有效的单词可以导入", 400, "no_valid_entries")

    added = merged = skipped = 0
    truncated = False
    try:
        if mode == "replace":
            db.execute("DELETE FROM quizzes")
            db.execute("DELETE FROM day_words")
            db.execute("DELETE FROM days")
            db.execute("DELETE FROM words")

        existing_rows = db.execute("SELECT * FROM words").fetchall()
        existing = {row["word_key"]: row for row in existing_rows}
        total = len(existing)
        for entry in incoming:
            key = normalize_key(entry["word"])
            old = existing.get(key)
            if old is not None:
                merged += 1
                new_phonetic = old["phonetic"] or entry["phonetic"]
                new_pos = old["pos"] or entry["pos"]
                new_meaning = old["meaning"] or entry["meaning"]
                if (new_phonetic, new_pos, new_meaning) != (
                    old["phonetic"], old["pos"], old["meaning"]
                ):
                    db.execute(
                        "UPDATE words SET phonetic = ?, pos = ?, meaning = ? WHERE id = ?",
                        (new_phonetic, new_pos, new_meaning, old["id"]),
                    )
                continue
            if total >= MAX_WORDS:
                skipped += 1
                truncated = True
                continue
            cursor = db.execute(
                "INSERT INTO words (word, word_key, phonetic, pos, meaning, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (entry["word"], key, entry["phonetic"], entry["pos"], entry["meaning"], now_ms()),
            )
            existing[key] = db.execute("SELECT * FROM words WHERE id = ?", (cursor.lastrowid,)).fetchone()
            total += 1
            added += 1
        if db.execute("SELECT 1 FROM words LIMIT 1").fetchone() is not None:
            ensure_day(db)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "mode": mode,
        "added": added,
        "merged": merged,
        "skipped": skipped,
        "invalid": invalid,
        "truncated": truncated,
        "total_words": int(db.execute("SELECT COUNT(*) AS c FROM words").fetchone()["c"]),
    }


def records_payload(db) -> dict[str, Any]:
    stats = daily_stats(db)
    rows = db.execute(
        "SELECT * FROM days WHERE completed_at IS NOT NULL ORDER BY completed_at DESC, id DESC"
    ).fetchall()
    history = []
    for row in rows:
        summary = day_from_row(db, row)
        word_count = len(summary["word_ids"])
        total = summary["score"]["total"] if summary["score"] else word_count * 2
        correct = summary["score"]["correct"] if summary["score"] else 0
        history.append(
            {
                "id": summary["id"],
                "number": summary["number"],
                "completed_at": summary["completed_at"],
                "word_count": word_count,
                "score": summary["score"],
                "correct": correct,
                "total": total,
                "wrong_count": len(summary["wrong_ids"]),
            }
        )
    return {"stats": stats, "history": history}


def count_missing(db) -> dict[str, int]:
    row = db.execute(
        "SELECT COUNT(*) AS total, "
        "SUM(CASE WHEN pos = '' THEN 1 ELSE 0 END) AS missing_pos, "
        "SUM(CASE WHEN meaning = '' THEN 1 ELSE 0 END) AS missing_meaning "
        "FROM words WHERE pos = '' OR meaning = ''"
    ).fetchone()
    return {
        "total": int(row["total"] or 0),
        "missing_pos": int(row["missing_pos"] or 0),
        "missing_meaning": int(row["missing_meaning"] or 0),
    }


def missing_words(db, limit: int | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM words WHERE pos = '' OR meaning = '' ORDER BY id"
    params: list[Any] = []
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    return [word_from_row(row) for row in db.execute(sql, params).fetchall()]


def words_by_ids(db, ids: list[int]) -> list[dict[str, Any]]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(f"SELECT * FROM words WHERE id IN ({placeholders})", ids).fetchall()
    by_id = {int(row["id"]): word_from_row(row) for row in rows}
    return [by_id[int(word_id)] for word_id in ids if int(word_id) in by_id]


def export_backup(db) -> dict[str, Any]:
    words = all_words(db)
    days = []
    for row in db.execute("SELECT * FROM days ORDER BY number").fetchall():
        entry = day_from_row(db, row)
        entry.update(
            {
                "word_ids": _day_word_ids(db, row["id"]),
                "wrong_ids": entry["wrong_ids"],
                "retry": {
                    "correct": row["retry_correct"],
                    "total": row["retry_total"],
                    "at": row["retry_at"],
                }
                if row["retry_at"] is not None
                else None,
            }
        )
        days.append(entry)
    return {
        "app": "wordstep",
        "version": 1,
        "exported_at": int(time.time()),
        "words": words,
        "days": days,
        "settings": {"daily_goal": get_daily_goal(db)},
    }


def _int_field(value: Any, field: str, *, allow_none: bool = False) -> int | None:
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ApiError(f"备份文件中的{field}格式不正确", 400, "invalid_backup")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError(f"备份文件中的{field}格式不正确", 400, "invalid_backup") from None
    if isinstance(value, float) and value != number:
        raise ApiError(f"备份文件中的{field}格式不正确", 400, "invalid_backup")
    return number


def import_backup(db, payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("words"), list):
        raise ApiError("这不是词阶的备份文件", 400, "invalid_backup")
    raw_words = payload.get("words")
    raw_days = payload.get("days", [])
    if len(raw_words) > MAX_WORDS:
        raise ApiError("备份文件中的单词数量超过上限", 400, "invalid_backup")
    if not isinstance(raw_days, list) or len(raw_days) > MAX_DAYS:
        raise ApiError("备份文件中的学习计划格式不正确", 400, "invalid_backup")

    prepared_words: list[dict[str, Any]] = []
    id_map: dict[str, int] = {}
    keys_seen: set[str] = set()
    for index, raw in enumerate(raw_words):
        if not isinstance(raw, dict):
            raise ApiError("备份文件中的单词格式不正确", 400, "invalid_backup")
        try:
            fields = normalize_word_fields(raw, strict=False)
        except ApiError:
            raise ApiError("备份文件中的单词格式不正确", 400, "invalid_backup") from None
        key = normalize_key(fields["word"])
        if key in keys_seen:
            raise ApiError("备份文件中有重复的单词", 400, "invalid_backup")
        keys_seen.add(key)
        status = raw.get("status", "new")
        if status not in VALID_STATUS:
            raise ApiError("备份文件中的掌握状态不正确", 400, "invalid_backup")
        correct = _int_field(raw.get("correct", 0), "答对次数")
        wrong = _int_field(raw.get("wrong", 0), "答错次数")
        if correct is None or wrong is None or correct < 0 or wrong < 0:
            raise ApiError("备份文件中的答题统计不正确", 400, "invalid_backup")
        created_at = raw.get("created_at", raw.get("createdAt", now_ms()))
        created_at = _int_field(created_at, "创建时间")
        last_seen = raw.get("last_seen", raw.get("lastSeen"))
        if last_seen is not None:
            last_seen = _int_field(last_seen, "最近学习时间")
        original_id = raw.get("id", index)
        old_key = str(original_id)
        if old_key in id_map:
            raise ApiError("备份文件中的单词编号重复", 400, "invalid_backup")
        id_map[old_key] = len(prepared_words)
        prepared_words.append(
            {
                **fields,
                "word_key": key,
                "status": status,
                "correct": max(0, int(correct or 0)),
                "wrong": max(0, int(wrong or 0)),
                "created_at": int(created_at or now_ms()),
                "last_seen": last_seen,
            }
        )

    prepared_days: list[dict[str, Any]] = []
    assigned: set[int] = set()
    seen_numbers: set[int] = set()
    for raw in raw_days:
        if not isinstance(raw, dict):
            raise ApiError("备份文件中的学习计划格式不正确", 400, "invalid_backup")
        number = _int_field(raw.get("number"), "天数")
        if number is None or number < 1 or number > 9999 or number in seen_numbers:
            raise ApiError("备份文件中的天数不正确", 400, "invalid_backup")
        seen_numbers.add(number)
        created_at = _int_field(raw.get("created_at", raw.get("createdAt", now_ms())), "创建时间")
        completed_at = raw.get("completed_at", raw.get("completedAt"))
        if completed_at is not None:
            completed_at = _int_field(completed_at, "完成时间")
        raw_word_ids = raw.get("word_ids", raw.get("wordIds"))
        if not isinstance(raw_word_ids, list):
            raise ApiError("备份文件中的每日单词列表格式不正确", 400, "invalid_backup")
        mapped_ids: list[int] = []
        for old in raw_word_ids:
            if str(old) not in id_map:
                raise ApiError("备份文件中的学习计划引用了不存在的单词", 400, "invalid_backup")
            new_id = id_map[str(old)]
            if new_id in assigned:
                raise ApiError("备份文件中的单词被重复排进计划", 400, "invalid_backup")
            assigned.add(new_id)
            mapped_ids.append(new_id)
        score = raw.get("score")
        score_correct = score_total = None
        if isinstance(score, dict):
            score_correct = _int_field(score.get("correct", 0), "得分")
            score_total = _int_field(score.get("total", 0), "题目数")
            if score_correct is None or score_total is None or score_correct < 0 or score_total < 0:
                raise ApiError("备份文件中的成绩格式不正确", 400, "invalid_backup")
        raw_wrong_ids = raw.get("wrong_ids", raw.get("wrongIds", []))
        if not isinstance(raw_wrong_ids, list):
            raise ApiError("备份文件中的错词列表格式不正确", 400, "invalid_backup")
        wrong_ids: list[int] = []
        for old in raw_wrong_ids:
            if str(old) in id_map:
                wrong_ids.append(id_map[str(old)])
        retry = raw.get("retry")
        retry_correct = retry_total = retry_at = None
        if isinstance(retry, dict):
            retry_correct = _int_field(retry.get("correct", 0), "重练成绩")
            retry_total = _int_field(retry.get("total", 0), "重练题目数")
            retry_at = _int_field(retry.get("at"), "重练时间", allow_none=True)
        prepared_days.append(
            {
                "number": number,
                "created_at": int(created_at or now_ms()),
                "completed_at": int(completed_at) if completed_at is not None else None,
                "score_correct": score_correct,
                "score_total": score_total,
                "wrong_indexes": wrong_ids,
                "word_indexes": mapped_ids,
                "retry_correct": retry_correct,
                "retry_total": retry_total,
                "retry_at": retry_at,
            }
        )
    raw_settings = payload.get("settings", {})
    if not isinstance(raw_settings, dict):
        raise ApiError("备份文件中的设置格式不正确", 400, "invalid_backup")
    raw_goal = raw_settings.get("daily_goal", raw_settings.get("dailyGoal", DEFAULT_DAILY_GOAL))
    try:
        goal = clamp_goal(raw_goal)
    except ApiError:
        raise ApiError("备份文件中的每日数量不正确", 400, "invalid_backup") from None

    try:
        db.execute("DELETE FROM quizzes")
        db.execute("DELETE FROM day_words")
        db.execute("DELETE FROM days")
        db.execute("DELETE FROM words")
        new_ids: list[int] = []
        for word in prepared_words:
            cursor = db.execute(
                "INSERT INTO words (word, word_key, phonetic, pos, meaning, status, correct, "
                "wrong, created_at, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    word["word"],
                    word["word_key"],
                    word["phonetic"],
                    word["pos"],
                    word["meaning"],
                    word["status"],
                    word["correct"],
                    word["wrong"],
                    word["created_at"],
                    word["last_seen"],
                ),
            )
            new_ids.append(int(cursor.lastrowid))
        for day in prepared_days:
            cursor = db.execute(
                "INSERT INTO days (number, created_at, completed_at, score_correct, score_total, "
                "wrong_ids, retry_correct, retry_total, retry_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    day["number"],
                    day["created_at"],
                    day["completed_at"],
                    day["score_correct"],
                    day["score_total"],
                    "[]",
                    day["retry_correct"],
                    day["retry_total"],
                    day["retry_at"],
                ),
            )
            day_id = int(cursor.lastrowid)
            for position, word_index in enumerate(day["word_indexes"]):
                db.execute(
                    "INSERT INTO day_words (day_id, word_id, position) VALUES (?, ?, ?)",
                    (day_id, new_ids[word_index], position),
                )
            wrong_db_ids = [new_ids[index] for index in day["wrong_indexes"]]
            db.execute("UPDATE days SET wrong_ids = ? WHERE id = ?", (json.dumps(wrong_db_ids), day_id))
        _set_setting(db, "daily_goal", str(goal))
        ensure_day(db)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"words": len(prepared_words), "days": len(prepared_days)}
