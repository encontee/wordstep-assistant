# -*- coding: utf-8 -*-
"""Test doubles for the LLM provider.  No test ever calls a real model."""
from __future__ import annotations

import json


class FakeAIProvider:
    configured = True
    label = "FakeAI"
    model = "fake-model"
    base_host = "fake.local"
    timeout = 5.0

    def __init__(self, responses=None, configured=True):
        self.responses = list(responses or [])
        self.configured = configured
        self.calls = []
        self.default_responder = True

    def next_response(self, system, user):
        if self.responses:
            item = self.responses.pop(0)
            if isinstance(item, Exception):
                raise item
            if callable(item):
                return item(system, user)
            if isinstance(item, (list, dict)):
                return json.dumps(item, ensure_ascii=False)
            return str(item)
        return None

    def complete(self, system, user, *, max_tokens=1200, timeout=None):
        self.calls.append({"system": system, "user": user, "max_tokens": max_tokens})
        if "连接测试助手" in system or "只回复 OK" in user:
            return "OK"
        scripted = self.next_response(system, user)
        if scripted is not None:
            return scripted
        if not self.configured:
            raise RuntimeError("fake provider is not configured")
        items = json.loads(user.rsplit("\n", 1)[-1])
        return json.dumps(
            [
                {
                    "word": item["word"],
                    "pos": item.get("pos") or "n.",
                    "meaning": item.get("meaning") or "测试释义",
                }
                for item in items
            ],
            ensure_ascii=False,
        )


class StaticProvider:
    """A provider that always returns the same content."""

    configured = True
    label = "StaticAI"
    model = "static-model"
    base_host = "static.local"
    timeout = 5.0

    def __init__(self, content):
        self.content = content
        self.calls = []

    def complete(self, system, user, *, max_tokens=1200, timeout=None):
        self.calls.append({"system": system, "user": user})
        if isinstance(self.content, Exception):
            raise self.content
        return self.content
