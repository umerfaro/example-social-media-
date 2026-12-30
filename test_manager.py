"""Offline smoke tests. Never start the production queue."""

import io, time, uuid, unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from PIL import Image
import server as s


def account(p, via="composio"):
    return dict(
        id=p, platform=p, via=via, label=p, name=p, problem="", limit=s.b.LIMIT[p]
    )


class Manager(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        (self.data / "media").mkdir()
        for obj, key, val in [
            (s, "DATA", self.data),
            (s.b.ac.config, "DATA_DIR", self.data),
            (s, "MEDIA", self.data / "media"),
            (s.b, "channels", lambda: [account("instagram"), account("facebook")]),
            (s.b.ac, "get", account),
        ]:
            m = patch.object(obj, key, val)
            m.start()
            self.addCleanup(m.stop)
        s.setup()
        self.client = TestClient(
            s.app, base_url="http://127.0.0.1", headers={"X-Manager": "1"}
        )
        pic = io.BytesIO()
        Image.new("RGB", (100, 100)).save(pic, format="PNG")
        self.f = self.client.post(
            "/media", files={"file": ("photo.png", pic.getvalue())}
        ).json()
        self.plan = dict(
            batch=str(uuid.uuid4()),
            targets=[
                dict(
                    account=p,
                    files=[self.f["id"]],
                    caption=p,
                    hashtags="testing, #sample",
                    when=time.time() + 3600 + i * 600,
                )
                for i, p in enumerate(["instagram", "facebook"])
            ],
        )

    def test_local_request_boundaries(self):
        bare = TestClient(s.app, base_url="http://127.0.0.1")
        for path in ("/jobs", "/settings", "/accounts", "/library"):
            self.assertEqual(bare.get(path).status_code, 403)
        for path in ("/", "/app.js", "/studio.js", "/workflow.js"):
            self.assertEqual(bare.get(path).status_code, 200)
        self.assertEqual(bare.get("/oauth/youtube/callback", follow_redirects=False).status_code, 303)
        media = "/media/" + self.f["id"]
        self.assertEqual(bare.get(media).status_code, 200)
        self.assertEqual(bare.get(media, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        for method in ("GET", "POST"):
            r = self.client.request(method, "/jobs", headers={"Origin": "https://example.org"})
            self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get("/jobs").headers["referrer-policy"], "no-referrer")

    def test_private_validation_errors(self):
        r = self.client.post("/settings/composio", json={"key": ["test-only-marker"]})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("test-only-marker", r.text)

    def test_request_limits(self):
        for path, size in (("/jobs", 17), ("/media", 514)):
            r = self.client.post(path, headers={"Content-Length": str(size * 1024**2)})
            self.assertEqual(r.status_code, 413)
        r = self.client.post("/jobs", headers={"Transfer-Encoding": "chunked"})
        self.assertEqual(r.status_code, 411)

    def test_failed_media_cleanup(self):
        before = set(s.MEDIA.iterdir())
        with patch.object(s.subprocess, "check_output", side_effect=ValueError):
            r = self.client.post("/media", files={"file": ("fixture.mp4", b"0000ftyp")})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(s.MEDIA.iterdir()), before)

    def test_oauth_verifier_lifetime(self):
        ac = s.b.ac
        with patch.object(ac, "_states", {}), patch.object(ac, "_pkce", {}):
            with patch.object(ac.time, "time", return_value=1):
                old = ac._new_state("twitter")
                ac._pkce[old] = "old"
            active = ac._new_state("twitter")
            self.assertNotIn(old, ac._pkce)
            ac._pkce[active] = "current"
            self.assertEqual(ac._take_state(active, "twitter"), "current")
            self.assertNotIn(active, ac._pkce)
            with self.assertRaises(ValueError):
                ac._take_state(active, "twitter")

    def test_connections(self):
        for platform in ("youtube", "twitter", "linkedin", "tiktok"):
            result = self.client.post(
                "/settings/" + platform,
                json={"client": "test-only-id", "key": "test-only-secret"},
            )
            assert result.status_code == 200
            assert "test-only-secret" not in result.text
            assert result.json()["url"].startswith("https://")
        result = self.client.get("/settings")
        assert (
            "test-only-secret" not in result.text and "test-only-id" not in result.text
        )
        assert (
            result.json()["youtube"]["redirect"]
            == "http://127.0.0.1:8787/oauth/youtube/callback"
        )
        assert (
            self.client.get(
                "/oauth/youtube/callback?state=invalid&code=invalid",
                follow_redirects=False,
            ).headers["location"]
            == "/#failed"
        )
        with patch("connections.httpx.get") as check:
            check.return_value.json.return_value = {"items": []}
            result = self.client.post(
                "/settings/composio", json={"key": "test-only-secret"}
            )
            assert result.status_code == 200 and s.b.cp.ready()
            assert "test-only-secret" not in self.client.get("/accounts").text
        with patch.object(
            s.b.z, "_list_accounts", return_value=[dict(platform="linkedin", id="mock")]
        ):
            assert (
                self.client.post(
                    "/settings/zernio", json={"key": "test-only-secret"}
                ).status_code
                == 200
            )
            assert s.b.ac._all()[0]["platform"] == "linkedin"

    def test_formatted_caption(self):
        caption = "𝗙𝗶𝗿𝘀𝘁 𝗹𝗶𝗻𝗲\n\nA 𝘲𝘶𝘪𝘤𝘬 note\n• One\n• Two"
        self.plan["targets"][0]["caption"] = caption
        assert self.client.post("/jobs", json=self.plan).status_code == 200
        assert s.jobs()[0]["data"]["text"] == caption + "\n\n#testing #sample"

    def test_queue(self):
        for _ in range(2):
            assert self.client.post("/jobs", json=self.plan).status_code == 200
        a, b = s.jobs()
        assert a["data"]["text"] == "instagram\n\n#testing #sample"
        assert b["data"]["text"].startswith("facebook") and a["due"] < b["due"]
        s.change(a["id"])
        s.change(b["id"], time.time() + 100)
        assert not s.claim()
        with s.db() as c:
            c.execute("UPDATE jobs SET due=?", (time.time() - 1,))
        job = s.claim()
        assert job["id"] == b["id"] and not s.claim()
        with patch.object(
            s.b, "send", return_value=("remote", "https://example.org")
        ) as send:
            s.work(job)
            send.assert_called_once()
        assert {x["state"] for x in s.jobs()} == {"cancelled", "posted"}

    def test_validation(self):
        self.plan["targets"][1]["files"] = ["bad"]
        assert self.client.post("/jobs", json=self.plan).status_code == 400
        assert s.jobs() == []
        assert (
            self.client.post(
                "/jobs", json=self.plan, headers={"origin": "https://example.org"}
            ).status_code
            == 403
        )
        assert (
            self.client.post("/media", files={"file": ("x.jpg", b"oops")}).status_code
            == 400
        )

    def test_recovery(self):
        s.schedule(s.Plan(**self.plan))
        with s.db() as c:
            c.execute("UPDATE jobs SET due=?", (time.time() - 1,))
        assert s.claim()
        s.setup()
        with s.db() as c:
            c.execute("UPDATE jobs SET due=?", (time.time() - 3600,))
        assert not s.claim()
        assert {x["state"] for x in s.jobs()} == {"check", "missed"}

    def test_adapters(self):
        a = dict(account("instagram"), user_id="test", composio_account="test")
        with (
            patch.object(s.b.cp, "ready", return_value=True),
            patch.object(s.b.cp, "_connect_key", return_value=False),
            patch.object(s.b, "photo", return_value={}),
            patch.object(
                s.b.cp, "execute", side_effect=[{"id": i} for i in range(1, 5)]
            ) as call,
        ):
            assert (
                s.b.composio(a, [Path("a.jpg"), Path("b.jpg")], "hello", "")[0] == "4"
            )
            assert call.call_args_list[2].args[1]["children"] == ["1", "2"]
        a = dict(account("linkedin", "zernio"), zid="test")
        d = dict(
            text="caption",
            title="slides",
            tags=[],
            files=[dict(kind="document")],
            privacy="",
        )
        with (
            patch.object(s.b.z, "key", return_value="test"),
            patch.object(s.b, "zmedia", return_value="https://example.org"),
            patch.object(s.b.z, "_call", return_value={"id": "post"}) as call,
        ):
            s.b.zsend(a, d, [Path("file.pdf")], "batch")
            assert call.call_args.kwargs["json"]["mediaItems"][0]["type"] == "document"
        for p in ["twitter", "linkedin", "tiktok", "youtube"]:
            s.b.validate(
                account(p, "direct"),
                dict(
                    text="post",
                    title="title",
                    privacy="SELF_ONLY" if p == "tiktok" else "private",
                    consent=True,
                ),
                [dict(kind="video")],
            )

    def test_post_now(self):
        for target in self.plan["targets"]:
            target["when"] = "now"
        start = time.time()
        for _ in range(2):
            response = self.client.post("/jobs", json=self.plan)
            self.assertEqual(response.status_code, 200, response.text)
        jobs = s.jobs()
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["due"], jobs[1]["due"])
        self.assertTrue(start <= jobs[0]["due"] <= time.time())
        self.assertIsNotNone(s.claim())
        self.assertIsNotNone(s.claim())
        self.assertIsNone(s.claim())

    def test_post_now_guards(self):
        self.plan["targets"][0]["when"] = "now"
        self.assertEqual(self.client.post("/jobs", json=self.plan).status_code, 400)
        self.plan["targets"][1]["when"] = "now"
        self.assertEqual(self.client.post("/bulk", json={"plans": [self.plan]}).status_code, 400)
        self.plan["targets"][1]["files"] = ["missing"]
        self.assertEqual(self.client.post("/jobs", json=self.plan).status_code, 400)
        self.assertFalse(s.jobs())

    def test_bulk_preview_and_atomicity(self):
        from copy import deepcopy

        plans = [self.plan]

        def send(preview=False):
            return self.client.post(
                "/bulk" + ("?preview=true" if preview else ""), json={"plans": plans}
            )

        assert send(True).json()["valid"] and not s.jobs()
        new = deepcopy(self.plan)
        new["batch"] = str(uuid.uuid4())
        f = self.client.post(
            "/media",
            files={"file": ("copy.png", (s.MEDIA / self.f["id"]).read_bytes())},
        ).json()
        for t in new["targets"]:
            t.update(files=[f["id"]], when=t["when"] + 86400)
        plans.append(new)
        assert "Duplicate" in send().json()["detail"] and not s.jobs()
        for t in new["targets"]:
            t["reuse"] = True
        assert send().is_success and send().is_success and len(s.jobs()) == 4
        assert self.client.post(
            "/library", json={"id": f["id"], "folder": "Reels"}
        ).is_success
        assert self.client.get("/library").json()[0]["folder"] == "Reels"
        s.backup()
        assert len(list((s.DATA / "backups").glob("*.db"))) == 1
        assert self.client.get("/backups").json()["latest"]

    def test_safe_retry_comment(self):
        a = dict(account("instagram"), composio_account="mock")
        self.plan["targets"] = self.plan["targets"][:1]
        self.plan["targets"][0]["first_comment"] = "Hello!"
        with (
            patch.object(s.b.ac, "get", return_value=a),
            patch.object(s.b, "send", return_value=("rid", "")) as send,
        ):
            assert self.client.post("/jobs", json=self.plan).is_success
            with s.db() as c:
                c.execute("update jobs set due=?", (time.time() - 1,))
            with patch("socket.create_connection", side_effect=OSError):
                s.work(s.claim())
            assert not send.called and s.claim() is None
            with s.db() as c:
                c.execute("update guard set next=0")
            with (
                patch("socket.create_connection"),
                patch("providers.social.run", side_effect=RuntimeError),
            ):
                s.work(s.claim())
            assert (
                send.call_count == 1
                and s.jobs()[0]["state"] == "posted"
                and "manually" in s.jobs()[0]["note"]
            )

    def test_snapshots(self):
        import datetime

        assert self.client.post("/jobs", json=self.plan).is_success
        with s.db() as c:
            c.execute(
                "update jobs set state='posted',due=?,remote='rid'", (time.time() - 60,)
            )
        p = s.jobs()[0]
        d = dict(
            account=p["data"]["account"],
            job=p["id"],
            day=str(datetime.date.today()),
            views=100,
            likes=0,
            followers=21,
        )
        for item in [d, dict(d, views=None, likes=9)]:
            assert self.client.post("/analytics", json=item).is_success
        with patch(
            "insights.run",
            side_effect=[
                {"followers_count": 23},
                {"like_count": 11},
                {"data": [{"name": "shares", "values": [{"value": 2}]}]},
            ],
        ) as run:
            r = self.client.post("/sync?account=" + d["account"])
            assert r.json()["saved"] == 2
            assert run.call_args.kwargs["metric"] == ["views", "shares"]
        data = self.client.get("/analytics?account=" + d["account"]).json()
        m = data["posts"][0]["metrics"]
        assert (m["likes"], m["views"], m["comments"], m["shares"]) == (
            11,
            100,
            None,
            2,
        )
        assert data["followers"][-1]["total"] == 23
        with patch(
            "studio.ask", return_value={"analysis": "Patterns", "ideas": "Ideas"}
        ):
            assert (
                "Patterns"
                in self.client.post(
                    "/creative", json=dict(action="insights", account=d["account"])
                ).json()["text"]
            )

    def test_voice_and_creative(self):
        v = dict(account="instagram", voice="Short, playful")
        assert self.client.post("/voices", json=v).is_success
        with patch("providers.writer.suggest", return_value={}) as write:
            self.client.post("/writer", json={"accounts": ["instagram"]})
            assert write.call_args.args[0].voices == {"instagram": v["voice"]}

        def create(action, response, **kw):
            with patch("studio.ask", return_value=response):
                r = self.client.post(
                    "/creative",
                    json=dict(
                        action=action,
                        account="instagram",
                        topic="Film a new project",
                        **kw,
                    ),
                )
                assert r.is_success, r.text
                return r.json()

        variants = create(
            "variations",
            dict(hook=74, engagement=88, advice="Tips", versions=["a", "b", "c"]),
        )
        assert len(variants["versions"]) == 3
        assert (
            len(
                create(
                    "calendar", dict(ideas=[str(i) for i in range(29)]), month="2028-02"
                )["ideas"]
            )
            == 29
        )
        slides = {"slides": [{"title": "Slide", "body": "Body"}] * 3}
        assert len(create("carousel", slides)["files"]) == 3
        assert create("carousel", slides, pdf=True)["files"][0]["kind"] == "document"
        assert self.client.get("/studio.js").is_success
        assert len(self.client.get("/health/accounts").json()) == 2

    def test_daily_is_opt_in_and_once(self):
        from threading import Event
        import insights

        with patch("insights.read_counts", return_value={"followers": 21}) as read:
            insights.collect_daily(s, Event())
            assert not read.called
            assert self.client.post("/daily?account=instagram&enabled=true").is_success
            insights.collect_daily(s, Event())
            insights.collect_daily(s, Event())
            read.assert_called_once()
            result = self.client.get("/analytics?account=instagram").json()
            assert result["tracking"]["saved"] == 1
            assert result["followers"][0]["total"] == 21
            assert self.client.post("/daily?account=instagram&enabled=false").is_success

    def test_account_switch_blocks_review(self):
        self.plan["targets"][0]["destination"] = "old"
        assert self.client.post("/bulk", json={"plans": [self.plan]}).status_code == 400
        assert not s.jobs()

    def test_conflicting_replay(self):
        assert self.client.post("/jobs", json=self.plan).is_success
        self.plan["targets"][0]["caption"] = "Changed"
        r = self.client.post("/jobs", json=self.plan)
        assert r.status_code == 400 and "already submitted" in r.json()["detail"]
        assert len(s.jobs()) == 2 and s.jobs()[0]["data"]["caption"] == "instagram"

    def test_moved_post_conflict(self):
        import copy

        original = self.plan["targets"][1]
        original["files"] = []
        self.plan["targets"] = [original]
        later = copy.deepcopy(self.plan)
        later["batch"] = str(uuid.uuid4())
        later["targets"][0].update(
            caption="Different post", when=original["when"] + 300
        )
        assert self.client.post("/bulk", json={"plans": [self.plan, later]}).is_success
        first, second = s.jobs()
        r = self.client.post(
            "/jobs/" + first["id"], params={"when": second["due"] + 10}
        )
        assert r.status_code == 409 and s.jobs()[0]["due"] == first["due"]

    def test_art_profiles(self):
        from providers import artwork as art

        key = uuid.uuid4().hex
        s.b.ac._write(
            "writer.json",
            {"provider": "openrouter", "profiles": {"openrouter": {"key": key}}},
        )
        original = (self.data / "writer.json").read_bytes()
        assert (
            self.client.post(
                "/artwork", json=dict(provider="openai", reuse=True)
            ).status_code
            == 400
        )
        result = self.client.post(
            "/artwork", json=dict(provider="openrouter", reuse=True)
        )
        assert result.is_success and key not in result.text
        assert art.session()[1] == key
        other = uuid.uuid4().hex
        result = self.client.post(
            "/artwork", json=dict(writer="openrouter", provider="gemini", key=other)
        )
        assert (
            result.is_success and other not in result.text and art.session()[1] == other
        )
        assert self.client.post(
            "/artwork", json=dict(writer="openrouter", provider="inherit")
        ).is_success
        assert art.session()[1] == key
        assert (self.data / "writer.json").read_bytes() == original
        assert (
            self.client.post(
                "/artwork", json=dict(provider="unknown", key=key)
            ).status_code
            == 400
        )
        assert (
            self.client.post(
                "/artwork", json=dict(provider="gemini", model="../test", key=key)
            ).status_code
            == 400
        )

    def test_art_outputs(self):
        import base64, httpx
        from providers import artwork as art

        data = base64.b64encode((s.MEDIA / self.f["id"]).read_bytes()).decode()
        for p, chat in [
            ("openrouter", False),
            ("openrouter", True),
            ("gemini", False),
            ("openai", False),
            ("xai", False),
        ]:
            result = self.client.post(
                "/artwork", json=dict(provider=p, key=uuid.uuid4().hex, chat=chat)
            )
            assert result.is_success
            reply = {"data": [{"b64_json": data}]}
            if p == "gemini":
                reply = {
                    "candidates": [
                        {"content": {"parts": [{"inlineData": {"data": data}}]}}
                    ]
                }
            if chat:
                reply = {
                    "choices": [
                        {
                            "message": {
                                "images": [
                                    {
                                        "image_url": {
                                            "url": "data:image/png;base64," + data
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
            with patch.object(
                httpx,
                "post",
                return_value=httpx.Response(
                    200,
                    json=reply,
                    request=httpx.Request("POST", "https://example.org"),
                ),
            ) as post:
                response = self.client.post(
                    "/creative",
                    json=dict(
                        action="ai_cover",
                        topic="A new idea",
                        headline="Test",
                        shape="wide",
                    ),
                )
                assert response.is_success, response.text
                assert post.call_args.args[0].startswith(art.models.PROVIDERS[p][1])
                with Image.open(s.MEDIA / response.json()["files"][0]["id"]) as im:
                    assert im.size == (1280, 720)
        with (
            patch(
                "studio.ask",
                return_value={
                    "slides": [{"title": "A title", "body": "A short idea"}] * 6
                },
            ),
            patch.object(
                art, "render", return_value=Image.new("RGB", (1080, 600))
            ) as render,
        ):
            response = self.client.post(
                "/creative",
                json=dict(
                    action="carousel", illustrated=True, pdf=True, topic="A topic"
                ),
            )
            assert (
                response.is_success
                and render.call_count == 6
                and response.json()["files"][0]["kind"] == "document"
            )
        with patch.object(
            httpx,
            "post",
            return_value=httpx.Response(
                401,
                text="private details",
                request=httpx.Request("POST", "https://example.org"),
            ),
        ):
            r = self.client.post("/creative", json=dict(action="image", topic="test"))
            assert r.status_code == 502 and "private details" not in r.text


if __name__ == "__main__":
    unittest.main()
