# -*- coding: utf-8 -*-
"""JSON API routes for Wordstep."""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from flask import Blueprint, current_app, jsonify, request

from . import ai, parser, quiz, store
from .db import get_db
from .errors import ApiError

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.before_request
def _reject_cross_site_mutations():
    """Require a custom header on writes, which browsers cannot send cross-site."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if request.headers.get("X-Requested-With") != "Wordstep":
            raise ApiError(
                "请求头缺少 X-Requested-With，已拒绝跨站请求",
                403,
                "csrf_header_required",
            )


def _json_body(*, required: bool = True) -> dict[str, Any]:
    if not request.is_json:
        if not required:
            return {}
        raise ApiError("请求体必须是 JSON", 415, "unsupported_media_type")
    data = request.get_json(silent=True)
    if data is None:
        if required:
            raise ApiError("请求体必须是 JSON 对象", 400, "invalid_json")
        return {}
    if not isinstance(data, dict):
        raise ApiError("请求体必须是 JSON 对象", 400, "invalid_json")
    return data


def _provider():
    provider = current_app.extensions.get("ai_provider")
    if provider is None:
        provider = ai.provider_from_env()
        current_app.extensions["ai_provider"] = provider
    return provider


def _quiz_rng() -> random.Random:
    factory = current_app.config.get("QUIZ_RNG_FACTORY")
    if callable(factory):
        return factory()
    return random.Random()


@api_bp.get("/health")
def health():
    return jsonify({"ok": True, "service": "wordstep"})


@api_bp.get("/today")
def today():
    db = get_db()
    payload = store.today_payload(db)
    payload["ai"] = ai.get_ai_status(_provider(), db)
    return jsonify(payload)


@api_bp.get("/settings")
def get_settings():
    db = get_db()
    return jsonify(
        {
            "daily_goal": store.get_daily_goal(db),
            "ai": ai.get_ai_status(_provider(), db),
            "limits": {
                "max_words": store.MAX_WORDS,
                "max_import_entries": store.MAX_IMPORT_ENTRIES,
                "ai_batch_size": ai.AI_BATCH_SIZE,
            },
        }
    )


@api_bp.post("/settings")
def update_settings():
    data = _json_body()
    unknown = set(data) - {"daily_goal"}
    if unknown:
        raise ApiError(
            "设置中只允许修改每日数量；AI 密钥只能通过服务端环境变量配置",
            400,
            "unexpected_setting",
        )
    if "daily_goal" not in data:
        raise ApiError("缺少每日数量", 400, "missing_daily_goal")
    db = get_db()
    old_goal = store.get_daily_goal(db)
    goal = store.set_daily_goal(db, data["daily_goal"])
    return jsonify(
        {
            "daily_goal": goal,
            "changed": goal != old_goal,
            "ai": ai.get_ai_status(_provider(), db),
        }
    )


@api_bp.post("/import/preview")
def import_preview():
    if request.mimetype == "multipart/form-data":
        file = request.files.get("file")
        if file is None or not file.filename:
            raise ApiError("没有选择要导入的文件", 400, "missing_file")
        data = file.read()
        if len(data) > current_app.config["MAX_UPLOAD_BYTES"]:
            raise ApiError("文件太大，请控制在 5 MB 以内", 413, "file_too_large")
        if not data:
            raise ApiError("文件是空的", 400, "empty_file")
        try:
            result = parser.parse_upload(file.filename, data)
        except parser.ParseError as exc:
            raise ApiError(str(exc), 400, "parse_error") from exc
        except Exception as exc:  # noqa: BLE001
            current_app.logger.warning("Import preview failed: %s", type(exc).__name__)
            raise ApiError("文件解析失败，请检查文件格式或改用粘贴导入", 400, "parse_error") from exc
        return jsonify(result)

    body = _json_body()
    text = body.get("text")
    if not isinstance(text, str):
        raise ApiError("粘贴内容必须是文本", 400, "invalid_text")
    if len(text) > current_app.config["MAX_PASTE_CHARS"]:
        raise ApiError("粘贴内容过长，请分几次导入", 413, "text_too_large")
    if not text.strip():
        raise ApiError("先粘贴一些单词内容", 400, "empty_text")
    try:
        result = parser.parse_text(text, {"source": "粘贴内容"})
    except parser.ParseError as exc:
        raise ApiError(str(exc), 400, "parse_error") from exc
    return jsonify(result)


@api_bp.post("/import")
def import_entries():
    data = _json_body()
    entries = data.get("entries")
    mode = data.get("mode", "append")
    db = get_db()
    result = store.apply_import(db, entries, mode)
    return jsonify(result)


@api_bp.post("/import/sample")
def import_sample():
    data = _json_body(required=False)
    mode = data.get("mode", "append")
    sample_file = Path(current_app.config["SAMPLE_FILE"])
    if not sample_file.exists():
        raise ApiError("示例词表文件不存在", 500, "sample_missing")
    try:
        result = parser.parse_docx(sample_file.read_bytes(), sample_file.name)
    except parser.ParseError as exc:
        raise ApiError(str(exc), 400, "parse_error") from exc
    db = get_db()
    imported = store.apply_import(db, result["entries"], mode)
    imported["warnings"] = result["warnings"]
    return jsonify(imported)


@api_bp.get("/library")
def library():
    try:
        page = int(request.args.get("page", "1"))
        page_size = int(request.args.get("page_size", "50"))
    except ValueError:
        raise ApiError("分页参数必须是整数", 400, "invalid_page") from None
    db = get_db()
    payload = store.library_payload(
        db,
        search=request.args.get("search", ""),
        filter_name=request.args.get("filter", "all"),
        page=page,
        page_size=page_size,
    )
    payload["ai"] = ai.get_ai_status(_provider(), db)
    return jsonify(payload)


@api_bp.post("/words")
def create_word():
    data = _json_body()
    db = get_db()
    word = store.add_word(db, data)
    if db.execute("SELECT 1 FROM words LIMIT 1").fetchone() is not None:
        store.ensure_day(db)
    return jsonify({"word": word}), 201


@api_bp.put("/words/<int:word_id>")
def update_word(word_id: int):
    data = _json_body()
    db = get_db()
    word = store.update_word(db, word_id, data)
    return jsonify({"word": word})


@api_bp.delete("/words/<int:word_id>")
def delete_word(word_id: int):
    db = get_db()
    store.delete_word(db, word_id)
    return jsonify({"ok": True})


@api_bp.post("/quiz/start")
def start_quiz():
    data = _json_body(required=False)
    mode = data.get("mode", "main")
    if not isinstance(mode, str) or mode not in {"main", "retry"}:
        raise ApiError("测验类型不正确", 400, "invalid_quiz_mode")
    source_quiz_id = data.get("source_quiz_id")
    if source_quiz_id is not None and not isinstance(source_quiz_id, str):
        raise ApiError("来源测验编号格式不正确", 400, "invalid_source_quiz")
    db = get_db()
    payload = quiz.start_quiz(
        db, mode, source_quiz_id=source_quiz_id, rng=_quiz_rng()
    )
    return jsonify(payload)


@api_bp.post("/quiz/<quiz_id>/begin")
def begin_quiz(quiz_id: str):
    db = get_db()
    return jsonify(quiz.begin_quiz(db, quiz_id))


@api_bp.post("/quiz/<quiz_id>/answer")
def answer_quiz(quiz_id: str):
    data = _json_body()
    if "index" not in data or "option_index" not in data:
        raise ApiError("缺少题目或选项编号", 400, "invalid_answer")
    db = get_db()
    payload = quiz.answer_quiz(db, quiz_id, data["index"], data["option_index"])
    return jsonify(payload)


@api_bp.post("/quiz/<quiz_id>/finish")
def finish_quiz(quiz_id: str):
    db = get_db()
    return jsonify(quiz.finish_quiz(db, quiz_id))


@api_bp.get("/records")
def records():
    db = get_db()
    return jsonify(store.records_payload(db))


@api_bp.get("/backup")
def export_backup():
    db = get_db()
    payload = store.export_backup(db)
    response = jsonify(payload)
    response.headers["Content-Disposition"] = 'attachment; filename="wordstep-backup.json"'
    return response


@api_bp.post("/backup/import")
def import_backup():
    data = _json_body()
    backup = data.get("backup", data)
    db = get_db()
    result = store.import_backup(db, backup)
    return jsonify(result)


@api_bp.post("/reset")
def reset_data():
    db = get_db()
    store.reset_all(db)
    return jsonify({"ok": True})


@api_bp.get("/ai/status")
def ai_status():
    db = get_db()
    return jsonify(ai.get_ai_status(_provider(), db))


@api_bp.post("/ai/test")
def ai_test():
    ai.test_connection(_provider())
    return jsonify({"ok": True})


@api_bp.post("/ai/fill")
def ai_fill():
    data = _json_body(required=False)
    word_ids = data.get("word_ids")
    db = get_db()
    result = ai.fill_missing(db, _provider(), word_ids=word_ids)
    return jsonify(result)
