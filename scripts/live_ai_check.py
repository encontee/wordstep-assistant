# -*- coding: utf-8 -*-
"""Optional manual check against a real configured model.

Run only after putting AI_API_KEY / AI_MODEL / AI_BASE_URL in the environment
(or in .env):
    python scripts/live_ai_check.py

It is deliberately NOT collected by pytest: tests must stay offline and
deterministic. The script prints a pass count, never the API key.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wordstep import create_app  # noqa: E402
from wordstep.parser import is_pos_cell  # noqa: E402

HEADERS = {"X-Requested-With": "Wordstep"}
GOLD_WORDS = [
    {"word": "ephemeral", "pos": "", "meaning": ""},
    {"word": "ubiquitous", "pos": "", "meaning": ""},
    {"word": "serendipity", "pos": "", "meaning": ""},
    {"word": "meticulous", "pos": "", "meaning": ""},
]


def main() -> int:
    with tempfile.TemporaryDirectory() as directory:
        app = create_app({"DATABASE": str(Path(directory) / "live-check.sqlite")})
        client = app.test_client()
        status = client.get("/api/ai/status").get_json()
        if not status.get("configured"):
            print("未配置 AI_API_KEY，已跳过真实模型检查（核心功能不依赖它）。")
            return 0

        imported = client.post(
            "/api/import",
            json={"entries": GOLD_WORDS, "mode": "append"},
            headers=HEADERS,
        )
        if imported.status_code != 200:
            print("导入黄金用例失败：", imported.get_json())
            return 1

        for _ in range(2):
            response = client.post("/api/ai/fill", json={}, headers=HEADERS)
            if response.status_code != 200:
                print("模型调用失败：", response.get_json())
                return 1
            if response.get_json()["remaining"] == 0:
                break

        library = client.get("/api/library?page_size=100").get_json()
        by_word = {word["word"]: word for word in library["items"]}
        passed = 0
        for item in GOLD_WORDS:
            word = by_word.get(item["word"], {})
            meaning = word.get("meaning", "")
            pos = word.get("pos", "")
            ok = bool(meaning and any("\u4e00" <= ch <= "\u9fff" for ch in meaning) and is_pos_cell(pos))
            print(("PASS" if ok else "FAIL"), item["word"], "|", pos, "|", meaning)
            passed += int(ok)
        print(f"真实模型黄金用例：{passed}/{len(GOLD_WORDS)} 通过")
        print("注意：这里只做结构性验收，不把模型释义当作唯一标准答案。")
        return 0 if passed == len(GOLD_WORDS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
