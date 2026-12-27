# -*- coding: utf-8 -*-
"""Wordstep — a local vocabulary assistant built with Flask and SQLite."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from . import db
from .ai import provider_from_env
from .api import api_bp
from .errors import ApiError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


def create_app(test_config: dict | None = None) -> Flask:
    """Application factory.  Tests pass a temporary database and fake AI provider."""
    load_dotenv(PROJECT_ROOT / ".env")
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    app.config.from_mapping(
        DATABASE=os.environ.get("WORDSTEP_DB")
        or str(Path(app.instance_path) / "wordstep.sqlite"),
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
        MAX_UPLOAD_BYTES=5 * 1024 * 1024,
        MAX_PASTE_CHARS=200_000,
        SAMPLE_FILE=str(PROJECT_ROOT / "samples" / "示例词表.docx"),
        AI_PROVIDER=None,
        QUIZ_RNG_FACTORY=None,
    )
    if test_config:
        app.config.update(test_config)

    # Do not let a test accidentally call the real network provider.
    provider = app.config.get("AI_PROVIDER")
    if provider is None:
        provider = provider_from_env()
    app.extensions["ai_provider"] = provider

    db.init_app(app)
    with app.app_context():
        db.init_db()

    app.register_blueprint(api_bp)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        return _error_response(error.message, error.code, error.status)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        code = getattr(error, "code", 500) or 500
        if request.path.startswith("/api/"):
            messages = {
                400: "请求格式不正确",
                403: "没有权限执行这个操作",
                404: "接口不存在",
                405: "请求方法不被允许",
                413: "请求内容过大",
            }
            return _error_response(messages.get(code, error.name), f"http_{code}", code)
        return error

    @app.errorhandler(Exception)
    def handle_unexpected(error: Exception):
        if isinstance(error, HTTPException):
            return handle_http_error(error)
        app.logger.exception("Unhandled error while serving %s", request.path)
        return _error_response("服务器内部错误，请稍后重试", "internal_error", 500)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if response.mimetype == "text/html":
            response.headers.setdefault("Content-Security-Policy", CSP)
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    return app


def _error_response(message: str, code: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status
