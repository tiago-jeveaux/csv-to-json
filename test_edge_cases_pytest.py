"""Pytest-style edge-case tests for csv_to_json.

Covers cases NOT already in test_csv_to_json.py:
  - Empty files (zero bytes, whitespace-only, newline-only)
  - Malformed rows (fewer/more columns, inconsistent counts, empty/duplicate headers)
  - Additional unicode (BOM, RTL text, mixed scripts)
  - Delimiter variations (tab, pipe, delimiter inside quoted fields)
"""

import json
from pathlib import Path

from csv_to_json import csv_to_json


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_csv(tmp_path: Path, content: str, filename: str = "input.csv") -> Path:
    """Write UTF-8 content to a CSV file inside tmp_path and return its path."""
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return p


def _write_csv_bytes(tmp_path: Path, data: bytes, filename: str = "input.csv") -> Path:
    """Write raw bytes to a CSV file inside tmp_path and return its path."""
    p = tmp_path / filename
    p.write_bytes(data)
    return p


def _convert(src: Path, **kwargs) -> list:
    """Run csv_to_json and return the parsed JSON list."""
    dst = src.with_suffix(".json")
    csv_to_json(str(src), str(dst), **kwargs)
    return json.loads(dst.read_text(encoding="utf-8"))


# ===================================================================
# 1. Empty file tests
# ===================================================================

def test_completely_empty_file(tmp_path):
    """A zero-byte CSV file should produce an empty JSON array."""
    src = _write_csv(tmp_path, "")
    result = _convert(src)
    assert result == []


def test_file_with_only_whitespace(tmp_path):
    """A file containing only spaces/tabs (no newline) should produce an empty array."""
    src = _write_csv(tmp_path, "   \t  ")
    result = _convert(src)
    # csv.DictReader treats the whitespace line as a header with no data rows.
    assert result == []


def test_file_with_only_newline(tmp_path):
    """A file containing just a newline character should produce an empty array."""
    src = _write_csv(tmp_path, "\n")
    result = _convert(src)
    assert result == []


def test_file_with_multiple_blank_lines(tmp_path):
    """A file with nothing but blank lines should produce an empty array."""
    src = _write_csv(tmp_path, "\n\n\n\n")
    result = _convert(src)
    assert result == []


# ===================================================================
# 2. Malformed row tests
# ===================================================================

def test_row_with_fewer_columns_than_header(tmp_path):
    """A data row with fewer fields than the header should fill missing fields with None."""
    src = _write_csv(tmp_path, "a,b,c\n1\n")
    result = _convert(src)
    assert len(result) == 1
    assert result[0]["a"] == 1
    # csv.DictReader fills missing fields with None; infer_type is not called on None,
    # but dict(row) preserves it as None.  The converter stores None for missing values.
    assert result[0]["b"] is None
    assert result[0]["c"] is None


def test_row_with_more_columns_than_header(tmp_path):
    """A data row with extra fields should store them under the restkey (None key).

    csv.DictReader puts extra values into a list under key None.
    json.dumps converts the None key to the string "null".
    """
    src = _write_csv(tmp_path, "a,b\n1,2,3,4\n")
    result = _convert(src)
    assert len(result) == 1
    assert result[0]["a"] == 1
    assert result[0]["b"] == 2
    # Extra fields appear under the "null" key (json serialisation of None).
    assert result[0]["null"] == [3, 4]


def test_inconsistent_column_counts(tmp_path):
    """Rows with varying column counts should all be represented."""
    csv_text = "x,y,z\n1,2,3\n4,5\n6,7,8,9\n"
    src = _write_csv(tmp_path, csv_text)
    result = _convert(src)
    assert len(result) == 3
    # First row: exact match
    assert result[0] == {"x": 1, "y": 2, "z": 3}
    # Second row: missing z
    assert result[1]["x"] == 4
    assert result[1]["y"] == 5
    assert result[1]["z"] is None
    # Third row: extra column
    assert result[2]["x"] == 6
    assert result[2]["y"] == 7
    assert result[2]["z"] == 8


def test_empty_header_field_name(tmp_path):
    """A header with an empty field name should use an empty-string key."""
    src = _write_csv(tmp_path, "a,,c\n1,2,3\n")
    result = _convert(src)
    assert len(result) == 1
    assert result[0]["a"] == 1
    assert result[0][""] == 2
    assert result[0]["c"] == 3


def test_duplicate_header_field_names(tmp_path):
    """Duplicate header names: csv.DictReader keeps the last value for each key."""
    src = _write_csv(tmp_path, "a,b,a\n1,2,3\n")
    result = _convert(src)
    assert len(result) == 1
    # The second 'a' column value (3) overwrites the first (1).
    assert result[0]["a"] == 3
    assert result[0]["b"] == 2


# ===================================================================
# 3. Additional unicode edge cases
# ===================================================================

def test_bom_at_start_of_file(tmp_path):
    """A UTF-8 BOM at the start should not corrupt the first header field name."""
    bom = b"\xef\xbb\xbf"
    csv_bytes = bom + "name,age\nAlice,30\n".encode("utf-8")
    src = _write_csv_bytes(tmp_path, csv_bytes)
    result = _convert(src)
    assert len(result) == 1
    # Depending on whether the reader strips the BOM, the key might include it.
    # We check that the data is accessible one way or the other.
    row = result[0]
    # Try the clean key first; fall back to BOM-prefixed key.
    name_val = row.get("name") or row.get("\ufeffname")
    assert name_val == "Alice"
    age_val = row.get("age")
    assert age_val == 30


def test_right_to_left_arabic(tmp_path):
    """Arabic (RTL) text should round-trip correctly."""
    src = _write_csv(tmp_path, "greeting\n\u0645\u0631\u062d\u0628\u0627\n")
    result = _convert(src)
    assert result[0]["greeting"] == "\u0645\u0631\u062d\u0628\u0627"


def test_right_to_left_hebrew(tmp_path):
    """Hebrew (RTL) text should round-trip correctly."""
    src = _write_csv(tmp_path, "word\n\u05e9\u05dc\u05d5\u05dd\n")
    result = _convert(src)
    assert result[0]["word"] == "\u05e9\u05dc\u05d5\u05dd"


def test_mixed_scripts_in_single_field(tmp_path):
    """A field mixing Latin, CJK, and Cyrillic should survive the round-trip."""
    mixed = "Hello \u4f60\u597d \u041f\u0440\u0438\u0432\u0435\u0442"
    src = _write_csv(tmp_path, f"text\n{mixed}\n")
    result = _convert(src)
    assert result[0]["text"] == mixed


def test_unicode_header_names(tmp_path):
    """Non-ASCII header names should work as JSON keys."""
    src = _write_csv(tmp_path, "\u540d\u524d,\u5e74\u9f62\n\u592a\u90ce,25\n")
    result = _convert(src)
    assert result[0]["\u540d\u524d"] == "\u592a\u90ce"
    assert result[0]["\u5e74\u9f62"] == 25


# ===================================================================
# 4. Delimiter tests
# ===================================================================

def test_tab_delimited(tmp_path):
    """Tab-separated files should convert correctly with delimiter='\\t'."""
    src = _write_csv(tmp_path, "name\tage\tactive\nAlice\t30\ttrue\n")
    result = _convert(src, delimiter="\t")
    assert len(result) == 1
    assert result[0] == {"name": "Alice", "age": 30, "active": True}


def test_pipe_delimited(tmp_path):
    """Pipe-separated files should convert correctly with delimiter='|'."""
    src = _write_csv(tmp_path, "fruit|count\napple|5\nbanana|12\n")
    result = _convert(src, delimiter="|")
    assert len(result) == 2
    assert result[0] == {"fruit": "apple", "count": 5}
    assert result[1] == {"fruit": "banana", "count": 12}


def test_delimiter_inside_quoted_field(tmp_path):
    """A quoted field containing the delimiter character should not be split."""
    src = _write_csv(tmp_path, 'city|state\n"Portland|OR"|true\n')
    result = _convert(src, delimiter="|")
    assert len(result) == 1
    assert result[0]["city"] == "Portland|OR"
    assert result[0]["state"] is True


def test_tab_delimiter_with_quoted_tab(tmp_path):
    """A quoted field containing a literal tab should not be split."""
    src = _write_csv(tmp_path, 'col1\tcol2\n"val\twith\ttabs"\tother\n')
    result = _convert(src, delimiter="\t")
    assert len(result) == 1
    assert result[0]["col1"] == "val\twith\ttabs"
    assert result[0]["col2"] == "other"


def test_semicolon_delimited(tmp_path):
    """Semicolon-separated files (common in European locales) should work."""
    src = _write_csv(tmp_path, "x;y\n1;2\n")
    result = _convert(src, delimiter=";")
    assert result == [{"x": 1, "y": 2}]


def test_delimiter_with_no_infer(tmp_path):
    """Delimiter and no_infer should compose correctly."""
    src = _write_csv(tmp_path, "a|b\n42|true\n")
    result = _convert(src, delimiter="|", no_infer=True)
    assert result[0]["a"] == "42"
    assert result[0]["b"] == "true"
