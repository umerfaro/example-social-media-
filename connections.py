"""Local provider setup. Credentials are write-only over HTTP."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, SecretStr
import httpx
from providers import accounts as ac, composio_post as cp, zernio as z

router = APIRouter()


class Setup(BaseModel):
    key: SecretStr = SecretStr("")
    client: SecretStr = SecretStr("")


@router.get("/settings")
def settings():
    return {
        p: {"ready": ac.can_connect(p), "redirect": ac.redirect_for(p)}
        for p in ac.APP_FOR
    }


@router.post("/settings/{provider}")
def configure(provider: str, body: Setup):
    key = body.key.get_secret_value().strip()
    client = body.client.get_secret_value().strip()
    if len(key) > 500 or len(client) > 500:
        raise HTTPException(400, "Check the credential lengths.")
    try:
        if provider == "composio":
            if key:
                if (
                    key.startswith("ck_")
                    or not key.isascii()
                    or not key.isprintable()
                    or len(key) < 12
                ):
                    raise HTTPException(
                        400, "Use a Composio project API key for local uploads."
                    )
                r = httpx.get(
                    cp.API + "/connected_accounts",
                    params={"limit": 1},
                    headers={"x-api-key": key},
                    timeout=25,
                )
                if not r.is_success or not isinstance(r.json().get("items"), list):
                    raise HTTPException(400, "Unable to validate this project key.")
                ac._write("composio.json", {"key": key})
            elif not cp.ready():
                raise HTTPException(400, "Enter a Composio project key first.")
            return {
                "message": "Project key saved. Import your connected accounts below."
            }
        if provider in (
            "instagram",
            "facebook",
            "composio-linkedin",
            "composio-twitter",
        ):
            platform = provider.removeprefix("composio-")
            if not cp.ready() or cp._connect_key():
                raise HTTPException(400, "Save your Composio project key first.")
            try:
                names = ac.composio_import(platform)
            except ValueError as exc:
                if str(exc).startswith("No "):
                    label = (
                        "X (Twitter)"
                        if platform == "twitter"
                        else ac.PLATFORM_NAMES[platform]
                    )
                    raise HTTPException(
                        400,
                        f"No active {label} account. Open Manage project → Auth Configs, connect {label} in this project, then import again.",
                    ) from None
                raise
            return {"message": f"Imported {len(names)} account(s)."}
        if provider == "zernio":
            if key:
                z.save_key(key)
            else:
                z.sync()
            return {"message": "Zernio accounts synced."}
        if provider in ac.APP_FOR:
            if client or key:
                ac.save_app(provider, client, key)
            if not ac.can_connect(provider):
                raise HTTPException(400, "Enter your client ID and secret.")
            return {"url": ac.connect_url(provider)}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            400,
            "Could not connect. Check the credentials, permissions and accounts in your provider dashboard.",
        ) from None
    raise HTTPException(400, "Unknown provider.")


@router.get("/oauth/{provider}/callback")
def callback(provider: str, state: str = "", code: str = ""):
    if provider not in ac.APP_FOR:
        raise HTTPException(404)
    try:
        ac.connect_finish(provider, code, state)
    except Exception:
        return RedirectResponse("/#failed", 303)
    return RedirectResponse("/#connected", 303)
