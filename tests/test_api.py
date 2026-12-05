"""Automated tests for REST API Health & JSON Validator."""

import http.client
import json
import threading
import unittest

from app import create_server


class RestApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, method: str, path: str, body: dict | str | None = None) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            payload = None
            headers = {}
            if body is not None:
                payload = body if isinstance(body, str) else json.dumps(body)
                headers["Content-Type"] = "application/json"

            conn.request(method, path, body=payload, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw)
        finally:
            conn.close()

    def test_health_endpoint(self) -> None:
        status, data = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertIn("uptime_seconds", data)

    def test_validate_json_success_and_missing_keys(self) -> None:
        status, data = self.request(
            "POST",
            "/api/validate-json",
            {
                "payload": {"task_id": "t1", "winner": "A"},
                "required_keys": ["task_id", "winner", "notes"],
            },
        )
        self.assertEqual(status, 200)
        self.assertFalse(data["valid"])
        self.assertEqual(data["missing_keys"], ["notes"])

    def test_validate_json_malformed_body_returns_400(self) -> None:
        status, data = self.request("POST", "/api/validate-json", "{bad-json")
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_annotations_create_and_list(self) -> None:
        status, created = self.request(
            "POST",
            "/api/annotations",
            {"task_id": "t-42", "label": "accurate", "score": 5, "notes": "Clean JSON"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(created["annotation"]["task_id"], "t-42")

        list_status, listing = self.request("GET", "/api/annotations")
        self.assertEqual(list_status, 200)
        self.assertGreaterEqual(listing["count"], 1)

    def test_audit_headers_and_404(self) -> None:
        status, report = self.request(
            "POST",
            "/api/audit-headers",
            {"headers": {"Content-Type": "application/json", "X-Frame-Options": "DENY"}},
        )
        self.assertEqual(status, 200)
        self.assertTrue(report["json_content_type"])
        self.assertIn("content-security-policy", report["missing_headers"])

        not_found_status, _ = self.request("GET", "/api/does-not-exist")
        self.assertEqual(not_found_status, 404)


if __name__ == "__main__":
    unittest.main()
