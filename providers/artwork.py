"""Image-only profiles. Never send writer credentials across providers."""

import re, io, base64
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, SecretStr, Field
from PIL import Image, ImageOps
from . import accounts, models

DEFAULTS = {
    "openrouter": "google/gemini-3.1-flash-image",
    "gemini": "gemini-3.1-flash-image",
    "openai": "gpt-image-1.5",
    "xai": "grok-imagine-image",
}
FILE = "artwork.json"


class Profile(BaseModel):
    writer: str = "*"
    provider: str
    model: str = Field(default="", max_length=150)
    key: SecretStr = SecretStr("")
    reuse: bool = False
    chat: bool = False


def state():
    return accounts._read(FILE, {"routes": {}, "keys": {}})


def resolve(d):
    return d["routes"].get(models.state()["provider"], d["routes"].get("*"))


def settings():
    d = state()
    text = models.state()
    return dict(
        active=resolve(d),
        routes=d["routes"],
        writer=text["provider"],
        writers={k: v[0] for k, v in models.PROVIDERS.items()},
        services={
            p: dict(
                model=m,
                label=models.PROVIDERS[p][0],
                url=models.PROVIDERS[p][3],
                saved=bool(d["keys"].get(p)),
                writerKey=bool(text["profiles"].get(p, {}).get("key")),
            )
            for p, m in DEFAULTS.items()
        },
    )


def credential(d, cfg):
    p = cfg["provider"]
    key = (
        models.state()["profiles"].get(p, {}).get("key")
        if cfg["reuse"]
        else d["keys"].get(p)
    )
    if not re.fullmatch(r"[!-~]{12,500}", key or ""):
        raise HTTPException(
            400, "Enter an image key or choose a saved writer key for the same service."
        )
    return key


def save(b: Profile):
    with accounts._lock:
        d = state()
        if b.writer != "*" and b.writer not in models.PROVIDERS:
            raise HTTPException(400, "Unknown writer.")
        if b.provider == "inherit" and b.writer != "*":
            d["routes"].pop(b.writer, None)
        else:
            p = b.provider
            if p not in DEFAULTS:
                raise HTTPException(400, "Choose an image service.")
            model = b.model.strip() or DEFAULTS[p]
            if (
                not re.fullmatch(r"[a-zA-Z0-9][\w./:-]*", model)
                or ".." in model
                or (p == "gemini" and ("/" in model or ":" in model))
            ):
                raise HTTPException(400, "Enter a single valid image model ID.")
            key = b.key.get_secret_value().strip()
            if key and not b.reuse:
                d["keys"][p] = key
            cfg = dict(
                provider=p,
                model=model,
                reuse=b.reuse,
                chat=b.chat and p == "openrouter",
            )
            credential(d, cfg)
            d["routes"][b.writer] = cfg
        accounts._write(FILE, d)
        return settings()


def session():
    d = state()
    cfg = resolve(d)
    if not cfg:
        raise HTTPException(
            400, "Choose an image service in Settings → Image generation first."
        )
    return cfg, credential(d, cfg)


def render(auth, prompt, size):
    cfg, key = auth
    p, model = cfg["provider"], cfg["model"]
    root = models.PROVIDERS[p][1]
    w, h = size
    ratio = "1:1" if h == w else "16:9" if w > h else "9:16" if w / h < 0.7 else "4:5"
    url = root + "/images/generations"
    body = dict(model=model, prompt=prompt, n=1)
    if p == "gemini":
        url = root + "/" + model + ":generateContent"
        body = dict(
            contents=[dict(parts=[dict(text=prompt)])],
            generationConfig=dict(
                responseModalities=["TEXT", "IMAGE"],
                imageConfig=dict(aspectRatio=ratio),
            ),
        )
    elif p == "openrouter" and cfg["chat"]:
        url = root + "/chat/completions"
        body = dict(
            model=model,
            messages=[dict(role="user", content=prompt)],
            modalities=["image", "text"],
            image_config=dict(aspect_ratio=ratio),
        )
    elif p == "openai":
        body["size"] = "1024x1024" if w == h else "1536x1024" if w > h else "1024x1536"
    else:
        body.update(response_format="b64_json", aspect_ratio=ratio)
    try:
        response = httpx.post(
            url, headers=models.headers(p, key), json=body, timeout=180
        )
        response.raise_for_status()
        raw = response.json()
        if p == "gemini":
            encoded = next(
                part["inlineData"]["data"]
                for part in raw["candidates"][0]["content"]["parts"]
                if "inlineData" in part
            )
        elif cfg["chat"]:
            encoded = raw["choices"][0]["message"]["images"][0]["image_url"]["url"]
        else:
            encoded = raw["data"][0]["b64_json"]
        if encoded.startswith("data:image/"):
            encoded = encoded.split(",", 1)[1]
        if len(encoded) > 32 * 1024**2:
            raise ValueError()
        with Image.open(
            io.BytesIO(base64.b64decode(encoded, validate=True)),
            formats=["PNG", "JPEG", "WEBP"],
        ) as im:
            if im.width * im.height > 32000000:
                raise ValueError()
            return ImageOps.fit(
                im.convert("RGB"), size, method=Image.Resampling.LANCZOS
            )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            502,
            f"Image service returned {exc.response.status_code}. Check model, API mode, key and credits.",
        ) from None
    except httpx.HTTPError:
        raise HTTPException(
            503, "Image service unavailable. Check provider usage before retrying."
        ) from None
    except Exception:
        raise HTTPException(
            502,
            "No usable inline image returned. Check image model and content restrictions.",
        ) from None


def register(app):
    app.get("/artwork")(settings)
    app.post("/artwork")(save)

    @app.get("/artwork/models")
    def catalogue():
        try:
            r = httpx.get(
                models.PROVIDERS["openrouter"][1] + "/models",
                params={"output_modalities": "image"},
                timeout=15,
            ).raise_for_status()
            return sorted(
                {
                    x["id"]
                    for x in r.json()["data"]
                    if "image" in x.get("architecture", {}).get("output_modalities", [])
                    and not x["id"].endswith(":batch")
                }
            )
        except Exception:
            raise HTTPException(
                503, "Model list unavailable. Enter an image model ID manually."
            ) from None
