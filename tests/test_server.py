import json
import threading
import unittest
from http.client import HTTPConnection

from adaptive_lighting.config import SystemConfig
from adaptive_lighting.live import LiveSession
from adaptive_lighting.server import HOST, open_server

JSON = {"Content-Type": "application/json"}


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.session = LiveSession(SystemConfig())
        self.server = open_server(18650, self.session)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def request(self, method, path, body=None, headers={}):
        connection = HTTPConnection(HOST, self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(method, path, body, headers)
        return connection.getresponse()

    def test_serves_the_setup(self):
        response = self.request("GET", "/api/setup")
        self.assertEqual(response.status, 200)
        self.assertEqual(len(json.load(response)["lamp_positions_m"]), 12)

    def test_streams_the_state(self):
        response = self.request("GET", "/api/stream")
        line = response.readline().decode()
        self.assertTrue(line.startswith("data: "))
        self.assertIn("duties", json.loads(line[6:]))

    def test_applies_commands(self):
        body = json.dumps({"type": "scenario", "value": "bos-yol"})
        self.assertEqual(self.request("POST", "/api/command", body, JSON).status, 200)
        self.assertEqual(self.session.state()["scenario"], "bos-yol")

    def test_refuses_bad_requests(self):
        cases = (
            ("POST", "/api/command", "{", JSON, 400),
            ("POST", "/api/command", "{}", JSON, 400),
            ("POST", "/api/command", "x" * 5000, JSON, 400),
            ("POST", "/api/command", "{}", {"Content-Type": "text/plain"}, 403),
            ("GET", "/api/setup", None, {"Host": "example.com"}, 403),
            ("GET", "/../cli.py", None, {}, 404),
        )
        for method, path, body, headers, status in cases:
            with self.subTest(path=path, body=body and body[:3], headers=headers):
                self.assertEqual(self.request(method, path, body, headers).status, status)

    def test_uses_the_next_port_if_one_is_taken(self):
        with open_server(self.server.server_port, self.session) as second:
            self.assertNotEqual(second.server_port, self.server.server_port)


if __name__ == "__main__":
    unittest.main()
