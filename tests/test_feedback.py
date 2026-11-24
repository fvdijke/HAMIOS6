"""Feedbackformulier (Instellingen → Over) tegen een lokale nabootsing van feedback.php."""

import json
import os
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Server(BaseHTTPRequestHandler):
    received: list = []
    reply = (200, {"ok": True, "id": "abc123"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.received.append(json.loads(self.rfile.read(n)))
        code, body = self.reply
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_a):
        pass


class FeedbackTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), _Server)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/feedback.php"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        _Server.received = []
        _Server.reply = (200, {"ok": True, "id": "abc123"})
        self.env = mock.patch.dict(os.environ, {"HAMIOS_FEEDBACK_URL": self.url})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_payload_holds_only_what_the_form_shows(self):
        from hud.feedback import build_payload
        p = build_payload("tip", "  Nice map  ", "PA0XYZ", "a@b.nl", "nl", "map")
        self.assertEqual(set(p), {"kind", "message", "name", "email", "app", "os", "lang", "view"})
        self.assertEqual(p["message"], "Nice map")
        self.assertEqual(len(build_payload("tip", "x" * 9000)["message"]), 5000)

    def test_send_ok_and_errors(self):
        from hud.feedback import send
        self.assertEqual(send({"kind": "tip", "message": "hello"}), (True, ""))
        self.assertEqual(_Server.received[-1]["message"], "hello")
        _Server.reply = (429, {"ok": False, "error": "rate"})
        self.assertEqual(send({"kind": "tip", "message": "hello"}), (False, "rate"))
        with mock.patch.dict(os.environ, {"HAMIOS_FEEDBACK_URL": "http://127.0.0.1:9/x"}):
            self.assertEqual(send({"kind": "tip", "message": "hello"}, timeout=2), (False, "network"))

    def _form(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from modules.config import AppConfig
        from hud.feedback import FeedbackForm
        cfg = AppConfig()
        cfg.callsign = "PA0XYZ"
        return app, FeedbackForm(cfg, lambda: "console")

    def _wait(self, app, form):
        end = time.time() + 8
        while form._busy and time.time() < end:
            app.processEvents()
            time.sleep(0.02)
        app.processEvents()

    def test_form_sends_and_thanks(self):
        app, f = self._form()
        self.assertEqual(f.name.text(), "PA0XYZ")              # roepnaam voorgevuld, aanpasbaar
        self.assertFalse(f.send_btn.isEnabled())               # leeg: niet versturen
        f.kind.buttons()[2].setChecked(True)                   # probleem
        f.text.setPlainText("The map froze after switching language")
        self.assertTrue(f.send_btn.isEnabled())
        f.submit()
        self._wait(app, f)
        got = _Server.received[-1]
        self.assertEqual((got["kind"], got["view"], got["name"]), ("problem", "console", "PA0XYZ"))
        self.assertEqual(f.text.toPlainText(), "")             # verstuurd: leeg
        self.assertIn(f.status.text(), ("Thank you! Your feedback has been received.",
                                        "Dank je wel! Je feedback is ontvangen."))

    def test_form_keeps_text_on_failure(self):
        app, f = self._form()
        _Server.reply = (429, {"ok": False, "error": "rate"})
        f.text.setPlainText("Second message")
        f.submit()
        self._wait(app, f)
        self.assertEqual(f.text.toPlainText(), "Second message")   # niets kwijt
        self.assertTrue(f.send_btn.isEnabled())

    def test_bad_email_is_caught_before_sending(self):
        app, f = self._form()
        f.text.setPlainText("Hello there")
        f.email.setText("not-an-address")
        f.submit()
        self.assertEqual(_Server.received, [])
        self.assertFalse(f._busy)


if __name__ == "__main__":
    unittest.main()
