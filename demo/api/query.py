"""Vercel HTTP entry point. All question processing stays inside this function."""
import json
from http.server import BaseHTTPRequestHandler

from backend.fusion import validate_strategy
from backend.search import search, validate_query


class handler(BaseHTTPRequestHandler):
    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        if status == 405:
            self.send_header("Allow", "POST")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self.send_json(405, {"error": "Send your question with POST."})

    def do_POST(self) -> None:
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Send a JSON request."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                self.send_json(413 if length > 8192 else 400, {"error": "Invalid request size."})
                return
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            self.send_json(400, {"error": "Enter a valid JSON question."})
            return
        try:
            query = validate_query(payload)
            strategy = validate_strategy(payload.get("strategy", "weighted"))
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
            return
        self.send_json(200, search(query, strategy))
