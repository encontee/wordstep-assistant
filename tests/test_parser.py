# -*- coding: utf-8 -*-
from pathlib import Path

import pytest

from wordstep import parser

SAMPLE_DOCX = Path(__file__).resolve().parent.parent / "samples" / "示例词表.docx"


def test_parse_text_common_formats():
    text = "\n".join(
        [
            "apple n. 苹果",
            "banana /bəˈnɑːnə/ n. 香蕉",
            "take off - 起飞；脱下",
            "look forward to 期待；盼望",
            "date 日期；枣",
            "mystery",
        ]
    )
    result = parser.parse_text(text)
    entries = {entry["word"]: entry for entry in result["entries"]}
    assert entries["apple"] == {
        "word": "apple", "phonetic": "", "pos": "n.", "meaning": "苹果"
    }
    assert entries["banana"]["phonetic"] == "bəˈnɑːnə"
    assert entries["banana"]["pos"] == "n."
    assert entries["banana"]["meaning"] == "香蕉"
    assert entries["take off"]["meaning"] == "起飞；脱下"
    assert entries["look forward to"]["meaning"] == "期待；盼望"
    assert entries["date"]["meaning"] == "日期；枣"
    assert entries["mystery"]["meaning"] == ""


def test_continuation_line_and_meaning_cleanup():
    result = parser.parse_text("figure\nn. 数字；人物\napple n. 苹果；1\n")
    assert result["entries"][0] == {
        "word": "figure", "phonetic": "", "pos": "n.", "meaning": "数字；人物"
    }
    assert result["entries"][1]["meaning"] == "苹果"


def test_headings_units_and_invalid_lines_are_skipped():
    result = parser.parse_text("Unit 1 Vocabulary\n1. horizon n. 地平线；视野\n\n中文标题\n")
    assert [entry["word"] for entry in result["entries"]] == ["horizon"]
    assert result["warnings"]


def test_tab_table_rows_and_header_are_understood():
    result = parser.parse_text("单词\t词性\t释义\napple\tn.\t苹果\nlook forward to\t\t期待\n")
    entries = result["entries"]
    assert len(entries) == 2
    assert entries[0]["pos"] == "n."
    assert entries[0]["meaning"] == "苹果"
    assert entries[1]["meaning"] == "期待"


def test_csv_with_and_without_header():
    with_header = parser.parse_csv("word,pos,meaning\napple,n.,苹果\nbanana,,香蕉\n")
    assert [(e["word"], e["pos"], e["meaning"]) for e in with_header["entries"]] == [
        ("apple", "n.", "苹果"),
        ("banana", "", "香蕉"),
    ]
    without_header = parser.parse_csv("apple,n.,苹果\nbanana,香蕉\n")
    assert without_header["entries"][1]["meaning"] == "香蕉"


def test_json_aliases_and_bad_input():
    result = parser.parse_json(
        '[{"english":"apple","partOfSpeech":"n.","translation":"苹果","ipa":"/a/"},'
        '{"单词":"book","释义":"书"}]'
    )
    assert result["entries"][0]["word"] == "apple"
    assert result["entries"][0]["pos"] == "n."
    assert result["entries"][0]["phonetic"] == "a"
    assert result["entries"][1]["meaning"] == "书"
    with pytest.raises(parser.ParseError):
        parser.parse_json("not a json")
    with pytest.raises(parser.ParseError):
        parser.parse_json('{"foo": []}')


def test_json_phonetic_is_normalized():
    result = parser.parse_json('[{"word":"apple","phonetic":"/a/"}]')
    assert result["entries"][0]["phonetic"] == "a"


def test_duplicates_merge_missing_fields_and_meanings():
    result = parser.parse_text(
        "apple n. 苹果\nAPPLE /ˈæpəl/ 苹果\n apple adj. 苹果的\n apple n. 苹果\n"
    )
    assert len(result["entries"]) == 1
    entry = result["entries"][0]
    assert entry["phonetic"] == "ˈæpəl"
    assert "苹果" in entry["meaning"]
    assert "苹果的" in entry["meaning"]
    assert result["duplicates"] == 3


def test_entry_limit_is_enforced():
    import itertools
    import string

    words = (
        "w" + "".join(letters)
        for letters in itertools.islice(itertools.product(string.ascii_lowercase, repeat=3), 2005)
    )
    text = "\n".join(f"{word} n. 释义" for word in words)
    result = parser.parse_text(text)
    assert len(result["entries"]) == parser.MAX_ENTRIES
    assert any("只保留前" in warning for warning in result["warnings"])


def test_parse_docx_sample_handles_paragraphs_tables_and_continuations():
    result = parser.parse_docx(SAMPLE_DOCX.read_bytes(), SAMPLE_DOCX.name)
    words = {entry["word"]: entry for entry in result["entries"]}
    assert len(result["entries"]) == 10
    assert words["apple"]["pos"] == "n."
    assert words["banana"]["phonetic"] == "bəˈnɑːnə"
    assert words["figure"]["meaning"] == "数字；人物"
    assert words["look forward to"]["meaning"] == "期待；盼望"
    assert words["mystery"]["meaning"] == ""


def test_parse_upload_rejects_legacy_doc_binary_and_unknown_extensions():
    with pytest.raises(parser.ParseError):
        parser.parse_upload("old.doc", b"abc")
    with pytest.raises(parser.ParseError):
        parser.parse_upload("note.txt", b"abc\x00\x00\x00\x00")
    with pytest.raises(parser.ParseError):
        parser.parse_upload("unknown.pdf", b"abc")


def test_parse_upload_accepts_gb18030_text():
    data = "apple n. 苹果".encode("gb18030")
    result = parser.parse_upload("words.txt", data)
    assert result["entries"][0]["meaning"] == "苹果"


def test_parse_upload_rejects_invalid_docx():
    with pytest.raises(parser.ParseError):
        parser.parse_upload("broken.docx", b"not a zip file")
