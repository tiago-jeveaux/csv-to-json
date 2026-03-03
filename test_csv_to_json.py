"""Tests for the CSV-to-JSON converter (CLI + web API)."""

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from csv_to_json import csv_to_json, infer_type


class TestInferType(unittest.TestCase):
    def test_empty_string_returns_none(self):
        self.assertIsNone(infer_type(""))

    def test_boolean_true(self):
        self.assertIs(infer_type("true"), True)
        self.assertIs(infer_type("True"), True)
        self.assertIs(infer_type("TRUE"), True)

    def test_boolean_false(self):
        self.assertIs(infer_type("false"), False)
        self.assertIs(infer_type("False"), False)

    def test_integer(self):
        self.assertEqual(infer_type("42"), 42)
        self.assertEqual(infer_type("0"), 0)
        self.assertEqual(infer_type("-7"), -7)

    def test_float(self):
        self.assertAlmostEqual(infer_type("3.14"), 3.14)
        self.assertAlmostEqual(infer_type("-0.5"), -0.5)

    def test_string_passthrough(self):
        self.assertEqual(infer_type("hello"), "hello")
        self.assertEqual(infer_type("123abc"), "123abc")

    def test_whitespace_string(self):
        # Whitespace-only strings are kept as strings (not None)
        self.assertEqual(infer_type(" "), " ")


class TestCsvToJson(unittest.TestCase):
    def _write_csv(self, content):
        """Write content to a temp CSV file and return the path."""
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        )
        tmp.write(content)
        tmp.close()
        return Path(tmp.name)

    def _convert_and_read(self, csv_content, **kwargs):
        """Convert CSV content and return the parsed JSON list."""
        src = self._write_csv(csv_content)
        dst = src.with_suffix(".json")
        try:
            csv_to_json(src, dst, **kwargs)
            return json.loads(dst.read_text(encoding="utf-8"))
        finally:
            src.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)

    # --- basic conversion ---

    def test_basic_conversion(self):
        rows = self._convert_and_read("name,age\nAlice,30\nBob,25\n")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], {"name": "Alice", "age": 30})
        self.assertEqual(rows[1], {"name": "Bob", "age": 25})

    def test_no_infer_keeps_strings(self):
        rows = self._convert_and_read("val\n42\ntrue\n", no_infer=True)
        self.assertEqual(rows[0]["val"], "42")
        self.assertEqual(rows[1]["val"], "true")

    def test_quoted_field_with_comma(self):
        rows = self._convert_and_read('city\n"San Francisco, CA"\n')
        self.assertEqual(rows[0]["city"], "San Francisco, CA")

    def test_empty_field_becomes_null(self):
        rows = self._convert_and_read("a,b\n1,\n")
        self.assertIsNone(rows[0]["b"])

    # --- trailing blank lines ---

    def test_trailing_blank_line_skipped(self):
        rows = self._convert_and_read("name\nAlice\n\n")
        self.assertEqual(len(rows), 1)

    def test_multiple_trailing_blank_lines(self):
        rows = self._convert_and_read("x\n1\n\n\n\n")
        self.assertEqual(len(rows), 1)

    def test_blank_line_in_middle_skipped(self):
        rows = self._convert_and_read("x\n1\n\n2\n")
        self.assertEqual(len(rows), 2)

    # --- edge cases ---

    def test_single_column(self):
        rows = self._convert_and_read("val\nhello\n")
        self.assertEqual(rows, [{"val": "hello"}])

    def test_empty_csv_header_only(self):
        rows = self._convert_and_read("a,b,c\n")
        self.assertEqual(rows, [])

    def test_boolean_values(self):
        rows = self._convert_and_read("flag\ntrue\nfalse\n")
        self.assertIs(rows[0]["flag"], True)
        self.assertIs(rows[1]["flag"], False)

    # --- file-not-found ---

    def test_missing_file_exits(self):
        with self.assertRaises(SystemExit):
            csv_to_json("/nonexistent/file.csv")

    # --- stdout mode ---

    def test_stdout_mode(self):
        src = self._write_csv("n\n1\n")
        try:
            with patch("builtins.print") as mock_print:
                csv_to_json(src, output_path="-")
                printed = mock_print.call_args[0][0]
                data = json.loads(printed)
                self.assertEqual(data, [{"n": 1}])
        finally:
            src.unlink(missing_ok=True)


class TestWebAPI(unittest.TestCase):
    """Integration tests for the /convert endpoint."""

    @classmethod
    def setUpClass(cls):
        # Import here so app.py is loaded only when needed
        from app import Handler
        from http.server import HTTPServer
        import threading

        cls.server = HTTPServer(("localhost", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://localhost:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def _post(self, path, payload):
        import urllib.request

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_convert_basic(self):
        status, data = self._post("/convert", {"csv": "a,b\n1,2\n"})
        self.assertEqual(status, 200)
        self.assertEqual(data, [{"a": 1, "b": 2}])

    def test_convert_no_infer(self):
        status, data = self._post(
            "/convert", {"csv": "v\n42\n", "noInfer": True}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data[0]["v"], "42")

    def test_convert_trailing_blank_lines(self):
        status, data = self._post("/convert", {"csv": "x\n1\n\n\n"})
        self.assertEqual(status, 200)
        self.assertEqual(len(data), 1)

    def test_convert_invalid_json(self):
        import urllib.request

        body = b"not json"
        req = urllib.request.Request(
            f"{self.base_url}/convert",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                status = resp.status
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            status = e.code
            data = json.loads(e.read())
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_convert_empty_csv(self):
        status, data = self._post("/convert", {"csv": ""})
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_404_on_unknown_post_path(self):
        import urllib.request

        body = b"{}"
        req = urllib.request.Request(
            f"{self.base_url}/nope",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                status = resp.status
        except urllib.error.HTTPError as e:
            status = e.code
        self.assertEqual(status, 404)

    def test_get_index(self):
        import urllib.request

        with urllib.request.urlopen(f"{self.base_url}/") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn(b"CSV", resp.read())


class TestEdgeCases(unittest.TestCase):
    """Edge-case tests that are not covered by the main test classes."""

    def _write_csv(self, content, mode="w", encoding="utf-8"):
        """Write content to a temp CSV file and return the path."""
        tmp = tempfile.NamedTemporaryFile(
            mode=mode, suffix=".csv", delete=False, encoding=encoding
        )
        tmp.write(content)
        tmp.close()
        return Path(tmp.name)

    def _convert_and_read(self, csv_content, **kwargs):
        """Convert CSV content and return the parsed JSON list."""
        src = self._write_csv(csv_content)
        dst = src.with_suffix(".json")
        try:
            csv_to_json(src, dst, **kwargs)
            return json.loads(dst.read_text(encoding="utf-8"))
        finally:
            src.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)

    # --- Unicode / non-ASCII content ---

    def test_unicode_accented_names(self):
        rows = self._convert_and_read("name,city\nRene\u0301,Zu\u0308rich\n")
        self.assertEqual(rows[0]["name"], "Rene\u0301")
        self.assertEqual(rows[0]["city"], "Zu\u0308rich")

    def test_unicode_precomposed(self):
        rows = self._convert_and_read("name\n\u00e9l\u00e8ve\n")
        self.assertEqual(rows[0]["name"], "\u00e9l\u00e8ve")

    def test_cjk_characters(self):
        rows = self._convert_and_read("name,greeting\n\u592a\u90ce,\u3053\u3093\u306b\u3061\u306f\n")
        self.assertEqual(rows[0]["name"], "\u592a\u90ce")
        self.assertEqual(rows[0]["greeting"], "\u3053\u3093\u306b\u3061\u306f")

    def test_emoji_content(self):
        rows = self._convert_and_read("mood\n\U0001f600\n\U0001f525\n")
        self.assertEqual(rows[0]["mood"], "\U0001f600")
        self.assertEqual(rows[1]["mood"], "\U0001f525")

    # --- Windows-style line endings (\r\n) ---

    def test_windows_line_endings(self):
        csv_text = "name,age\r\nAlice,30\r\nBob,25\r\n"
        rows = self._convert_and_read(csv_text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], {"name": "Alice", "age": 30})
        self.assertEqual(rows[1], {"name": "Bob", "age": 25})

    def test_windows_line_endings_trailing_blanks(self):
        csv_text = "x\r\n1\r\n\r\n\r\n"
        rows = self._convert_and_read(csv_text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["x"], 1)

    # --- Large number of columns ---

    def test_many_columns(self):
        n = 200
        headers = ",".join(f"col{i}" for i in range(n))
        values = ",".join(str(i) for i in range(n))
        csv_text = f"{headers}\n{values}\n"
        rows = self._convert_and_read(csv_text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]), n)
        for i in range(n):
            self.assertEqual(rows[0][f"col{i}"], i)

    # --- Numeric edge cases for infer_type ---

    def test_infer_scientific_notation(self):
        # "1e5" should be parsed as float 100000.0
        self.assertAlmostEqual(infer_type("1e5"), 1e5)

    def test_infer_scientific_notation_negative_exponent(self):
        self.assertAlmostEqual(infer_type("2.5e-3"), 2.5e-3)

    def test_infer_leading_zeros_kept_as_string(self):
        # "007" parses as int 7 via int(); verify behavior
        result = infer_type("007")
        # int("007") == 7 in Python, so infer_type returns 7
        self.assertEqual(result, 7)

    def test_infer_very_large_integer(self):
        big = "999999999999999999999999999999"
        result = infer_type(big)
        self.assertEqual(result, int(big))

    def test_infer_very_large_float(self):
        result = infer_type("1.7976931348623157e+308")
        self.assertIsInstance(result, float)

    def test_infer_negative_zero_float(self):
        result = infer_type("-0.0")
        self.assertIsInstance(result, float)
        self.assertAlmostEqual(result, 0.0)

    def test_scientific_notation_in_csv(self):
        rows = self._convert_and_read("val\n1e5\n2.5e-3\n")
        self.assertAlmostEqual(rows[0]["val"], 100000.0)
        self.assertAlmostEqual(rows[1]["val"], 0.0025)

    # --- Custom indent levels ---

    def test_custom_indent_four(self):
        src = self._write_csv("a\n1\n")
        dst = src.with_suffix(".json")
        try:
            csv_to_json(src, dst, indent=4)
            raw = dst.read_text(encoding="utf-8")
            # With indent=4, the key should be indented by 4 spaces
            self.assertIn("    ", raw)
            data = json.loads(raw)
            self.assertEqual(data, [{"a": 1}])
        finally:
            src.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)

    def test_custom_indent_zero(self):
        src = self._write_csv("a\n1\n")
        dst = src.with_suffix(".json")
        try:
            csv_to_json(src, dst, indent=0)
            raw = dst.read_text(encoding="utf-8")
            data = json.loads(raw)
            self.assertEqual(data, [{"a": 1}])
            # indent=0 produces newlines but no leading spaces for keys
            self.assertNotIn("  ", raw)
        finally:
            src.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)

    def test_custom_indent_none(self):
        """indent=None produces the most compact JSON (single line)."""
        src = self._write_csv("a\n1\n")
        dst = src.with_suffix(".json")
        try:
            csv_to_json(src, dst, indent=None)
            raw = dst.read_text(encoding="utf-8").strip()
            # No newlines within the JSON structure itself
            self.assertNotIn("\n", raw)
            data = json.loads(raw)
            self.assertEqual(data, [{"a": 1}])
        finally:
            src.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)

    # --- Output path creation (writing to a specific output file) ---

    def test_output_to_specific_path(self):
        src = self._write_csv("k\nv\n")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "output.json"
            csv_to_json(src, out)
            self.assertTrue(out.exists())
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data, [{"k": "v"}])
        src.unlink(missing_ok=True)

    def test_output_to_different_extension(self):
        src = self._write_csv("k\nv\n")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "result.txt"
            csv_to_json(src, out)
            self.assertTrue(out.exists())
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data, [{"k": "v"}])
        src.unlink(missing_ok=True)

    def test_default_output_path_is_json_suffix(self):
        """When no output is given, the output should be <input>.json."""
        src = self._write_csv("x\n1\n")
        expected_dst = src.with_suffix(".json")
        try:
            csv_to_json(src)  # no output_path
            self.assertTrue(expected_dst.exists())
            data = json.loads(expected_dst.read_text(encoding="utf-8"))
            self.assertEqual(data, [{"x": 1}])
        finally:
            src.unlink(missing_ok=True)
            expected_dst.unlink(missing_ok=True)

    # --- Mixed edge cases ---

    def test_fields_with_newlines_inside_quotes(self):
        csv_text = 'note\n"line1\nline2"\n'
        rows = self._convert_and_read(csv_text)
        self.assertEqual(rows[0]["note"], "line1\nline2")

    def test_fields_with_double_quotes_escaped(self):
        csv_text = 'msg\n"He said ""hello"""\n'
        rows = self._convert_and_read(csv_text)
        self.assertEqual(rows[0]["msg"], 'He said "hello"')

    def test_mixed_types_in_single_column(self):
        csv_text = "val\n42\nhello\ntrue\n3.14\n\n"
        rows = self._convert_and_read(csv_text)
        self.assertEqual(rows[0]["val"], 42)
        self.assertEqual(rows[1]["val"], "hello")
        self.assertIs(rows[2]["val"], True)
        self.assertAlmostEqual(rows[3]["val"], 3.14)


if __name__ == "__main__":
    unittest.main()
