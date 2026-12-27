# -*- coding: utf-8 -*-
"""Word list parsing for Wordstep.

Ported from the browser prototype's parser.js to Python so imports are handled
on the server.  Supports .docx, .txt / .md, .csv / .tsv, .json and pasted text.
"""
from __future__ import annotations

from io import BytesIO
import json
import re
from typing import Any

from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

MAX_ENTRIES = 2000

CJK_RE = re.compile(r"[\u3400-\u9fff]")
POS_EN_SRC = r"(?:n|v|vt|vi|adj|adv|prep|pron|conj|num|art|int|aux|abbr|phr|det|modal|pl)"
POS_EN_RE = re.compile(
    r"\b(?:" + POS_EN_SRC + r")\.(?:\s*[&/,]\s*(?:" + POS_EN_SRC + r")\.?)*",
    re.I,
)
POS_ZH_RE = re.compile(
    r"(?:名词|动词|形容词|副词|介词|代词|连词|数词|冠词|感叹词|助动词|及物动词|不及物动词|短语|习语)"
)
POS_TOKEN_RE = re.compile(
    r"^(?:" + POS_EN_SRC + r")\.?(?:\s*[&/,]\s*(?:" + POS_EN_SRC + r")\.?)*$",
    re.I,
)
POS_CELL_RE = re.compile(
    r"^(?:[（(]?\s*(?:"
    + POS_EN_SRC
    + r")\.?(?:\s*[&/,]\s*(?:"
    + POS_EN_SRC
    + r")\.?)*\s*[）)]?|"
    + POS_ZH_RE.pattern
    + r")$",
    re.I,
)

HEADER_WORD = re.compile(r"^(?:单词|词汇|英文|生词|word|words|english|term|vocabulary)$", re.I)
HEADER_MEANING = re.compile(
    r"^(?:释义|中文|意思|词义|含义|meaning|definition|chinese|translation)$", re.I
)
HEADER_POS = re.compile(r"^(?:词性|part\s*of\s*speech|pos)$", re.I)
HEADER_PHONETIC = re.compile(r"^(?:音标|发音|phonetic|ipa|pronunciation)$", re.I)

WORD_RE = re.compile(r"^[A-Za-z][A-Za-z'’.\- ]*$")
ITEM_NUMBER_RE = re.compile(r"^\s*(?:\d{1,4}\s*[.、)）]|\(\d{1,4}\)|[①-⑳])\s*")


class ParseError(ValueError):
    """Raised when a file or pasted content cannot be parsed."""


def clean_spaces(text: Any) -> str:
    value = "" if text is None else str(text)
    value = value.replace("\u00a0", " ").replace("\u3000", " ")
    value = re.sub(r"[ \t]+", " ", value)
    return value.strip()


def strip_outer_parens(text: Any) -> str:
    value = str(text or "").strip()
    if re.match(r"^[（(].*[）)]$", value):
        return value[1:-1].strip()
    return value


def normalize_pos(raw: Any) -> str:
    pos = strip_outer_parens(re.sub(r"[，,；;]+$", "", str(raw or ""))).strip()
    if not pos:
        return ""
    if POS_ZH_RE.search(pos):
        return pos[:20]
    pos = re.sub(r"\s+", "", pos).lower()
    if not pos:
        return ""
    if not pos.endswith("."):
        pos += "."
    return pos[:24]


def is_pos_cell(text: Any) -> bool:
    value = strip_outer_parens(clean_spaces(text))
    if not value:
        return False
    return bool(POS_CELL_RE.fullmatch(value) or POS_TOKEN_RE.fullmatch(value))


def normalize_phonetic(raw: Any) -> str:
    value = re.sub(r"^[\s/\[\]]+|[\s/\[\]]+$", "", str(raw or ""))
    value = re.sub(r"\s+", " ", value).strip()
    return value[:60]


def clean_meaning(raw: Any) -> str:
    text = str(raw or "")
    text = re.sub(r"^[\s\-—–—:：=,，;；|｜]+", "", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*[；;]\s*", "；", text)
    text = re.sub(r"；{2,}", "；", text)
    text = re.sub(r"^[；,，]+|[；,，]+$", "", text).strip()
    text = re.sub(r"^[/\[]\s*[^\]/]{1,50}\s*[/\]]\s*", "", text).strip()

    previous = None
    while text != previous:
        previous = text
        text = re.sub(
            r"\s*[;；,，、]\s*[（(]?\s*[0-9０-９]{1,4}\s*[）)]?\s*[.．]?\s*$",
            "",
            text,
        )
        text = re.sub(r"\s*[（(]\s*[0-9０-９]{1,4}\s*[）)]\s*$", "", text)
        text = re.sub(r"\s*[;；,，]\s*[A-Za-z]{1,2}\.\s*$", "", text)
        text = re.sub(r"[;；,，、]\s*$", "", text).strip()
    return text[:500]


def clean_word_field(raw: Any) -> dict[str, str]:
    text = str(raw or "")
    text = ITEM_NUMBER_RE.sub("", text)
    text = re.sub(r"^[\s\-–—•·*]+", "", text)
    text = re.sub(r"[\s,，;；:：、]+$", "", text).strip()

    phonetic = ""
    match = re.search(r"[/\[]\s*([^\]/]{2,50})\s*[/\]]", text)
    if match:
        phonetic = normalize_phonetic(match.group(1))
        text = re.sub(match.group(0), " ", text)
        text = re.sub(r"\s+", " ", text).strip()
    return {"word": text, "phonetic": phonetic}


def valid_word(word: Any) -> bool:
    text = str(word or "")
    if not text or len(text) > 80:
        return False
    if not re.search(r"[A-Za-z]", text):
        return False
    if CJK_RE.search(text):
        return False
    return bool(WORD_RE.fullmatch(text))


def parse_pos_prefix(raw: Any) -> tuple[str, str]:
    text = re.sub(r"^[\s\-–—:：=,，;；|｜]+", "", str(raw or ""))
    if not text:
        return "", ""

    zh = re.match(
        r"^[（(]?\s*(?:名词|动词|形容词|副词|介词|代词|连词|数词|冠词|感叹词|助动词|及物动词|不及物动词|短语|习语)\s*[）)]?\s*",
        text,
    )
    if zh:
        return normalize_pos(zh.group(0)), text[zh.end() :]

    head = text[:24]
    match = re.match(
        r"^[（(]?\s*([A-Za-z][A-Za-z.&/,]{0,14}?)\s*[）)]?(?=\s|$|[\u3400-\u9fff])",
        head,
    )
    if match:
        token = re.sub(r"[，,；;]+$", "", match.group(1))
        if POS_TOKEN_RE.fullmatch(token):
            return normalize_pos(token), text[match.end() :]
    return "", text


def is_heading_line(line: Any) -> bool:
    value = clean_spaces(line)
    if not value:
        return True
    if re.fullmatch(r"\d{1,4}", value):
        return True
    if re.match(r"^(?:unit|lesson|module|chapter|part)\s*\d+", value, re.I):
        return True
    if re.match(r"^第[一二三四五六七八九十百\d]+[单元课章节]", value) and len(value) < 24:
        return True
    if re.fullmatch(r"(?:单词表|词汇表|生词表|词汇清单|word\s*list|vocabulary\s*list)", value, re.I):
        return True
    if re.fullmatch(r"(?:word|单词|英文)", value, re.I) and len(value) < 10:
        return True
    return False


def find_word_cut(text: str) -> int:
    candidates: list[int] = []
    cjk = CJK_RE.search(text)
    if cjk and cjk.start() > 0:
        candidates.append(cjk.start())
    pos = POS_EN_RE.search(text)
    if pos and pos.start() > 0:
        candidates.append(pos.start())
    zh_pos = POS_ZH_RE.search(text)
    if zh_pos and zh_pos.start() > 0:
        candidates.append(zh_pos.start())
    for needle in ("\t",):
        idx = text.find(needle)
        if idx > 0:
            candidates.append(idx)
    two_space = re.search(r"\s{2,}", text)
    if two_space and two_space.start() > 0:
        candidates.append(two_space.start())
    dash = re.search(r"\s[-–—]\s", text)
    if dash and dash.start() > 0:
        candidates.append(dash.start())
    for pattern in (r"[：:=]", r"[|｜]", r"[/\[]"):
        match = re.search(pattern, text)
        if match and match.start() > 0:
            candidates.append(match.start())
    return min(candidates) if candidates else -1


def parse_meaning_with_pos(raw: Any) -> tuple[str, str]:
    text = clean_meaning(raw)
    if not text:
        return "", ""
    pos, rest = parse_pos_prefix(text)
    if pos:
        return pos, clean_meaning(rest)
    return "", text


def _strip_leading_separators(text: str) -> str:
    return re.sub(r"^[\s\-–—:：=,，;；|｜]+", "", text)


def parse_entry_line(raw_line: Any) -> dict[str, str] | None:
    text = clean_spaces(raw_line)
    if not text or is_heading_line(text):
        return None
    text = ITEM_NUMBER_RE.sub("", text)
    text = re.sub(r"^[\s\-–—•·*]+", "", text).strip()
    if not text:
        return None

    cut = find_word_cut(text)
    word_field = text[:cut].strip() if cut > 0 else text
    rest = text[cut:].strip() if cut > 0 else ""

    word_data = clean_word_field(word_field)
    word = re.sub(r"[，,;；:：]+$", "", clean_spaces(word_data["word"]))
    if not valid_word(word):
        return None

    phonetic = word_data["phonetic"]
    pos = ""
    rest = _strip_leading_separators(rest)

    if not phonetic:
        ph = re.match(r"^[/\[]\s*([^\]/]{1,50})\s*[/\]]\s*", rest)
        if ph:
            phonetic = normalize_phonetic(ph.group(1))
            rest = rest[ph.end() :]

    pos_parsed, rest = parse_pos_prefix(rest)
    if pos_parsed:
        pos = pos_parsed

    meaning = clean_meaning(rest)
    if meaning:
        second_pos, second_meaning = parse_meaning_with_pos(meaning)
        if not pos and second_pos:
            pos = second_pos
        meaning = second_meaning if second_meaning else clean_meaning(second_meaning)

    return {"word": word, "phonetic": phonetic, "pos": pos, "meaning": meaning}


def is_table_header(cells: list[str]) -> bool:
    values = [clean_spaces(c).lower() for c in cells]
    has_word = any(HEADER_WORD.fullmatch(v) for v in values)
    has_meaning = any(HEADER_MEANING.fullmatch(v) for v in values)
    has_pos = any(HEADER_POS.fullmatch(v) for v in values)
    return has_word and (has_meaning or has_pos)


def parse_table_row(line: str) -> dict[str, str] | None:
    cells = [clean_spaces(c) for c in line.split("\t")]
    cells = [c for c in cells if c]
    if len(cells) < 2 or is_table_header(cells):
        return None

    word_index = -1
    for idx, cell in enumerate(cells):
        if is_pos_cell(cell):
            continue
        if HEADER_WORD.fullmatch(cell) or HEADER_MEANING.fullmatch(cell):
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z'’.\- ]{0,70}", cell):
            word_index = idx
            break
    if word_index < 0:
        return None

    word_data = clean_word_field(cells[word_index])
    word = clean_spaces(word_data["word"])
    if not valid_word(word):
        return None

    rest = [cell for idx, cell in enumerate(cells) if idx != word_index]
    phonetic = word_data["phonetic"]
    pos = ""

    for idx in range(len(rest) - 1, -1, -1):
        ph = re.fullmatch(r"[/\[]\s*([^\]/]{1,50})\s*[/\]]", rest[idx])
        if ph:
            if not phonetic:
                phonetic = normalize_phonetic(ph.group(1))
            rest.pop(idx)

    for idx in range(len(rest) - 1, -1, -1):
        if is_pos_cell(rest[idx]):
            pos = normalize_pos(rest[idx])
            rest.pop(idx)
            break

    meaning_cells = [
        cell for cell in rest if cell and not re.fullmatch(r"[0-9０-９]{1,4}", cell.strip())
    ]
    meaning_cells.sort(key=lambda c: (1 if CJK_RE.search(c) else 0, len(c)), reverse=True)
    meaning = clean_meaning("；".join(meaning_cells))
    if not pos and meaning:
        parsed_pos, parsed_meaning = parse_meaning_with_pos(meaning)
        if parsed_pos:
            pos = parsed_pos
        meaning = parsed_meaning
    return {"word": word, "phonetic": phonetic, "pos": pos, "meaning": meaning}


def is_continuation_line(line: Any) -> bool:
    value = clean_spaces(line)
    if not value:
        return False
    if CJK_RE.match(value[0]):
        return True
    if re.match(
        r"^[（(]?\s*(?:名词|动词|形容词|副词|介词|代词|连词|数词|冠词|感叹词|助动词|及物动词|不及物动词|短语|习语)",
        value,
    ):
        return True
    if re.match(
        r"^[（(]?\s*(?:n|v|vt|vi|adj|adv|prep|pron|conj|num|art|int|aux|abbr|phr|det|modal|pl)\.",
        value,
        re.I,
    ):
        return True
    if re.match(r"^[/\[]", value):
        return True
    if re.match(r"^[\-–—:：=,，;；|｜]", value):
        return True
    if not re.match(r"[A-Za-z]", value[0]):
        return True
    return False


def parse_continuation(line: Any) -> dict[str, str]:
    text = _strip_leading_separators(clean_spaces(line))
    phonetic = ""
    match = re.match(r"^[/\[]\s*([^\]/]{1,50})\s*[/\]](?=\s|$)\s*", text)
    if match:
        phonetic = normalize_phonetic(match.group(1))
        text = text[match.end() :]
    pos, text = parse_pos_prefix(text)
    return {"pos": pos, "phonetic": phonetic, "meaning": clean_meaning(text)}


def finalize_entries(raw_entries: list[dict[str, Any] | None], meta: dict[str, Any]) -> dict[str, Any]:
    entries: list[dict[str, str]] = []
    seen: dict[str, dict[str, str]] = {}
    duplicates = 0
    invalid = 0
    truncated = False

    for item in raw_entries:
        if not item:
            continue
        word = re.sub(r"[，,;；:：]+$", "", clean_spaces(item.get("word")))
        if not valid_word(word):
            invalid += 1
            continue

        key = re.sub(r"\s+", " ", word.lower())
        entry = {
            "word": word,
            "phonetic": normalize_phonetic(item.get("phonetic")),
            "pos": normalize_pos(item.get("pos")),
            "meaning": clean_meaning(item.get("meaning")),
        }
        if key in seen:
            duplicates += 1
            existing = seen[key]
            if not existing["phonetic"] and entry["phonetic"]:
                existing["phonetic"] = entry["phonetic"]
            if not existing["pos"] and entry["pos"]:
                existing["pos"] = entry["pos"]
            if entry["meaning"]:
                if not existing["meaning"]:
                    existing["meaning"] = entry["meaning"]
                elif entry["meaning"] not in existing["meaning"]:
                    existing["meaning"] = clean_meaning(existing["meaning"] + "；" + entry["meaning"])
            continue

        if len(entries) >= MAX_ENTRIES:
            truncated = True
            break
        seen[key] = entry
        entries.append(entry)

    warnings: list[str] = []
    if duplicates:
        warnings.append(f"合并了 {duplicates} 个重复单词")
    if invalid:
        warnings.append(f"跳过了 {invalid} 行无法识别的数据")
    if truncated:
        warnings.append(f"词表超过 {MAX_ENTRIES} 个，只保留前 {MAX_ENTRIES} 个")
    return {
        "entries": entries,
        "duplicates": duplicates,
        "invalid": invalid,
        "warnings": warnings,
        "source": str((meta or {}).get("source") or ""),
        "total_lines": int((meta or {}).get("totalLines") or 0),
    }


def parse_text(text: Any, options: dict[str, Any] | None = None) -> dict[str, Any]:
    options = options or {}
    normalized = str(text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    raw_entries: list[dict[str, Any] | None] = []
    skipped = 0
    i = 0
    while i < len(lines):
        raw = lines[i]
        line = clean_spaces(raw)
        if not line:
            i += 1
            continue
        if "\t" in raw:
            table_entry = parse_table_row(raw)
            if table_entry:
                raw_entries.append(table_entry)
            else:
                skipped += 1
            i += 1
            continue

        entry = parse_entry_line(line)
        if not entry:
            skipped += 1
            i += 1
            continue

        if not entry["meaning"] and i + 1 < len(lines):
            next_line = clean_spaces(lines[i + 1])
            if next_line and is_continuation_line(next_line):
                cont = parse_continuation(next_line)
                if not entry["phonetic"] and cont["phonetic"]:
                    entry["phonetic"] = cont["phonetic"]
                if not entry["pos"] and cont["pos"]:
                    entry["pos"] = cont["pos"]
                if cont["meaning"]:
                    entry["meaning"] = cont["meaning"]
                    i += 1
        raw_entries.append(entry)
        i += 1

    result = finalize_entries(
        raw_entries, {"source": options.get("source", ""), "totalLines": len(lines)}
    )
    if skipped > 0 and result["entries"]:
        result["warnings"].append(f"忽略了 {skipped} 行标题或空行")
    return result


def parse_csv_rows(text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    row: list[str] = []
    field = ""
    in_quotes = False
    i = 0
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if in_quotes:
            if ch == '"' and nxt == '"':
                field += '"'
                i += 1
            elif ch == '"':
                in_quotes = False
            else:
                field += ch
            i += 1
            continue
        if ch == '"':
            in_quotes = True
        elif ch in (",", "\t"):
            row.append(field)
            field = ""
        elif ch == "\n":
            row.append(field)
            rows.append(row)
            row = []
            field = ""
        elif ch != "\r":
            field += ch
        i += 1
    if field or row:
        row.append(field)
        rows.append(row)
    return [r for r in rows if any(clean_spaces(c) for c in r)]


def parse_csv(text: Any, options: dict[str, Any] | None = None) -> dict[str, Any]:
    options = options or {}
    rows = parse_csv_rows(str(text or "").lstrip("\ufeff"))
    if not rows:
        return finalize_entries([], {"source": options.get("source", "")})

    header = [clean_spaces(c).lower() for c in rows[0]]
    word_idx = meaning_idx = pos_idx = phonetic_idx = -1
    for idx, value in enumerate(header):
        if word_idx < 0 and HEADER_WORD.fullmatch(value):
            word_idx = idx
        if meaning_idx < 0 and HEADER_MEANING.fullmatch(value):
            meaning_idx = idx
        if pos_idx < 0 and HEADER_POS.fullmatch(value):
            pos_idx = idx
        if phonetic_idx < 0 and HEADER_PHONETIC.fullmatch(value):
            phonetic_idx = idx

    has_header = word_idx >= 0
    data_rows = rows[1:] if has_header else rows
    if not has_header:
        word_idx = 0

    raw_entries: list[dict[str, Any]] = []
    for cells in data_rows:
        word = clean_word_field(cells[word_idx] if word_idx < len(cells) else "")["word"]
        if not valid_word(word):
            continue
        entry = {
            "word": word,
            "phonetic": normalize_phonetic(cells[phonetic_idx]) if 0 <= phonetic_idx < len(cells) else "",
            "pos": normalize_pos(cells[pos_idx]) if 0 <= pos_idx < len(cells) else "",
            "meaning": clean_meaning(cells[meaning_idx]) if 0 <= meaning_idx < len(cells) else "",
        }
        if meaning_idx < 0 and not has_header:
            if len(cells) >= 3:
                if is_pos_cell(cells[1]):
                    entry["pos"] = normalize_pos(cells[1])
                    entry["meaning"] = clean_meaning("；".join(cells[2:]))
                else:
                    entry["meaning"] = clean_meaning("；".join(cells[1:]))
            else:
                entry["meaning"] = clean_meaning("；".join(cells[1:]))
        if not entry["pos"] and entry["meaning"]:
            parsed_pos, parsed_meaning = parse_meaning_with_pos(entry["meaning"])
            if parsed_pos:
                entry["pos"] = parsed_pos
            entry["meaning"] = parsed_meaning
        raw_entries.append(entry)

    return finalize_entries(
        raw_entries, {"source": options.get("source", ""), "totalLines": len(rows)}
    )


def _pick(obj: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        value = obj.get(key)
        if value is not None and value != "":
            return value
    return ""


def parse_json(text: Any, options: dict[str, Any] | None = None) -> dict[str, Any]:
    options = options or {}
    try:
        data = json.loads(str(text or ""))
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"JSON 格式不正确：{exc}") from exc

    if isinstance(data, list):
        items = data
    elif isinstance(data, dict) and isinstance(data.get("words"), list):
        items = data["words"]
    elif isinstance(data, dict) and isinstance(data.get("entries"), list):
        items = data["entries"]
    else:
        raise ParseError("JSON 中需要一个单词数组（或 words 字段）")

    raw_entries: list[dict[str, Any]] = []
    for item in items:
        if not item:
            continue
        if isinstance(item, str):
            raw_entries.append({"word": item, "phonetic": "", "pos": "", "meaning": ""})
            continue
        if not isinstance(item, dict):
            continue
        word = _pick(item, ["word", "english", "term", "单词", "英文", "词汇"])
        if not isinstance(word, str):
            continue
        meaning = _pick(item, ["meaning", "definition", "chinese", "translation", "释义", "中文", "意思"])
        if isinstance(meaning, list):
            meaning = "；".join(str(v) for v in meaning)
        pos = _pick(item, ["pos", "partOfSpeech", "part_of_speech", "词性"])
        if isinstance(pos, list):
            pos = "/".join(str(v) for v in pos)
        phonetic = _pick(item, ["phonetic", "ipa", "pronunciation", "音标"])
        raw_entries.append(
            {"word": word, "phonetic": phonetic, "pos": pos, "meaning": meaning}
        )

    return finalize_entries(
        raw_entries, {"source": options.get("source", ""), "totalLines": len(items)}
    )


def _docx_to_lines(data: bytes) -> list[str]:
    try:
        document = Document(BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ParseError("无法读取这个 Word 文件，请确认它是有效的 .docx") from exc

    lines: list[str] = []
    body = document.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if text:
                lines.extend(part for part in text.split("\n") if part.strip())
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                cells = [clean_spaces(cell.text) for cell in row.cells]
                cells = [c for c in cells if c]
                if cells:
                    lines.append("\t".join(cells))
    return lines


def parse_docx(data: bytes, source: str = "") -> dict[str, Any]:
    lines = _docx_to_lines(data)
    result = parse_text("\n".join(lines), {"source": source})
    if not result["entries"]:
        result["warnings"].append("没有从 Word 文档中识别出单词，可以检查格式或改用粘贴导入")
    return result


def decode_text(data: bytes) -> str:
    probe = data[:200]
    if probe.count(b"\x00") > 3:
        raise ParseError("这看起来是二进制文档，请另存为 .docx 或 .txt 后再导入")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_upload(filename: str, data: bytes) -> dict[str, Any]:
    name = (filename or "").lower()
    if name.endswith(".docx"):
        return parse_docx(data, filename)
    if name.endswith(".doc"):
        raise ParseError("暂不支持旧版 .doc。请在 Word 中“另存为” .docx 或 .txt 后再导入")
    if name.endswith(".json"):
        return parse_json(decode_text(data), {"source": filename})
    if name.endswith(".csv") or name.endswith(".tsv"):
        return parse_csv(decode_text(data), {"source": filename})
    if name.endswith(".txt") or name.endswith(".md"):
        return parse_text(decode_text(data), {"source": filename})
    raise ParseError("不支持的文件类型，请使用 .docx、.txt、.md、.csv、.tsv 或 .json")
