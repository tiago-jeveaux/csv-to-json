#!/usr/bin/env python3
"""Simple web frontend for the CSV-to-JSON converter."""

import csv
import io
import json
import os
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

# Reuse infer_type from csv_to_json.py
from csv_to_json import infer_type

HOST = "localhost"
PORT = int(os.environ.get("PORT", 8000))
INDEX = Path(__file__).parent / "index.html"
MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MB


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(INDEX.read_bytes())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/convert":
            self.send_error(404)
            return

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > MAX_BODY_BYTES:
            self.send_json(413, {"error": f"Payload too large (max {MAX_BODY_BYTES // (1024*1024)} MB)"})
            return
        body = self.rfile.read(content_length)

        try:
            payload = json.loads(body)
            csv_text = payload.get("csv", "")
            no_infer = payload.get("noInfer", False)
            delimiter = payload.get("delimiter", ",")
        except (json.JSONDecodeError, AttributeError):
            self.send_json(400, {"error": "Invalid JSON payload"})
            return

        try:
            reader = csv.DictReader(io.StringIO(csv_text), delimiter=delimiter)
            rows = []
            for row in reader:
                # Skip blank rows (e.g. trailing newlines)
                if all(v == "" for v in row.values()):
                    continue
                if no_infer:
                    rows.append(dict(row))
                else:
                    rows.append({k: infer_type(v) for k, v in row.items()})
            self.send_json(200, rows)
        except csv.Error as e:
            self.send_json(400, {"error": f"CSV parse error: {e}"})

    def send_json(self, status, data):
        body = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # Silence per-request log lines
    def log_message(self, format, *args):
        pass


def main():
    server = HTTPServer((HOST, PORT), Handler)
    print(f"Serving on http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
