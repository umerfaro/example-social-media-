import tempfile, unittest
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
import server
from providers import accounts as ac, composio_post as cp
import bridge


class SocialTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for obj, k, v in [
            (ac.config, "DATA_DIR", Path(t.name)),
            (cp, "connections", lambda p: [{"id": "ca_" + p, "user_id": "owner"}]),
        ]:
            m = patch.object(obj, k, v)
            m.start()
            self.addCleanup(m.stop)
        ac._write("composio.json", {"key": "fake-project-key"})
        self.client = TestClient(
            server.app, base_url="http://127.0.0.1", headers={"X-Manager": "1"}
        )

    def add(self, p):
        who = {
            "linkedin": {"id": "abc", "localizedFirstName": "Lin"},
            "twitter": {"data": {"username": "sample", "id": "123"}},
        }
        with patch.object(cp, "execute", return_value=who[p]) as call:
            r = self.client.post("/settings/composio-" + p, json={})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(call.call_args.args[2], "ca_" + p)
        return next(
            a for a in ac._all() if a["platform"] == p and a.get("via") == "composio"
        )

    def test_import(self):
        ac._put(dict(platform="linkedin", id="direct", name="Lin"))
        for p in ("linkedin", "twitter"):
            self.add(p)
            self.add(p)
        self.assertEqual(len(bridge.channels()), 3)
        self.assertTrue(all(not a["problem"] for a in bridge.channels()))
        self.assertNotIn("ca_linkedin", self.client.get("/accounts").text)
        with patch.object(cp, "connections", return_value=[]):
            r = self.client.post("/settings/composio-twitter", json={})
            self.assertIn("Auth Configs", r.json()["detail"])
        self.assertEqual(len(ac._all()), 3)

    def test_x(self):
        a = self.add("twitter")
        with (
            patch.object(bridge, "photo", return_value={}),
            patch.object(
                cp,
                "execute",
                side_effect=[
                    {"data": {"id": "11"}},
                    {"data": {"id": "12"}},
                    {"data": {"id": "99"}},
                ],
            ) as call,
        ):
            rid, _ = bridge.composio(a, [Path("a.jpg"), Path("b.jpg")], "hello", "")
            self.assertEqual(rid, "99")
            self.assertEqual(
                call.call_args.args[1],
                {"text": "hello", "media_media_ids": ["11", "12"]},
            )
            self.assertEqual(call.call_args.kwargs["user_id"], "owner")
        with (
            patch.object(bridge, "photo", return_value={}),
            patch.object(
                cp,
                "execute",
                return_value={"media_id": "11", "processing_info": {"state": "failed"}},
            ) as call,
        ):
            with self.assertRaises(RuntimeError):
                bridge.composio(a, [Path("x.mp4")], "hello", "")
            call.assert_called_once()

    def test_linkedin(self):
        a = self.add("linkedin")
        with (
            patch.object(bridge, "photo", return_value={}),
            patch.object(
                cp, "execute", return_value={"x_restli_id": "urn:li:share:3"}
            ) as call,
        ):
            bridge.composio(a, [Path("a.png")], "text", "")
            self.assertEqual(call.call_args.args[1]["author"], "urn:li:person:abc")
            self.assertEqual(call.call_args.args[1]["images"], [{}])
        with (
            patch.object(bridge, "photo", return_value={}),
            patch.object(
                cp,
                "execute",
                side_effect=[
                    {"video_urn": "urn:li:video:3", "status": "AVAILABLE"},
                    {"post_id": "vid"},
                ],
            ),
        ):
            self.assertEqual(
                bridge.composio(a, [Path("a.mp4")], "text", "Video")[0], "vid"
            )
        with (
            patch.object(bridge, "photo", return_value={}),
            patch.object(
                cp, "execute", return_value={"document_urn": "urn:li:document:3"}
            ),
            patch.object(
                cp,
                "_request",
                return_value={"status": 201, "headers": {"X-RestLi-Id": "ok"}},
            ) as proxy,
        ):
            self.assertEqual(
                bridge.composio(a, [Path("a.pdf")], "slides", "Title")[0], "ok"
            )
            self.assertEqual(
                proxy.call_args.kwargs["body"]["connected_account_id"], "ca_linkedin"
            )

    def test_text(self):
        for p in ("linkedin", "twitter"):
            a = self.add(p)
            with patch.object(cp, "execute", return_value={"id": "42"}) as call:
                self.assertEqual(bridge.composio(a, [], "text", "")[0], "42")
                self.assertEqual(call.call_args.args[2], "ca_" + p)
