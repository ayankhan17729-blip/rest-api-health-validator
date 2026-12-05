"""REST API Deployment & JSON Response Validator using Python 3 standard library."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time
from typing import Any

APP_VERSION = "1.0.0"
STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"
RECOMMENDED_SECURITY_HEADERS = (
    "content-type",
    "x-content-type-options",
    "x-frame-options",
    "strict-transport-security",
    "content-security-policy",
    "cache-control",
)


class AppState:
    """Thread-safe in-memory state for uptime and annotation records."""

    def __init__(self) -> None:
        self.start_time = time.monotonic()
        self.lock = threading.Lock()
        self.annotations: list[dict[str, Any]] = []
        self._next_id = 1

    def add_annotation(self, task_id: str, label: str, score: int, notes: str) -> dict[str, Any]:
        """Store a new annotation record and return it."""
        with self.lock:
            record = {
                "id": self._next_id,
                "task_id": task_id,
                "label": label,
                "score": score,
                "notes": notes,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            self._next_id += 1
            self.annotations.append(record)
            return record

    def list_annotations(self) -> list[dict[str, Any]]:
        """Return a snapshot list of stored annotations."""
        with self.lock:
            return list(self.annotations)


def validate_json_payload(body: dict[str, Any]) -> dict[str, Any]:
    """Validate that payload is a JSON object containing all required keys."""
    payload = body.get("payload")
    required_keys = body.get("required_keys", [])

    if not isinstance(payload, dict):
        raise ValueError("'payload' must be a JSON object.")
    if not isinstance(required_keys, list) or not all(isinstance(k, str) for k in required_keys):
        raise ValueError("'required_keys' must be a list of strings.")

    missing = [key for key in required_keys if key not in payload or payload[key] in (None, "")]
    present = [key for key in required_keys if key not in missing]

    return {
        "valid": len(missing) == 0,
        "missing_keys": missing,
        "present_keys": present,
        "total_keys_in_payload": len(payload),
    }


def audit_http_headers(headers: dict[str, Any]) -> dict[str, Any]:
    """Audit HTTP response headers for API correctness and baseline security."""
    if not isinstance(headers, dict):
        raise ValueError("'headers' must be a JSON object mapping header names to values.")

    normalized = {str(k).strip().lower(): str(v).strip() for k, v in headers.items()}
    present = [h for h in RECOMMENDED_SECURITY_HEADERS if h in normalized and normalized[h]]
    missing = [h for h in RECOMMENDED_SECURITY_HEADERS if h not in present]

    content_type_ok = "application/json" in normalized.get("content-type", "").lower()
    score = round((len(present) / len(RECOMMENDED_SECURITY_HEADERS)) * 100)

    return {
        "score_percent": score,
        "json_content_type": content_type_ok,
        "present_headers": present,
        "missing_headers": missing,
    }


def make_handler(state: AppState):
    """Build a request handler class bound to an AppState instance."""

    class ValidatorHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return  # Keep test and CLI output clean

        def _send_json(self, status_code: int, data: dict[str, Any]) -> None:
            encoded = json.dumps(data, indent=2).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(encoded)

        def _read_json_body(self) -> dict[str, Any]:
            length_raw = self.headers.get("Content-Length", "0")
            try:
                length = int(length_raw)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header.") from exc

            if length <= 0 or length > 1_000_000:
                raise ValueError("Request body must be non-empty and under 1 MB.")

            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Malformed JSON request body.") from exc

            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object.")
            return parsed

        def do_GET(self) -> None:
            if self.path == "/":
                if not STATIC_INDEX.exists():
                    self._send_json(404, {"error": "UI file not found"})
                    return
                html = STATIC_INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if self.path == "/api/health":
                uptime = round(time.monotonic() - state.start_time, 3)
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "version": APP_VERSION,
                        "uptime_seconds": uptime,
                    },
                )
                return

            if self.path == "/api/annotations":
                items = state.list_annotations()
                self._send_json(200, {"count": len(items), "annotations": items})
                return

            self._send_json(404, {"error": "Endpoint not found", "path": self.path})

        def do_POST(self) -> None:
            try:
                body = self._read_json_body()
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return

            if self.path == "/api/validate-json":
                try:
                    result = validate_json_payload(body)
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, result)
                return

            if self.path == "/api/audit-headers":
                try:
                    result = audit_http_headers(body.get("headers"))
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, result)
                return

            if self.path == "/api/annotations":
                task_id = body.get("task_id")
                label = body.get("label")
                score = body.get("score")
                notes = body.get("notes", "")

                if not isinstance(task_id, str) or not task_id.strip():
                    self._send_json(400, {"error": "'task_id' must be a non-empty string."})
                    return
                if not isinstance(label, str) or not label.strip():
                    self._send_json(400, {"error": "'label' must be a non-empty string."})
                    return
                if not isinstance(score, int) or isinstance(score, bool) or not (1 <= score <= 5):
                    self._send_json(400, {"error": "'score' must be an integer between 1 and 5."})
                    return
                if not isinstance(notes, str):
                    self._send_json(400, {"error": "'notes' must be a string."})
                    return

                created = state.add_annotation(task_id.strip(), label.strip(), score, notes.strip())
                self._send_json(201, {"message": "Annotation recorded", "annotation": created})
                return

            self._send_json(404, {"error": "Endpoint not found", "path": self.path})

    return ValidatorHandler


def create_server(host: str = "0.0.0.0", port: int = 8000) -> ThreadingHTTPServer:
    """Create and configure the HTTP server without starting the forever loop."""
    state = AppState()
    return ThreadingHTTPServer((host, port), make_handler(state))


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    server = create_server("0.0.0.0", port)
    print(f"REST API Health Validator listening on http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
