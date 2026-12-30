"""Isolated regression tests. No provider calls or scheduler threads."""

import subprocess, time, unittest, uuid
from datetime import datetime, timedelta
from unittest.mock import patch
import test_manager, workflow, server as s


class Workflow(unittest.TestCase):
    setUp = test_manager.Manager.setUp

    def seed(self, days=2):
        s.schedule(s.Plan(**self.plan))
        with s.db() as c:
            j = c.execute("select id from jobs where account='instagram'").fetchone()[0]
            c.execute(
                "update jobs set state='posted',remote='media',due=? where id=?",
                (time.time() - days * 86400, j),
            )
            c.execute(
                "insert into metrics values(?,?,?,?,?,?)",
                (j, "2026-01-02", 100, 5, 2, 3),
            )
        return j

    def test_slots_rules_atomic(self):
        start = (
            (datetime.now() + timedelta(days=2))
            .replace(hour=8, minute=0, second=0, microsecond=0)
            .timestamp()
        )
        self.client.post(
            "/profiles/instagram", json=dict(cap=1, gap=90, brand="Videos")
        )
        self.assertEqual(
            self.client.get("/profiles").json()["instagram"]["brand"], "Videos"
        )
        target = dict(self.plan["targets"][0], reuse=True, when=start)
        plans = [
            dict(batch=str(uuid.uuid4()), targets=[dict(target, when=start + 7200 * i)])
            for i in range(2)
        ]
        self.assertEqual(
            self.client.post("/bulk", json=dict(plans=plans)).status_code, 409
        )
        self.assertEqual(self.client.get("/jobs").json(), [])
        plans[1]["targets"][0]["when"] += 86400
        self.assertTrue(
            self.client.post("/bulk?preview=true", json=dict(plans=plans)).is_success
        )
        self.assertFalse(self.client.get("/jobs").json())
        self.assertTrue(self.client.post("/bulk", json=dict(plans=plans)).is_success)
        j = self.client.get("/jobs").json()[-1]
        self.assertEqual(
            self.client.post(
                "/jobs/" + j["id"] + "?when=" + str(start + 3600)
            ).status_code,
            409,
        )
        times = self.client.get(
            "/slots/instagram", params=dict(start=start, n=6, weekdays=True)
        ).json()["times"]
        self.assertEqual(len({datetime.fromtimestamp(t).date() for t in times}), 6)
        self.assertTrue(
            all(
                datetime.fromtimestamp(t).weekday() < 5 and t >= start + 2 * 86400
                for t in times
            )
        )

    def test_growth(self):
        j = self.seed()
        self.assertEqual(self.client.get("/growth/instagram").json()["baseline"], 10)
        self.assertEqual(
            self.client.get(
                "/slots/instagram", params=dict(start=time.time() + 300)
            ).json()["samples"],
            1,
        )
        self.assertEqual(
            self.client.post(
                "/pairs/instagram", json=dict(kind="hook", a=j, b=j)
            ).status_code,
            400,
        )
        self.client.post(
            "/rivals/instagram", json=dict(name="Other", views=500, total=30)
        )
        with patch("studio.ask", return_value={"report": "Measured"}) as ai:
            self.client.post("/profiles/instagram", json=dict(weekly=True))
            workflow.maintain(s)
            workflow.maintain(s)
            ai.assert_called_once()
        growth = self.client.get("/growth/instagram").json()
        self.assertEqual(growth["reports"][0]["report"], "Measured")
        self.assertEqual(growth["rivals"][0]["views"], 500)
        with patch(
            "workflow.trends.cached", return_value=(["Gaming news", "Cold weather"], 0)
        ):
            self.assertEqual(
                self.client.get("/discover?region=PK&niche=gaming").json()["google"],
                ["Gaming news"],
            )

    def test_winners_are_review_only(self):
        j = self.seed(days=45)
        with patch("studio.ask", return_value={"caption": "New hook"}) as ai:
            self.client.post("/profiles/instagram", json=dict(recycle=True))
            workflow.maintain(s)
            workflow.maintain(s)
            ai.assert_called_once()
        winner = self.client.get("/growth/instagram").json()["winner"]
        self.assertEqual(winner["job"], j)
        self.assertEqual(winner["draft"]["caption"], "New hook")
        self.assertEqual(len(self.client.get("/jobs").json()), 2)

    def test_inbox_approval(self):
        self.seed()
        self.client.post("/profiles/instagram", json=dict(handle="demo"))
        with patch(
            "providers.social.run",
            return_value={
                "data": [dict(id="remote", username="friend", text="hello @demo")]
            },
        ) as run:
            for count in (1, 0):
                self.assertEqual(
                    self.client.post("/collect/instagram").json()["added"], count
                )
            item = self.client.get("/inbox").json()[0]
            self.assertEqual(item["kind"], "mention")
            url = "/respond/" + item["id"] + "/send"
            self.assertEqual(
                self.client.post(url, json=dict(text="Hi")).status_code, 400
            )
            self.assertEqual(run.call_count, 2)
            run.side_effect = TimeoutError()
            for code in (502, 409):
                self.assertEqual(
                    self.client.post(
                        url, json=dict(text="Hi", approved=True)
                    ).status_code,
                    code,
                )
            self.assertEqual(run.call_count, 3)

    def test_video(self):
        video = self.data / "input.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=size=160x90:duration=0.4",
                "-c:v",
                "libx264",
                str(video),
            ],
            check=True,
        )
        f = self.client.post(
            "/media", files={"file": ("input.mp4", video.read_bytes())}
        ).json()
        from PIL import Image
        from io import BytesIO
        pic = BytesIO()
        Image.new("RGB", (160, 90), "white").save(pic, format="PNG")
        image = self.client.post("/media", files={"file": ("white.png", pic.getvalue())}).json()
        route = "/cover-copy/" + f["id"] + "?image="
        self.assertEqual(self.client.post(route + f["id"]).status_code, 400)
        copy = self.client.post(route + image["id"])
        self.assertTrue(copy.is_success, copy.text)
        self.assertEqual(video.read_bytes(), (s.MEDIA / f["id"]).read_bytes())
        pixels = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(s.MEDIA / copy.json()["id"]),
            "-vf", "scale=1:1", "-pix_fmt", "gray", "-f", "rawvideo", "-"
        ])
        self.assertGreater(pixels[0], 220)
        self.assertLess(pixels[-1], 30)
        with s.db() as c:
            self.assertEqual(s.signature(c, dict(files=[f])), s.signature(c, dict(files=[copy.json()])))
        r = self.client.post("/optimize/" + f["id"] + "?platform=instagram")
        self.assertTrue(r.is_success, r.text)
        output = s.MEDIA / r.json()["id"]
        self.assertEqual(workflow.probe(output)["height"], 1920)
        self.assertTrue((s.MEDIA / f["id"]).exists())
        with s.db() as c:
            self.assertEqual(
                s.signature(c, dict(files=[f])), s.signature(c, dict(files=[r.json()]))
            )
        target = dict(self.plan["targets"][0], files=[f["id"]], frame=100)
        plan = dict(batch=str(uuid.uuid4()), targets=[target])
        self.assertTrue(
            self.client.post("/bulk?preview=true", json={"plans": [plan]}).is_success
        )
        target["frame"] = 800
        self.assertEqual(
            self.client.post("/bulk?preview=true", json={"plans": [plan]}).status_code,
            400,
        )
        target.update(frame=None, cover=self.f["id"])
        self.assertEqual(
            self.client.post("/bulk?preview=true", json={"plans": [plan]}).status_code,
            400,
        )

    def test_youtube_cover_failure_does_not_republish(self):
        a = test_manager.account("youtube", "direct")
        with (
            patch.object(s.b, "channels", return_value=[a]),
            patch.object(s.b.ac, "get", return_value=a),
            patch.object(
                workflow, "probe", return_value=dict(compatible=True, seconds=10)
            ),
        ):
            with s.db() as c:
                c.execute("insert into files values('movie.mp4','movie.mp4','video',5)")
            (s.MEDIA / "movie.mp4").write_bytes(b"movie")
            target = dict(
                self.plan["targets"][0],
                account="youtube",
                files=["movie.mp4"],
                title="Title",
                privacy="private",
                cover=self.f["id"],
            )
            s.schedule(s.Plan(batch=uuid.uuid4(), targets=[target]))
            with s.db() as c:
                row = c.execute("select * from jobs").fetchone()
            with (
                patch.object(s.b, "send", return_value=("movie", "")) as send,
                patch.object(workflow, "youtube_cover", side_effect=TimeoutError),
            ):
                s.work(row)
                send.assert_called_once()
            j = s.jobs()[0]
            self.assertEqual(j["state"], "posted")
            self.assertIn("thumbnail", j["note"])

    def test_auto_refresh_and_frame(self):
        a = test_manager.account("tiktok", "direct")
        with (
            patch.object(s.b, "channels", return_value=[a]),
            patch.object(
                s.b.ac, "get", return_value=dict(a, refresh_token="mock", expires=1)
            ),
            patch.object(s.b.ac, "_tt_token") as refresh,
        ):
            workflow.maintain(s)
            refresh.assert_called_once()
        with patch.object(s.b.ac, "tiktok_direct") as call:
            s.b.send(
                a,
                dict(text="Caption", frame=0, title="", privacy="SELF_ONLY"),
                [self.data / "f.mp4"],
                "job",
            )
            self.assertEqual(call.call_args.args[-1]["frame"], 0)

    def test_zernio_thumbnail_payload(self):
        a = dict(test_manager.account("facebook", "zernio"), zid="fake")
        d = dict(
            files=[dict(kind="video")],
            title="Video",
            text="Caption",
            privacy="",
            tags=[],
            _cover_path=self.data / "cover.jpg",
        )
        with (
            patch.object(s.b.z, "key", return_value="mock"),
            patch.object(s.b, "zmedia", side_effect=["video-url", "cover-url"]),
            patch.object(s.b.z, "_call", return_value={"id": "test"}) as post,
        ):
            s.b.send(a, d, [self.data / "movie.mp4"], "fixed")
            self.assertEqual(
                post.call_args.kwargs["json"]["mediaItems"],
                [dict(type="video", url="video-url", thumbnail="cover-url")],
            )
            self.assertEqual(
                post.call_args.kwargs["headers"]["Idempotency-Key"], "fixed"
            )
