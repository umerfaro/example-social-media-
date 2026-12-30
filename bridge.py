"""Dispatch using Postroom’s local connection store."""

import hashlib, mimetypes, os, time
from urllib.parse import quote
import httpx
from providers import accounts as ac, composio_post as cp, zernio as z

LIMIT = dict(
    instagram=2200,
    facebook=5000,
    twitter=280,
    linkedin=3000,
    youtube=5000,
    tiktok=2200,
    threads=500,
)


def channels():
    out = []
    for a in ac.list_accounts():
        p, via = a["platform"], a["via"] or "direct"
        if p not in LIMIT:
            continue
        problem = ""
        if via == "composio":
            if (
                p not in ("instagram", "facebook", "linkedin", "twitter")
                or not cp.ready()
                or cp._connect_key()
            ):
                problem = "Connect through a Composio project key in Postroom."
        elif via == "zernio":
            if not z.key():
                problem = "Set up Zernio in Postroom."
        elif via != "direct" or p not in ("twitter", "linkedin", "tiktok", "youtube"):
            problem = "Connect via Zernio or a supported Composio project."
        out.append(
            dict(
                id=a["id"],
                name=a["name"],
                platform=p,
                label=a["label"],
                via=via,
                limit=LIMIT[p],
                problem=problem,
            )
        )
    return out


def identity(acc):
    # Refuse a queued post if Postroom reuses a slot for a different destination.
    fields = (
        "id",
        "platform",
        "via",
        "zid",
        "composio_account",
        "page_id",
        "user_id",
        "urn",
        "name",
    )
    return hashlib.sha256(repr([acc.get(k) for k in fields]).encode()).hexdigest()


def validate(a, d, files):
    p = a["platform"]
    if a["problem"]:
        raise ValueError(a["problem"])
    kinds = {f["kind"] for f in files}
    kind = files[0]["kind"] if files else "text"
    if len(kinds) > 1 or (kind != "image" and len(files) > 1):
        raise ValueError("Choose ordered photos, one PDF or one video per destination.")
    if kind == "text" and (p in ("instagram", "tiktok", "youtube") or not d["text"]):
        raise ValueError("Add media or a supported text post.")
    if kind == "document" and p != "linkedin":
        raise ValueError("PDF carousels are for LinkedIn only.")
    if p in ("youtube", "tiktok") and kind != "video":
        raise ValueError("Choose one MP4.")
    if (kind == "document" or p == "youtube") and not d["title"]:
        raise ValueError("Add a title.")
    if len(d["text"]) > a["limit"]:
        raise ValueError("Shorten the caption and hashtags.")
    if kind == "image":
        maximum = (
            1
            if p == "facebook" and a["via"] == "composio"
            else 4
            if p == "twitter"
            else 10
        )
        if len(files) > maximum:
            raise ValueError(f"Choose up to {maximum} photo(s) for this connection.")
        if p == "twitter" and any(f["size"] > 5 * 1024**2 for f in files):
            raise ValueError("Each X image must be at most 5 MB.")
    if (
        p == "linkedin"
        and a["via"] == "composio"
        and kind == "document"
        and len(ac._LITTLE.sub(r"\\\1", d["text"])) > 3000
    ):
        raise ValueError("Shorten the LinkedIn document caption.")
    if p == "youtube" and d["privacy"] not in ("public", "unlisted", "private"):
        raise ValueError("Select visibility.")
    if p == "tiktok":
        if not d["consent"]:
            raise ValueError("Confirm your preview and consent.")
        ac.tiktok_choices(dict(d, mode="direct", title=d["text"]))


def put_file(url, path, headers):
    if not url.startswith("https://"):
        raise ValueError("Invalid storage URL")
    with path.open("rb") as f:
        httpx.put(
            url,
            content=f,
            headers={**headers, "Content-Length": str(path.stat().st_size)},
            timeout=600,
        ).raise_for_status()


def photo(path, platform, slug):
    mime = mimetypes.guess_type(path.name)[0]
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "md5").hexdigest()
    r = cp._request(
        "POST",
        "/files/upload/request",
        body=dict(
            toolkit_slug=platform,
            tool_slug=slug,
            filename=path.name,
            mimetype=mime,
            md5=digest,
        ),
    )
    headers = {"Content-Type": mime}
    if (r.get("metadata") or {}).get("storage_backend") == "azure_blob_storage":
        headers["x-ms-blob-type"] = "BlockBlob"
    put_file(r["new_presigned_url"], path, headers)
    return dict(name=path.name, mimetype=mime, s3key=r["key"])


def composio(a, paths, text, title, frame=None):
    p = a["platform"]
    if cp._connect_key() or not cp.ready():
        raise ValueError("Composio project unavailable")
    if p in ("linkedin", "twitter"):
        from providers import social

        publish = social.post_linkedin if p == "linkedin" else social.post_x
        if p == "linkedin":
            return publish(a, paths, text, title, photo)
        return publish(a, paths, text, photo)
    if paths and paths[0].suffix == ".mp4":
        if p == "instagram":
            return cp.post_instagram(a, paths[0], text, frame=frame)
        return cp.post_facebook(a, paths[0], title, text)

    def call(tool, **args):
        result = cp.execute(
            tool,
            args,
            a["composio_account"],
            timeout=360,
            user_id=a.get("composio_user_id") or "",
        )
        rid = cp._pick_id(result) or result.get("post_id")
        if not rid or result.get("unsuccessful"):
            raise RuntimeError("No confirmed post ID")
        return str(rid)

    if p == "facebook":
        slug = "FACEBOOK_CREATE_PHOTO_POST" if paths else "FACEBOOK_CREATE_POST"
        args = {"photo": photo(paths[0], p, slug)} if paths else {}
        return call(
            slug, page_id=a["page_id"], message=text, published=True, **args
        ), ""
    slug = "INSTAGRAM_POST_IG_USER_MEDIA"
    uid = a["user_id"]
    ids = [
        call(
            slug,
            ig_user_id=uid,
            image_file=photo(path, p, slug),
            **({"is_carousel_item": True} if len(paths) > 1 else {"caption": text}),
        )
        for path in paths
    ]
    container = (
        ids[0]
        if len(ids) == 1
        else call(
            slug, ig_user_id=uid, media_type="CAROUSEL", children=ids, caption=text
        )
    )
    return call(
        slug + "_PUBLISH", ig_user_id=uid, creation_id=container, max_wait_seconds=300
    ), ""


def zmedia(path, key):
    if path.suffix == ".mp4":
        return z.upload(path, key)
    mime = mimetypes.guess_type(path.name)[0]
    got = z._call(
        "POST",
        "/media/uploads",
        key,
        json=dict(filename=path.name, contentType=mime, size=path.stat().st_size),
        headers={"Idempotency-Key": os.urandom(16).hex()},
    )
    put_file(got["uploadUrl"], path, {"Content-Type": mime})
    done = z._call("POST", f"/media/uploads/{got['id']}/complete", key)
    return done.get("url") or got["url"]


def zsend(a, d, paths, jid):
    key = z.key()
    if not key:
        raise ValueError("Zernio key missing")
    items = [
        dict(type=f["kind"], url=zmedia(path, key))
        for f, path in zip(d["files"], paths)
    ]
    if d.get("_cover_path"):
        items[0]["thumbnail"] = zmedia(d["_cover_path"], key)
    body = z.build_post(a, "", d["title"], d["text"], d["privacy"], d["tags"])
    body.update(content=d["text"], mediaItems=items)
    if not d["title"]:
        body.pop("title", None)
    if a["platform"] == "tiktok":
        body["platforms"][0]["platformOptions"].update(
            privacyLevel=d["privacy"],
            allowComment=d["comment"],
            allowDuet=d["duet"],
            allowStitch=d["stitch"],
            expressConsentGiven=d["consent"],
            contentPreviewConfirmed=d["consent"],
        )
    return z._call(
        "POST", "/posts", key, json=body, headers={"Idempotency-Key": jid}, timeout=120
    )["id"], ""


def linkedin(a, paths, text, title, cover=None):
    if paths and paths[0].suffix == ".mp4":
        return ac.linkedin_upload(a, paths[0], text, title, cover)
    h = ac._li_headers(a)
    data = dict(
        author=a["urn"],
        commentary=ac._li_text(text),
        visibility="PUBLIC",
        lifecycleState="PUBLISHED",
        distribution=dict(
            feedDistribution="MAIN_FEED",
            targetEntities=[],
            thirdPartyDistributionChannels=[],
        ),
    )
    refs = []
    for path in paths:
        kind = "document" if path.suffix == ".pdf" else "image"
        api = ac.LI_API + "/rest/" + kind + "s"
        value = (
            httpx.post(
                api,
                params={"action": "initializeUpload"},
                headers=h,
                timeout=60,
                json={"initializeUploadRequest": {"owner": a["urn"]}},
            )
            .raise_for_status()
            .json()["value"]
        )
        put_file(value["uploadUrl"], path, {"Content-Type": "application/octet-stream"})
        urn = value[kind]
        for _ in range(60):
            status = (
                httpx.get(api + "/" + quote(urn, safe=""), headers=h, timeout=30)
                .raise_for_status()
                .json()["status"]
            )
            if status == "AVAILABLE":
                break
            if "FAILED" in status:
                raise RuntimeError("Processing failed")
            time.sleep(3)
        else:
            raise TimeoutError()
        refs.append(dict(id=urn))
    if refs:
        data["content"] = (
            {"multiImage": {"images": refs}}
            if len(refs) > 1
            else {"media": dict(refs[0], **({"title": title} if title else {}))}
        )
    r = httpx.post(
        ac.LI_API + "/rest/posts", json=data, headers=h, timeout=60
    ).raise_for_status()
    rid = r.headers["x-restli-id"]
    return rid, "https://www.linkedin.com/feed/update/" + rid + "/"


def twitter(a, paths, text):
    if paths and paths[0].suffix == ".mp4":
        return ac.x_upload(a, paths[0], text)
    h = {"Authorization": "Bearer " + ac._x_token(a)}
    body = {"text": text} if text else {}
    ids = []
    for path in paths:
        with path.open("rb") as f:
            r = httpx.post(
                ac.XAPI + "/media/upload",
                headers=h,
                files={"media": f},
                data={
                    "media_category": "tweet_image",
                    "media_type": mimetypes.guess_type(path.name)[0],
                },
                timeout=120,
            )
        ids.append(r.raise_for_status().json()["data"]["id"])
    if ids:
        body["media"] = {"media_ids": ids}
    rid = (
        httpx.post(ac.XAPI + "/tweets", headers=h, json=body, timeout=60)
        .raise_for_status()
        .json()["data"]["id"]
    )
    return rid, "https://x.com/i/status/" + rid


def send(a, d, paths, jid):
    if ac.is_zernio(a):
        return zsend(a, d, paths, jid)
    text, title = d["text"], d["title"]
    if a.get("via") == "composio":
        return composio(a, paths, text, title, d.get("frame"))
    if a["platform"] == "youtube":
        return ac.youtube_upload(a, paths[0], title, text, d["tags"], d["privacy"])
    if a["platform"] == "twitter":
        return twitter(a, paths, text)
    if a["platform"] == "linkedin":
        return linkedin(a, paths, text, title, d.get("_cover_path"))
    if a["platform"] == "tiktok":
        return ac.tiktok_direct(
            a, paths[0], ac.tiktok_choices(dict(d, mode="direct", title=text))
        )
    raise ValueError("Unsupported account")
