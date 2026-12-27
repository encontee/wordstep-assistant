# -*- coding: utf-8 -*-
"""Run Wordstep locally: python run.py"""
import os

from wordstep import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("WORDSTEP_HOST", "127.0.0.1"),
        port=int(os.environ.get("WORDSTEP_PORT", "5000")),
        debug=os.environ.get("WORDSTEP_DEBUG", "0") == "1",
    )
