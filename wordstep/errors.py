# -*- coding: utf-8 -*-
"""Error types shared by the API, storage and AI layers."""


class ApiError(Exception):
    """An expected error that is safe to show to the user."""

    def __init__(self, message: str, status: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
