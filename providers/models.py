"""Provider catalogue and settings adapted from PeakCut studio/ai.py (see LICENSE)."""

import re
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, SecretStr
from . import accounts, trends

PROVIDERS = {
    "gemini": (
        "Gemini",
        "https://generativelanguage.googleapis.com/v1beta/models",
        "gemini",
        "https://aistudio.google.com/apikey",
        "gemini-3.5-flash-lite",
    ),
    "openai": (
        "OpenAI",
        "https://api.openai.com/v1",
        "openai",
        "https://platform.openai.com/api-keys",
        "gpt-4o-mini",
    ),
    "xai": ("Grok", "https://api.x.ai/v1", "openai", "https://console.x.ai", "grok-4"),
    "groq": (
        "Groq",
        "https://api.groq.com/openai/v1",
        "openai",
        "https://console.groq.com/keys",
        "llama-3.3-70b-versatile",
    ),
    "openrouter": (
        "OpenRouter",
        "https://openrouter.ai/api/v1",
        "openai",
        "https://openrouter.ai/keys",
        "google/gemini-2.5-flash",
    ),
    "anthropic": (
        "Claude",
        "https://api.anthropic.com/v1",
        "anthropic",
        "https://console.anthropic.com",
        "",
    ),
    "deepseek": (
        "DeepSeek",
        "https://api.deepseek.com/v1",
        "openai",
        "https://platform.deepseek.com/api_keys",
        "deepseek-chat",
    ),
    "mistral": (
        "Mistral",
        "https://api.mistral.ai/v1",
        "openai",
        "https://console.mistral.ai/api-keys",
        "mistral-small-latest",
    ),
    "together": (
        "Together AI",
        "https://api.together.xyz/v1",
        "openai",
        "https://api.together.ai/settings/api-keys",
        "",
    ),
    "fireworks": (
        "Fireworks AI",
        "https://api.fireworks.ai/inference/v1",
        "openai",
        "https://fireworks.ai/account/api-keys",
        "",
    ),
    "cerebras": (
        "Cerebras",
        "https://api.cerebras.ai/v1",
        "openai",
        "https://cloud.cerebras.ai",
        "",
    ),
    "nvidia": (
        "NVIDIA",
        "https://integrate.api.nvidia.com/v1",
        "openai",
        "https://build.nvidia.com",
        "",
    ),
    "moonshot": (
        "Moonshot (Kimi)",
        "https://api.moonshot.ai/v1",
        "openai",
        "https://platform.moonshot.ai/console/api-keys",
        "",
    ),
    "qwen": (
        "Qwen (Alibaba)",
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "openai",
        "https://bailian.console.alibabacloud.com",
        "qwen-plus",
    ),
    "lmstudio": (
        "LM Studio (on this machine)",
        "http://127.0.0.1:1234/v1",
        "openai",
        "https://lmstudio.ai",
        "",
    ),
    "ollama": (
        "Ollama (on this machine)",
        "http://127.0.0.1:11434/v1",
        "openai",
        "https://ollama.com",
        "llama3.1",
    ),
    "custom": ("Custom (OpenAI-compatible)", "", "openai", "", ""),
}

DEFAULT = "google/gemini-3.1-flash-lite"
PROVIDERS.pop("custom")
LOCAL = {"ollama", "lmstudio"}


class Choice(BaseModel):
    provider: str = "openrouter"
    key: SecretStr = SecretStr("")


class Settings(Choice):
    model: str = ""
    region: str | None = None
    live: bool | None = None


def state():
    d = accounts._read("writer.json", {})
    if "profiles" not in d:
        d = {"provider": "openrouter", "profiles": {"openrouter": d}}
    return d


def current():
    d = state()
    p = d["provider"]
    return dict(
        **d["profiles"].get(p, {}),
        provider=p,
        region=d.get("region", "PK"),
        live=d.get("live", True),
    )


def settings():
    d = state()
    profiles = d["profiles"]
    rows = []
    for p, (label, _, _, link, example) in PROVIDERS.items():
        profile = profiles.get(p, {})
        model = ", ".join(profile.get("models", [])) or (
            DEFAULT if p == "openrouter" else example
        )
        rows.append(
            dict(
                id=p,
                label=label,
                model=model,
                key_url=link,
                needs_key=p not in LOCAL,
                saved=bool(profile.get("key")),
            )
        )
    active = next(x for x in rows if x["id"] == d["provider"])
    return dict(
        provider=d["provider"],
        ready=bool(active["model"] and (active["saved"] or not active["needs_key"])),
        model=active["model"],
        providers=rows,
        regions=trends.REGIONS,
        region=d.get("region", "PK"),
        live=d.get("live", True),
    )


def credential(b):
    p = b.provider
    if p not in PROVIDERS:
        raise HTTPException(400, "Choose a listed service.")
    if p in LOCAL:
        return ""
    k = b.key.get_secret_value().strip() or state()["profiles"].get(p, {}).get(
        "key", ""
    )
    if not re.fullmatch(r"[!-~]{12,500}", k):
        raise HTTPException(400, "Enter this provider’s API key.")
    return k


def save(b):
    with accounts._lock:
        key = credential(b)
        d = state()
        p = b.provider
        models = list(
            dict.fromkeys(
                x.strip()
                for x in (
                    b.model or (DEFAULT if p == "openrouter" else PROVIDERS[p][4])
                ).split(",")
                if x.strip()
            )
        )
        pattern = r"[\w.-]{1,150}" if p == "gemini" else r"[\w.\-:/@]{1,150}"
        if not 1 <= len(models) <= 5 or any(
            not re.fullmatch(pattern, x) for x in models
        ):
            raise HTTPException(
                400, "Enter one to five valid model IDs separated by commas."
            )
        if b.region is not None:
            if b.region not in trends.REGIONS:
                raise HTTPException(400, "Choose a supported country.")
            d["region"] = b.region
        if b.live is not None:
            d["live"] = b.live
        d["provider"] = p
        d["profiles"][p] = dict(key=key, models=models)
        accounts._write("writer.json", d)
        return settings()


def headers(p, k):
    if p == "gemini":
        return {"x-goog-api-key": k}
    if p == "anthropic":
        return {"x-api-key": k, "anthropic-version": "2023-06-01"}
    return {"Authorization": "Bearer " + k} if k else {}


def list_models(b):
    p = b.provider
    k = credential(b)
    base = PROVIDERS[p][1]
    try:
        r = httpx.get(
            base if p == "gemini" else base + "/models",
            params={"pageSize": 200} if p == "gemini" else {},
            headers=headers(p, k),
            timeout=12,
        )
        r.raise_for_status()
        data = r.json()
        if p == "gemini":
            ids = [
                m["name"].split("/")[-1]
                for m in data["models"]
                if "generateContent" in m.get("supportedGenerationMethods", [])
            ]
        else:
            ids = [m["id"] for m in data["data"]]
        return sorted(
            {
                x
                for x in ids
                if re.fullmatch(r"[\w.\-:/@]{1,150}", x)
                and not re.search("embedding|imagen-|veo-|tts|whisper", x)
            }
        )[:1500]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
        raise HTTPException(
            502,
            "Could not load models. Check this provider’s key or enter an ID manually.",
        ) from None


def convert(part, gemini):
    if part["type"] == "text":
        return {"text": part["text"]} if gemini else part
    if part["type"] == "input_audio":
        mime, data = "audio/mpeg", part["input_audio"]["data"]
    else:
        url = (
            part["file"]["file_data"]
            if part["type"] == "file"
            else part["image_url"]["url"]
        )
        prefix, data = url.split(",", 1)
        mime = prefix[5:].split(";")[0]
    if gemini:
        return {"inlineData": {"mimeType": mime, "data": data}}
    return {
        "type": "document" if mime == "application/pdf" else "image",
        "source": {"type": "base64", "media_type": mime, "data": data},
    }


def generate(cfg, parts):
    p = cfg["provider"]
    label, base, how, *_ = PROVIDERS[p]
    h = headers(p, cfg["key"])
    if p not in ("openrouter", "gemini"):
        parts = [x for x in parts if x["type"] != "input_audio"]
    for model in cfg["models"]:
        if how == "gemini":
            url = f"{base}/{model}:generateContent"
            body = dict(
                contents=[dict(role="user", parts=[convert(x, True) for x in parts])],
                generationConfig=dict(
                    responseMimeType="application/json", temperature=0.4
                ),
            )
        else:
            claude = how == "anthropic"
            url = base + ("/messages" if claude else "/chat/completions")
            content = [convert(x, False) for x in parts] if claude else parts
            body = dict(model=model, messages=[dict(role="user", content=content)])
            if claude:
                body["max_tokens"] = 4096
        for extra in (
            [{"response_format": {"type": "json_object"}}, {}]
            if how == "openai"
            else [{}]
        ):
            r = httpx.post(url, headers=h, json={**body, **extra}, timeout=120)
            if r.status_code not in (400, 422):
                break
        if r.status_code == 200:
            data = r.json()
            if how == "gemini":
                return "".join(
                    x.get("text", "")
                    for x in data["candidates"][0]["content"]["parts"]
                    if not x.get("thought")
                )
            if how == "anthropic":
                return "".join(x.get("text", "") for x in data["content"])
            return data["choices"][0]["message"]["content"]
        if r.status_code in (401, 402, 403):
            break
    reason = {
        401: "Check your API key.",
        402: "Check your credit balance.",
        403: "Check model permissions.",
        429: "Check quota or try later.",
    }.get(r.status_code, "Check vision support and model context length. Try a larger context or use notes only.")
    raise HTTPException(502, f"{label} ({r.status_code}). {reason}")
