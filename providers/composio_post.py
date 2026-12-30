# Adapted under the MIT license in providers/LICENSE.
import hashlib, httpx
from pathlib import Path

API = "https://backend.composio.dev/api/v3.1"


def key():
    from .accounts import _read

    return _read("composio.json", {}).get("key", "")


def _video_source(path, job_id, toolkit, tool, file_field, url_field):
    return {file_field: upload(path, toolkit, tool)}


def ready() -> bool:
    return bool(key())


def _connect_key() -> bool:
    """True for a Composio Connect key. Those reach the accounts connected in Composio's own Connect page."""
    return key().startswith("ck_")


def _error_text(body, response) -> str:
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        return str(err.get("message") or err.get("slug") or "Composio refused that.")
    if isinstance(err, str) and err:
        return err
    text = (response.text or "").strip()
    return text[:240] or f"Composio answered {response.status_code}."


def _request(method: str, path: str, *, params=None, body=None, timeout=60) -> dict:
    if not key():
        raise RuntimeError("Composio isn't set up on this server yet.")
    response = httpx.request(
        method,
        API + path,
        params=params,
        json=body,
        timeout=timeout,
        headers={"x-api-key": key()},
    )
    try:
        got = response.json()
    except ValueError:
        got = {}
    if response.status_code >= 400:
        raise RuntimeError(
            f"Composio failed ({response.status_code}): {_error_text(got, response)}"
        )
    return got if isinstance(got, dict) else {}


def _tool_data(body: dict) -> dict:
    """The useful part of an execute answer. Composio sometimes wraps the platform's answer once more."""
    if body.get("successful") is False:
        raise RuntimeError(str(body.get("error") or "Composio could not finish that."))
    data = body.get("data")
    if isinstance(data, dict) and data.get("successful") is False:
        raise RuntimeError(str(data.get("error") or "The platform refused that."))
    if (
        isinstance(data, dict)
        and "successful" in data
        and isinstance(data.get("data"), dict)
    ):
        return data["data"]
    return data if isinstance(data, dict) else {}


def execute(
    slug: str,
    arguments: dict,
    account_id: str,
    timeout: int = 120,
    *,
    user_id: str = "",
) -> dict:
    if not user_id:
        user_id = str(
            _request("GET", f"/connected_accounts/{account_id}").get("user_id") or ""
        )
    if not user_id:
        raise RuntimeError(
            "Composio did not provide the connected account's user ID. Refresh the connection in Postroom."
        )
    body = _request(
        "POST",
        f"/tools/execute/{slug}",
        timeout=timeout,
        body={
            "connected_account_id": account_id,
            "user_id": user_id,
            "arguments": arguments,
        },
    )
    return _tool_data(body)


def _pick_id(data: dict) -> str:
    if not isinstance(data, dict):
        return ""
    if data.get("id"):
        return str(data["id"])
    inner = data.get("data")
    if isinstance(inner, dict) and inner.get("id"):
        return str(inner["id"])
    return ""


def connections(platform: str) -> list:
    """Active project connections for the requested toolkit."""
    found, cursor = [], None
    for _ in range(10):
        params = {"limit": 100}
        if cursor:
            params["cursor"] = cursor
        page = _request("GET", "/connected_accounts", params=params)
        for item in page.get("items") or []:
            slug = str((item.get("toolkit") or {}).get("slug") or "").lower()
            if (
                slug == platform
                and item.get("status") == "ACTIVE"
                and not item.get("is_disabled")
                and item.get("id")
            ):
                found.append(item)
        cursor = page.get("next_cursor")
        if not cursor:
            break
    return found


def instagram_profile(account_id: str, *, user_id: str = "") -> dict:
    return execute(
        "INSTAGRAM_GET_USER_INFO", {"ig_user_id": "me"}, account_id, user_id=user_id
    )


def facebook_pages(account_id: str, *, user_id: str = "") -> list:
    pages, seen = [], set()
    after = None
    for _ in range(10):
        args = {"user_id": "me", "limit": 25, "fields": "id,name,tasks,link"}
        if after:
            args["after"] = after
        got = execute("FACEBOOK_LIST_MANAGED_PAGES", args, account_id, user_id=user_id)
        rows = got.get("data") if isinstance(got.get("data"), list) else []
        pages.extend(rows)
        after = ((got.get("paging") or {}).get("cursors") or {}).get("after")
        if not rows or not after or after in seen:
            break
        seen.add(after)
    return pages


def upload(path: Path, toolkit: str, tool: str) -> dict:
    """Put the clip where Composio can hand it to Instagram or Facebook. Returns the file reference they expect."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    meta = _request(
        "POST",
        "/files/upload/request",
        body={
            "toolkit_slug": toolkit,
            "tool_slug": tool,
            "filename": path.name,
            "mimetype": "video/mp4",
            "md5": digest.hexdigest(),
        },
    )
    url, s3key = meta.get("new_presigned_url"), meta.get("key")
    if not url or not s3key:
        raise RuntimeError("Composio did not accept the video file.")
    headers = {"Content-Type": "video/mp4"}
    if (meta.get("metadata") or {}).get("storage_backend") == "azure_blob_storage":
        headers["x-ms-blob-type"] = "BlockBlob"
    with path.open("rb") as handle:
        sent = httpx.put(url, content=handle.read(), headers=headers, timeout=900)
    if sent.status_code >= 400:
        raise RuntimeError(
            f"Sending the video to Composio failed ({sent.status_code})."
        )
    return {"name": path.name, "mimetype": "video/mp4", "s3key": s3key}


def post_instagram(acc: dict, path: Path, caption: str, job_id: str = "", frame=None) -> tuple:
    """A Reel on the connected Instagram account. Returns (media id, link)."""
    account_id = acc["composio_account"]
    user_id = acc.get("composio_user_id") or ""
    source = _video_source(
        path,
        job_id,
        "instagram",
        "INSTAGRAM_POST_IG_USER_MEDIA",
        "video_file",
        "video_url",
    )
    created = execute(
        "INSTAGRAM_POST_IG_USER_MEDIA",
        {
            "ig_user_id": acc["user_id"],
            "caption": caption[:2200],
            **source,
            "media_type": "REELS",
            "share_to_feed": True,
            **({"thumb_offset":frame} if frame is not None else {}),
        },
        account_id,
        user_id=user_id,
    )
    creation = _pick_id(created)
    if not creation:
        raise RuntimeError("Instagram did not accept the video.")
    published = execute(
        "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",
        {
            "ig_user_id": acc["user_id"],
            "creation_id": creation,
            "max_wait_seconds": 300,
        },
        account_id,
        timeout=360,
        user_id=user_id,
    )
    media_id = _pick_id(published) or creation
    link = ""
    try:
        info = execute(
            "INSTAGRAM_GET_IG_MEDIA",
            {"ig_media_id": media_id, "fields": "id,permalink"},
            account_id,
            user_id=user_id,
        )
        link = str(info.get("permalink") or "")
    except Exception:  # noqa: BLE001 - the post is up; the link is only for the clip card
        pass
    return media_id, link


def post_facebook(
    acc: dict, path: Path, title: str, description: str, job_id: str = ""
) -> tuple:
    """A video on a Facebook Page. Returns (post id, link)."""
    account_id = acc["composio_account"]
    user_id = acc.get("composio_user_id") or ""
    source = _video_source(
        path, job_id, "facebook", "FACEBOOK_CREATE_VIDEO_POST", "video", "file_url"
    )
    made = execute(
        "FACEBOOK_CREATE_VIDEO_POST",
        {
            "page_id": acc["page_id"],
            "title": (title or "Clip")[:250],
            "description": description[:5000],
            **source,
            "published": True,
        },
        account_id,
        timeout=360,
        user_id=user_id,
    )
    if made.get("unsuccessful"):
        raise RuntimeError("Facebook did not publish the video.")
    remote = _pick_id(made)
    if not remote:
        raise RuntimeError("Facebook did not publish the video.")
    link = str(made.get("permalink_url") or "")
    if not link:
        try:
            posts = execute(
                "FACEBOOK_GET_PAGE_POSTS",
                {"page_id": acc["page_id"], "limit": 5, "fields": "id,permalink_url"},
                account_id,
                user_id=user_id,
            )
            rows = posts.get("data") if isinstance(posts.get("data"), list) else []
            match = next(
                (row for row in rows if remote in str(row.get("id", ""))), None
            )
            link = str((match or (rows[0] if rows else {})).get("permalink_url") or "")
        except Exception:  # noqa: BLE001
            link = ""
    if link.startswith("/"):
        link = "https://www.facebook.com" + link
    return remote, link
