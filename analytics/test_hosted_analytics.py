"""Hosted-mode regression checks. No network outside loopback."""
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from local_analytics import handler, API

class HostedModeTests(unittest.TestCase):
    def setUp(self):
        self.calls = 0
        def report():
            self.calls += 1
            raise RuntimeError("intentional unavailable fixture")
        self.server = HTTPServer(("127.0.0.1", 0), handler(provider=report, allowed_hosts=("Northstar.Example.org", "northstar.example.org:443")))
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=2)

    def request(self, method="GET", host="northstar.example.org", extra=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            headers = {"Host": host}
            headers.update(extra or {})
            conn.request(method, API, headers=headers)
            response = conn.getresponse()
            self.last_headers = response.headers
            return response.status, response.read()
        finally:
            conn.close()

    def test_allowed_hosts_reach_native_provider(self):
        for host in ("northstar.example.org", "northstar.example.org:443", "NORTHSTAR.example.ORG"):
            self.assertEqual(self.request(host=host)[0], 503)
        self.assertEqual(self.calls, 3)

    def test_unlisted_and_spoofed_hosts_denied(self):
        for host in ("evil.example.org", "127.0.0.1", "northstar.example.org.evil.org", ""):
            self.assertEqual(self.request(host=host)[0], 400)
        self.assertEqual(self.request(host="evil.example.org", extra={"X-Forwarded-Host": "northstar.example.org"})[0], 400)
        self.assertEqual(self.calls, 0)

    def test_mutations_rejected(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            self.assertEqual(self.request(method=method)[0], 405)
            self.assertEqual(self.last_headers["Allow"], "GET")
        self.assertEqual(self.calls, 0)

    def test_cross_site_denied(self):
        self.assertEqual(self.request(extra={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.calls, 0)

if __name__ == "__main__":
    unittest.main()
