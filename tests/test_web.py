import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

from voiceaudit.web import SAMPLES, Handler


class WebDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.open = build_opener(ProxyHandler({})).open

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def check(self, text):
        with self.open(self.url, urlencode({"call": text}).encode(), timeout=5) as reply:
            return reply.read().decode()

    def test_page_loads(self):
        with self.open(self.url + "?sample=junk", timeout=5) as reply:
            self.assertIn("Voice Call Safety Checker", reply.read().decode())

    def test_samples_give_expected_verdicts(self):
        expected = {"Good call": "PASS", "Threat": "FAIL", "No consent": "FAIL",
                    "Late night": "FAIL", "Broken data": "UNAUDITABLE"}
        for name, status in expected.items():
            self.assertIn(f"<h2>{status}</h2>", self.check(SAMPLES[name]), name)

    def test_pasted_html_is_escaped(self):
        self.assertNotIn("<script>", self.check("</textarea><script>alert(1)</script>"))


if __name__ == "__main__":
    unittest.main()
