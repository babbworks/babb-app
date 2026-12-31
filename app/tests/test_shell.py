"""The Stream app served by the station, against the real Writer. Demo data."""
import json
import pathlib
import threading
import unittest
import urllib.error
import urllib.request

import test_app

from babb_app import shell, station

KEY = "page-key"


@unittest.skipIf(getattr(test_app.App, "__unittest_skip__", False), "needs repos")
class Shell(unittest.TestCase):
    """App's station and board, without running App's own tests again."""
    setUpClass = classmethod(test_app.App.setUpClass.__func__)
    tearDownClass = classmethod(test_app.App.tearDownClass.__func__)

    def setUp(self):
        test_app.App.setUp(self)
        self.server = shell.make_server(self.station, 0, KEY)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(),
                                 self.server.server_close(), thread.join()))
        self.board = self.config["board"]

    def get(self, path, **headers):
        return self.send(path, None, headers)

    def post(self, path, body, key=KEY, **headers):
        headers = {"X-Stream-Token": key, "Content-Type": "application/json",
                   **headers}
        return self.send(path, json.dumps(body).encode(), headers)

    def send(self, path, data, headers):
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=90) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def ask(self, sensitivity="private"):
        status, out = self.post("/api/questions/capture", {
            "board": self.board, "principal": "morgen", "topic": "stream",
            "sensitivity": sensitivity, "text": "Demo: who is the customer?",
            "request_key": "q1", "stance": "solo"})
        self.assertEqual(status, 200, out)
        return json.loads(out)["capture"]["act_digest"]

    def assemble(self, route, **body):
        status, out = self.post("/api/assemble/call", {
            "path": "/api/" + route, "body": {"board": self.board, **body}})
        self.assertEqual(status, 200, out)
        return json.loads(out)

    def test_the_page_carries_neither_token(self):
        status, page = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("<title>Stream</title>", page)
        self.assertNotIn("__STREAM_TOKEN__", page)
        self.assertNotIn(self.w.token, page)
        self.assertNotIn(KEY, page)

    def test_the_page_opens_on_this_board_as_this_owner(self):
        _, page = self.get("/")
        self.assertIn(f'window.STATION_BOARD="{self.board}"', page)
        self.assertNotIn("'morgen'", page)

    def test_it_serves_its_screens_and_nothing_beside_them(self):
        _, page = self.get("/")
        self.assertIn('<script src="/screens/dispatch.js">', page)
        self.assertEqual(self.get("/screens/dispatch.js")[0], 200)
        for path in ("/screens/../server.py", "/screens/%2e%2e/server.py",
                     "/screens/nothing.js", "/server.py"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_switching_board_is_shared_with_the_command_line(self):
        child = self.board + "-yard"
        status, out = self.post("/api/writer/provision", {
            "board": child, "owner": "morgen", "parent": self.board})
        self.assertEqual(status, 200, out)
        status, out = self.post("/api/station/board", {"board": child})
        self.assertEqual(status, 200, out)
        self.assertEqual(station.load_config()["board"], child)
        self.assertIn(f'window.STATION_BOARD="{child}"', self.get("/")[1])
        self.assertEqual(
            self.post("/api/station/board", {"board": "no-such"})[0], 400)

    def test_awaiting_me_needs_no_pasted_proof(self):
        digest = self.ask()
        self.assemble("dispatch/assign", capture_digest=digest, agent="claude",
                      topic="stream", sensitivity="private", request_key="a1")
        status, out = self.post("/api/writer/boards/awaiting", {})
        self.assertEqual(status, 200, out)
        mine = [r for r in json.loads(out)["boards"] if r["name"] == self.board]
        self.assertEqual(mine[0]["status"], "verified", out)

    def test_it_needs_the_page_key_and_the_right_host(self):
        body = {"board": self.board}
        self.assertEqual(self.post("/api/questions/list", body, key="no")[0], 401)
        self.assertEqual(self.post("/api/questions/list", body,
                                   Host="evil.example")[0], 403)
        self.assertEqual(self.post("/api/questions/list", body,
                                   Origin="http://evil.example")[0], 403)
        self.assertEqual(self.get("/api/writer/boards")[0], 401)

    def test_private_entries_read_without_pasting_anything(self):
        digest = self.ask()
        status, out = self.post("/api/questions/list", {"board": self.board})
        self.assertEqual(status, 200, out)
        self.assertTrue(json.loads(out)["reveal"]["allowed"], out)
        status, out = self.post("/api/questions/read",
                                {"board": self.board, "digest": digest})
        self.assertIn("who is the customer", out)

    def test_a_question_is_dispatched_and_listed_with_no_claim_pasted(self):
        digest = self.ask()
        done = self.assemble("dispatch/assign", capture_digest=digest,
                             agent="claude", topic="stream",
                             sensitivity="private", request_key="a1")
        self.assertEqual(done["status"], "accepted", done)
        listed = self.assemble("dispatch/list")
        self.assertEqual(len(listed["items"]), 1, listed)

    def test_the_page_cannot_say_who_it_is(self):
        digest = self.ask()
        done = self.assemble("dispatch/assign", capture_digest=digest,
                             agent="claude", topic="stream",
                             sensitivity="private", request_key="a1",
                             principal="someone-else",
                             identity={"forged": True},
                             viewer_envelope={"forged": True})
        self.assertEqual(done["status"], "accepted", done)


if __name__ == "__main__":
    unittest.main()
