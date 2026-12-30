import unittest, json, tempfile
from pathlib import Path
from unittest.mock import patch, Mock
from fastapi import HTTPException
from providers import writer as w, accounts, models, trends


class Trends(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = patch.object(accounts.config, "DATA_DIR", Path(tmp.name))
        ctx.start()
        self.addCleanup(ctx.stop)
        accounts._write(
            "writer.json", dict(key="existing-private-key", models=["router-model"])
        )
        trends._cache.clear()
        self.addCleanup(trends._cache.clear)

    def test_switch(self):
        self.assertTrue(w.settings()["ready"])
        with self.assertRaises(HTTPException):
            w.save(w.Settings(provider="openai"))
        w.save(
            w.Settings(
                provider="openai",
                key="different-test-key",
                model="gpt-4o-mini, gpt-4o",
                region="US",
            )
        )
        self.assertEqual(models.current()["models"], ["gpt-4o-mini", "gpt-4o"])
        self.assertNotIn("different-test-key", str(w.settings()))
        w.save(w.Settings(provider="openrouter", model="router-model"))
        self.assertEqual(models.current()["key"], "existing-private-key")
        self.assertEqual(models.current()["region"], "US")
        with self.assertRaises(HTTPException):
            w.suggest(w.Brief(provider="openai", context="this is a test"), [])

    def test_gemini(self):
        w.save(
            w.Settings(
                provider="gemini", key="different-test-key", model="gemini-2.5-flash"
            )
        )
        sample = dict(
            title="Christmas lights",
            description="A farm with Christmas lights",
            hashtags=["farm"],
            platform_tags={"linkedin": ["Agriculture"], "instagram": ["FarmLife"]},
        )
        r = Mock(status_code=200)
        r.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": json.dumps(sample)}]}}]
        }
        with (
            patch.object(w.httpx, "post", return_value=r) as send,
            patch.object(w, "extract", return_value=[w.picture(b"photo")]),
            patch.object(trends, "fetch", return_value=["Christmas", "Chess"]),
        ):
            out = w.suggest(
                w.Brief(platforms=["linkedin", "instagram"]), [Path("image.jpg")]
            )
            dest = out["destinations"]
            self.assertEqual(dest["linkedin"]["tags"][:2], ["christmas", "agriculture"])
            self.assertEqual(dest["instagram"]["tags"][:2], ["christmas", "farmlife"])
            self.assertEqual(dest["linkedin"]["checked"][0]["matched"], ["christmas"])
            self.assertIn("inlineData", str(send.call_args.kwargs["json"]))
            self.assertIn("x-goog-api-key", send.call_args.kwargs["headers"])
            self.assertIn("googleapis.com", send.call_args.args[0])

    def test_openai(self):
        w.save(w.Settings(provider="openai", key="different-test-key"))
        response = Mock(status_code=200)
        response.json.return_value = {"choices": [{"message": {"content": "{}"}}]}
        with patch.object(models.httpx, "post", return_value=response) as send:
            models.generate(
                models.current(),
                [
                    {"type": "text", "text": "Test"},
                    w.picture(b"image"),
                    {"type": "input_audio"},
                ],
            )
            self.assertIn("api.openai.com", send.call_args.args[0])
            self.assertNotIn("input_audio", str(send.call_args))
            self.assertIn("image_url", str(send.call_args))
            self.assertNotIn("existing-private-key", str(send.call_args))

    def test_no_match_and_cache(self):
        with patch.object(trends, "fetch", side_effect=OSError()) as f:
            for _ in range(2):
                result = trends.suggest(
                    ["threads", "facebook"], "PK", True, "photography", ["camera"], {}
                )
                self.assertEqual(result["threads"]["tags"], ["camera"])
                self.assertFalse(result["facebook"]["checked"][0]["available"])
            f.assert_called_once()
        with patch.object(trends, "fetch") as f:
            trends.suggest(["twitter"], "PK", False, "abc", ["abc"], {})
            f.assert_not_called()
        self.assertFalse(trends.relevant("car", "carnival"))
        self.assertFalse(trends.relevant("viral", "viral"))
        self.assertTrue(trends.relevant("GTA 6", "gta6 glitch"))

    def test_specific(self):
        with patch.object(
            trends,
            "fetch",
            side_effect=lambda k, r: {
                "twitter": ["#GTA6", "Christmas"],
                "youtube": ["#Glitch"],
                "google": ["cricket"],
            }[k],
        ):
            result = trends.suggest(
                ["twitter", "youtube", "facebook"],
                "PK",
                True,
                "gta6 glitch",
                ["gameplay", "clips", "cars"],
                {},
            )
            self.assertEqual(result["twitter"]["tags"], ["gta6", "gameplay"])
            self.assertEqual(result["youtube"]["tags"][0], "glitch")
            self.assertEqual(result["facebook"]["checked"][0]["matched"], [])
