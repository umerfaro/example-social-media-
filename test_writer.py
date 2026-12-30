import json, tempfile, unittest, subprocess, io
from pathlib import Path
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
from PIL import Image
import server
from providers import writer as w, accounts


class Writer(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        for obj, k, v in [
            (server, "DATA", root),
            (server, "MEDIA", root),
            (accounts.config, "DATA_DIR", root),
        ]:
            m = patch.object(obj, k, v)
            m.start()
            self.addCleanup(m.stop)
        server.setup()
        self.client = TestClient(
            server.app, base_url="http://127.0.0.1", headers={"X-Manager": "1"}
        )
        self.client.post("/writer/settings", json={"key": "test-only-secret"})
        self.sample = {
            "title": "GTA 6 parking fail",
            "description": "The car falls through a garage. #duplicate https://example.org",
            "category": "fail",
            "hashtags": ["car", "CAR", "games"],
            "spoken": "A garage! The garage broke again.",
        }

    def test_writer(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": json.dumps(self.sample)}}]
        }
        with patch.object(w.httpx, "post", return_value=response) as post:
            r = self.client.post(
                "/writer",
                json={
                    "context": "GTA 6 garage parking attempt",
                    "creator": "Ducky Reloaded",
                    "platform": "Instagram",
                },
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert (
                "gta6" in body["hashtags"]
                and "ducky reloaded".replace(" ", "") in body["hashtags"]
            )
            assert len(body["hashtags"]) == len(set(body["hashtags"])) <= 5
            assert body["description"] == "The car falls through a garage."
            assert "Grand Theft Auto VI" in str(post.call_args.kwargs["json"])
            assert self.client.get("/jobs").json() == []

    def test_private(self):
        assert "test-only-secret" not in self.client.get("/writer").text
        with patch.object(w.httpx, "post") as post:
            assert (
                self.client.post(
                    "/writer", json={"files": ["../connections/writer.json"]}
                ).status_code
                == 400
            )
            assert self.client.post("/writer", json={}).status_code == 400
            post.assert_not_called()
        with patch.object(w.httpx, "post", return_value=Mock(status_code=401)):
            r = self.client.post("/writer", json={"context": "this is a test"})
            assert r.status_code == 502 and "test-only-secret" not in r.text

    def test_frames_stay_audio_free(self):
        path = server.MEDIA / "example.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=blue:s=160x90:d=1",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=16000:cl=mono",
                "-t",
                "1",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                str(path),
            ],
            check=True,
        )
        parts = w.extract(path)
        assert (
            len(parts) >= 5
            and parts[0]["type"] == "image_url"
            and all(x["type"] == "image_url" for x in parts)
        )

    def test_photo(self):
        stream = io.BytesIO()
        Image.new("RGB", (20, 20)).save(stream, "PNG")
        fid = self.client.post(
            "/media", files={"file": ("private.png", stream.getvalue())}
        ).json()["id"]
        response = Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": json.dumps(self.sample)}}]
        }
        with patch.object(w.httpx, "post", return_value=response) as post:
            assert self.client.post("/writer", json={"files": [fid]}).status_code == 200
            sent = str(post.call_args.kwargs["json"])
            assert "data:image/jpeg;base64" in sent and "private.png" not in sent

    def test_video_copy(self):
        path = server.MEDIA / "a.mp4"
        path.touch()
        transcript = (
            "[00:00] Starting now. " + "speech " * 2000 + "[05:15] Surprise finish"
        )
        variant = {
            "instagram": {
                "title": "Surprise ending",
                "description": "Catch the final moment",
                "hashtags": ["finalmoment"],
            },
            "linkedin": {
                "title": "Unexpected outcome",
                "description": "What this project taught me",
                "hashtags": ["projectlessons"],
            },
        }
        response = dict(self.sample, platform_copy=variant)
        brief = w.Brief(platforms=list(variant), platform_copy=True, live=False)
        with (
            patch.object(
                w.speech, "transcript", return_value={"text": transcript}
            ) as hear,
            patch.object(w, "extract", return_value=[w.picture(b"img")]),
            patch.object(
                w.models, "generate", return_value=json.dumps(response)
            ) as generate,
        ):
            out = w.suggest(brief, [path])
            parts = generate.call_args.args[1]
            self.assertIn("Surprise finish", parts[0]["text"])
            self.assertEqual(parts[1]["type"], "image_url")
            for k, v in variant.items():
                self.assertEqual(out["destinations"][k]["title"], v["title"])
                self.assertEqual(
                    out["destinations"][k]["description"], v["description"]
                )
                self.assertIn(v["hashtags"][0], out["destinations"][k]["tags"])
            brief.transcribe = False
            w.suggest(brief, [path])
            hear.assert_called_once()
            self.assertNotIn("Surprise finish", generate.call_args.args[1][0]["text"])

    def test_local_only(self):
        fid = "b" * 32 + ".mp4"
        (server.MEDIA / fid).touch()
        with server.db() as db:
            db.execute(
                "INSERT INTO files(id,name,kind,size) VALUES (?,?,?,?)",
                (fid, "example.mp4", "video", 1),
            )
        with (
            patch.object(w.models, "generate") as send,
            patch.object(
                w.speech,
                "transcript",
                return_value={"text": "example", "count": 1, "audio": True},
            ),
        ):
            self.assertEqual(
                self.client.post("/writer/transcript", json={"files": [fid]}).json()[
                    "text"
                ],
                "example",
            )
            self.assertEqual(
                self.client.post(
                    "/writer/transcript", json={"files": ["../other.mp4"]}
                ).status_code,
                400,
            )
            send.assert_not_called()

    def test_segments(self):
        import numpy as np

        arr = np.arange(133 * 16000 + 17, dtype=np.float32)
        parts = list(w.speech.segments(io.BytesIO(arr.tobytes())))
        np.testing.assert_array_equal(np.concatenate(parts), arr)
        self.assertLessEqual(max(map(len, parts)), 24 * 16000)

    def test_layout(self):
        from providers import formatting as f

        raw = dict(
            title="**A real lesson**",
            description="🚀 **Save time**.\n\nEdit _once_.",
            points=["Test", "• Review", "Test"],
            closing="What worked?",
            bold="Save time",
            italic="once",
        )
        content = w.tidy(raw, w.Brief(), platform="linkedin")
        body = content["description"]
        self.assertEqual(content["title"], "A real lesson")
        self.assertEqual(
            body, "🚀 Save time.\n\nEdit once.\n\n• Test\n• Review\n\nWhat worked?"
        )
        self.assertEqual(f.emphasis(raw, body)["bold"], (2, 11))
        self.assertEqual(f.emphasis({"bold": "made up", "italic": "tim"}, body), {})
        self.assertNotIn("•", f.description(raw, "twitter"))
        self.assertNotIn("•", f.description(dict(raw, points=["one"]), "facebook"))

    def test_ai_layout_response(self):
        variant = dict(
            title="One lesson",
            description="A simple fix.",
            points=["Check the audio", "Test the edit"],
            bold="simple fix",
            italic="the edit",
            hashtags=["creator"],
        )
        answer = dict(
            self.sample,
            platform_copy={
                "linkedin": variant,
                "instagram": variant,
                "twitter": variant,
            },
        )
        with patch.object(w.models, "generate", return_value=json.dumps(answer)):
            result = w.suggest(
                w.Brief(
                    context="How we made the video",
                    platforms=list(answer["platform_copy"]),
                    platform_copy=True,
                    live=False,
                ),
                [],
            )["destinations"]
        for p in ("linkedin", "instagram"):
            self.assertIn("• Test the edit", result[p]["description"])
            self.assertEqual(set(result[p]["emphasis"]), {"bold", "italic"})
        self.assertNotIn("emphasis", result["twitter"])
