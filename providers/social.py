"""Composio member-profile and posting adapters for LinkedIn and X."""

import re
import time
from . import composio_post as cp, accounts as ac, config


def run(account, slug, **args):
    response = cp.execute(
        slug,
        args,
        account["composio_account"],
        timeout=600,
        user_id=account.get("composio_user_id") or "",
    )
    if response.get("unsuccessful") or response.get("errors") or response.get("error"):
        raise RuntimeError("Provider rejected the request.")
    return response


def profile(platform, connection):
    account = dict(
        platform=platform,
        via="composio",
        composio_account=connection["id"],
        composio_user_id=connection.get("user_id") or "",
        added=time.time(),
    )
    raw = run(
        account,
        {"linkedin": "LINKEDIN_GET_MY_INFO", "twitter": "TWITTER_USER_LOOKUP_ME"}[
            platform
        ],
    )
    me = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    uid = str(me.get("id") or me.get("sub") or "").removeprefix("urn:li:person:")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", uid):
        raise RuntimeError("Missing member ID.")
    if platform == "linkedin":
        name = " ".join(
            str(me.get(k) or "") for k in ("localizedFirstName", "localizedLastName")
        ).strip()
        account.update(
            urn="urn:li:person:" + uid,
            name=name or me.get("name") or me.get("vanityName") or "LinkedIn " + uid,
        )
    else:
        if not uid.isdigit() or not me.get("username"):
            raise RuntimeError("Missing X profile.")
        account["name"] = "@" + me["username"].lstrip("@")
    return dict(account, id=f"cp_{platform}_{uid}", user_id=uid)


def import_profiles(platform, connections):
    # Resolve all identities before changing the local account list.
    found = {}
    for conn in connections:
        item = profile(platform, conn)
        found.setdefault(item["id"], item)
    with ac._lock:
        old = ac._read("accounts.json", [])
        for item in old:
            new = found.get(item["id"])
            if new and item.get("composio_account") == new["composio_account"]:
                new["added"] = item["added"]
        ac._write(
            "accounts.json",
            [a for a in old if a["id"] not in found] + list(found.values()),
        )
    return [a["name"] for a in found.values()]


def post_x(a, paths, text, upload):
    args = {"text": text} if text else {}
    ids = []
    for path in paths:
        video = path.suffix == ".mp4"
        slug = "TWITTER_UPLOAD_LARGE_MEDIA" if video else "TWITTER_UPLOAD_MEDIA"
        result = run(
            a,
            slug,
            media=upload(path, "twitter", slug),
            media_category="tweet_video" if video else "tweet_image",
        )
        mid = str(
            result.get("media_id_string")
            or result.get("media_id")
            or cp._pick_id(result)
        )
        if not re.fullmatch(r"[0-9]{1,19}", mid):
            raise RuntimeError("Missing X media ID.")
        status = (result.get("processing_info") or {}).get("state")
        for _ in range(30):
            if status not in ("pending", "in_progress"):
                break
            time.sleep(4)
            check = run(a, "TWITTER_GET_MEDIA_UPLOAD_STATUS", media_id=mid)
            status = (check.get("data", check).get("processing_info") or {}).get(
                "state", "unknown"
            )
        if status not in (None, "succeeded"):
            raise RuntimeError("X could not process this media.")
        ids.append(mid)
    if ids:
        args["media_media_ids"] = ids
    rid = cp._pick_id(run(a, "TWITTER_CREATION_OF_A_POST", **args))
    if not rid.isdigit():
        raise RuntimeError("No confirmed X post ID.")
    return rid, "https://x.com/i/status/" + rid


def linkedin_document(a, document, text, title):
    # The standard Composio creation tool accepts images only. Use the authenticated
    # proxy for this fixed LinkedIn endpoint with the uploaded document URN.
    headers = {
        "LinkedIn-Version": config.LINKEDIN_VERSION,
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }
    payload = dict(
        connected_account_id=a["composio_account"],
        method="POST",
        endpoint="https://api.linkedin.com/rest/posts",
        parameters=[dict(name=k, value=v, type="header") for k, v in headers.items()],
        body=dict(
            author=a["urn"],
            commentary=ac._LITTLE.sub(r"\\\1", text),
            visibility="PUBLIC",
            lifecycleState="PUBLISHED",
            distribution=dict(
                feedDistribution="MAIN_FEED",
                targetEntities=[],
                thirdPartyDistributionChannels=[],
            ),
            content={"media": {"title": title, "id": document}},
        ),
    )
    if a.get("composio_user_id"):
        payload["user_id"] = a["composio_user_id"]
    result = cp._request("POST", "/tools/execute/proxy", body=payload, timeout=120)
    if result.get("status") not in (200, 201):
        raise RuntimeError("LinkedIn document publishing failed.")
    return next(
        (
            v
            for k, v in (result.get("headers") or {}).items()
            if k.lower() == "x-restli-id"
        ),
        None,
    )


def post_linkedin(a, paths, text, title, upload):
    suffix = paths[0].suffix if paths else ""
    if suffix in (".mp4", ".pdf"):
        video = suffix == ".mp4"
        slug = "LINKEDIN_UPLOAD_VIDEO" if video else "LINKEDIN_UPLOAD_DOCUMENT"
        media = run(a, slug, file=upload(paths[0], "linkedin", slug))
        if media.get("owner") and media["owner"] != a["urn"]:
            raise RuntimeError("LinkedIn account changed.")
        urn = media.get("video_urn" if video else "document_urn", "")
        if (
            not urn.startswith("urn:li:video:" if video else "urn:li:document:")
            or str(media.get("status", "AVAILABLE")).upper() != "AVAILABLE"
        ):
            raise RuntimeError("LinkedIn upload not ready.")
        if video:
            result = run(
                a,
                "LINKEDIN_CREATE_VIDEO_POST",
                video_urn=urn,
                commentary=text,
                visibility="PUBLIC",
                **({"title": title} if title else {}),
            )
            rid = result.get("post_id") or cp._pick_id(result)
        else:
            rid = linkedin_document(a, urn, text, title)
    else:
        slug = "LINKEDIN_CREATE_LINKED_IN_POST"
        images = [upload(p, "linkedin", slug) for p in paths]
        result = run(
            a,
            slug,
            author=a["urn"],
            commentary=text,
            visibility="PUBLIC",
            lifecycleState="PUBLISHED",
            **({"images": images} if images else {}),
        )
        rid = result.get("x_restli_id") or cp._pick_id(result)
    if not rid:
        raise RuntimeError("No confirmed LinkedIn post ID.")
    return str(rid), "https://www.linkedin.com/feed/update/" + str(rid) + "/"
