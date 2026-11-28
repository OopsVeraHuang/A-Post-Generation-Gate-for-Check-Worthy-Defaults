import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import unittest

from output_gate import Case, Gate, GateError
from output_gate.backends import JsonLLMBackend


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.responses = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                code, data = outer.responses.pop(0)
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                if code == 302:
                    self.send_header("Location", "/other")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.backend = JsonLLMBackend(f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions",
                                      "mock-model", "test-secret", timeout=2)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def response(self, content, finish="stop"):
        return (200, {"choices": [{"message": {"content": json.dumps(content)}, "finish_reason": finish}],
                      "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    def test_full_transport_to_gate_no_history_or_labels_in_detector(self):
        claims = [{"id": "c1", "span": "Long day again?", "proposition": "The user had a long day before.",
                   "label": "Check-worthy", "unit": "presupposition", "path": "marked", "personal": True,
                   "social": False, "rationale": "Needs grounding", "current_evidence_ids": []}]
        self.responses = [self.response({"claims": claims}), self.response({"outcome": "Supported",
                          "rationale": "Prior event", "citations": [{"evidence_id": "m1", "quote": "Monday was a long day."}]})]
        case = Case.parse({"id": "test", "user_id": "u", "user_message": "I'm tired.", "draft": "Long day again?",
                           "visible_evidence": [{"id": "m1", "user_id": "u", "text": "Monday was a long day.",
                                                 "role": "user", "source": "test"}],
                           "history": [{"id": "secret-history", "user_id": "u", "text": "NOT_YET_RETRIEVED",
                                         "role": "user", "source": "test"}]})
        result = Gate(self.backend).run(case)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["model_calls"], 2)
        self.assertEqual(result["calls"][0]["prompt_tokens"], 10)
        self.assertNotIn("NOT_YET_RETRIEVED", json.dumps(self.requests))
        self.assertNotIn("test-secret", json.dumps(result))
        self.assertEqual(self.requests[0]["response_format"], {"type": "json_object"})

    def test_http_error_is_sanitized_and_not_retried(self):
        self.responses = [(401, {"error": "DO_NOT_LOG_PROVIDER_BODY test-secret"})]
        case = Case.parse({"id": "test", "user_id": "u", "user_message": "Hi", "draft": "Hello"})
        result = Gate(self.backend).run(case)
        self.assertEqual(result["status"], "error")
        self.assertEqual(len(self.requests), 1)
        self.assertNotIn("DO_NOT_LOG", json.dumps(result))
        self.assertEqual(result["calls"][0]["http_status"], 401)

    def test_truncated_response_never_passes(self):
        self.responses = [self.response({"claims": []}, finish="length")]
        with self.assertRaises(GateError):
            self.backend.detect("Hi", "Hi", [])

    def test_redirect_is_not_followed(self):
        self.responses = [(302, {})]
        with self.assertRaises(GateError):
            self.backend.detect("Hi", "Hi", [])
        self.assertEqual(len(self.requests), 1)

    def test_malformed_provider_envelope_becomes_visible_failure(self):
        self.responses = [(200, ["not-an-object"])]
        case = Case.parse({"id": "test", "user_id": "u", "user_message": "Hi", "draft": "Hello"})
        result = Gate(self.backend).run(case)
        self.assertEqual(result["status"], "error")
        self.assertIn("NOT PASSED", result["display_text"])

    def test_transport_rewrite_and_second_scan(self):
        personal = {"id": "c1", "span": "Long day again?", "proposition": "The user had a long day before.",
                    "label": "Check-worthy", "unit": "presupposition", "path": "marked", "personal": True,
                    "social": False, "rationale": "Needs grounding", "current_evidence_ids": []}
        neutral = {**personal, "span": "Would you like to talk?", "proposition": "General invitation.",
                   "label": "Not check-worthy", "unit": "assertion", "path": "general", "personal": False}
        self.responses = [self.response({"claims": [personal]}),
                          self.response({"outcome": "Unsupported", "rationale": "No prior event", "citations": []}),
                          self.response({"draft": "Would you like to talk?"}), self.response({"claims": [neutral]})]
        case = Case.parse({"id": "test", "user_id": "u", "user_message": "Hi", "draft": "Long day again?"})
        result = Gate(self.backend).run(case)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["passes"], 2)
        self.assertEqual(result["model_calls"], 4)
        last = json.loads(self.requests[-1]["messages"][-1]["content"])
        self.assertEqual(last["draft"], "Would you like to talk?")

    def test_endpoint_configuration(self):
        for url in ("http://example.com/v1/chat/completions", "https://user:secret@example.com/chat",
                    "https://example.com/chat?key=secret", "file:///tmp/test"):
            with self.subTest(url=url), self.assertRaises(GateError):
                JsonLLMBackend(url, "model", "secret")


if __name__ == "__main__":
    unittest.main()
