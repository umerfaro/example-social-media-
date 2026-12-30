# Adapted under the MIT license in providers/LICENSE.
import base64
import hashlib
import json
import re
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx


from . import config

_lock = threading.RLock()
_states = {}
_pkce = {}
APP_FOR = {
    "youtube": "google",
    "twitter": "x",
    "linkedin": "linkedin",
    "tiktok": "tiktok",
}


def _dir():
    return config.DATA_DIR


def app_keys(name):
    app = _read("apps.json", {}).get(name, {})
    return app.get("id", ""), app.get("secret", "")


def can_connect(p):
    return p in APP_FOR and all(app_keys(APP_FOR[p]))


def save_app(p, cid, secret):
    if p not in APP_FOR or not cid.strip() or not secret.strip():
        raise ValueError("Enter both fields.")
    with _lock:
        apps = _read("apps.json", {})
        apps[APP_FOR[p]] = dict(id=cid.strip(), secret=secret.strip())
        _write("apps.json", apps)


YT_SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
IG = "https://graph.instagram.com"
FB = "https://graph.facebook.com/v21.0"  # Instagram through Facebook login lives here
IG_AUDIO = "https://graph.facebook.com/v22.0"
IG_UPLOAD = "https://rupload.facebook.com/ig-api-upload/v21.0"
IG_SCOPES = "instagram_business_basic,instagram_business_content_publish"
TT = "https://open.tiktokapis.com/v2"
TT_SCOPES = "user.info.basic,video.publish,video.upload"  # video.upload: clips sent to the TikTok drafts
XAPI = "https://api.x.com/2"
X_SCOPES = "tweet.read tweet.write users.read media offline.access"
LI_AUTH = "https://www.linkedin.com/oauth/v2"
LI_API = "https://api.linkedin.com"
LI_SCOPES = "openid profile w_member_social"
TH = "https://graph.threads.com"
TH_SCOPES = "threads_basic,threads_content_publish"
# "twitter" is X: the same name Zernio uses, so a platform means the same thing wherever it appears
PLATFORM_NAMES = {
    "facebook": "Facebook",
    "youtube": "YouTube",
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "twitter": "X",
    "linkedin": "LinkedIn",
    "threads": "Threads",
}
# Accounts that post through Zernio (studio/zernio.py) can also be on these networks. Their "platform" is the name
# Zernio uses ("twitter" is X).
ZERNIO_NAMES = {
    **PLATFORM_NAMES,
    "twitter": "X",
    "linkedin": "LinkedIn",
    "threads": "Threads",
}


def _read(name, default):
    f = _dir() / name
    if not f.exists():
        return default
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return default


def _write(name, data):
    with _lock:
        d = _dir()
        tmp = d / (name + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        try:
            tmp.chmod(0o600)  # these hold posting tokens: readable by the app only
        except OSError:
            pass
        tmp.replace(d / name)


def redirect_for(platform: str) -> str:
    return f"{config.PUBLIC_URL}/oauth/{platform}/callback"


def _new_state(platform: str) -> str:
    state = secrets.token_urlsafe(16)
    for k in [k for k, v in list(_states.items()) if time.time() - v[1] > 900]:
        _states.pop(k, None)
        _pkce.pop(k, None)
    _states[state] = ("local", time.time(), platform)
    return state


def _take_state(state: str, platform: str):
    got = _states.pop(state or "", None)
    verifier = _pkce.pop(state or "", "")
    if not got or got[0] != "local" or got[2] != platform or time.time() - got[1] > 900:
        raise ValueError("This sign-in has expired. Press Connect again.")
    return verifier


def connect_url(platform: str) -> str:
    """Where the Connect button sends the browser: the platform's own sign-in page."""
    if platform == "facebook":
        raise ValueError(
            "Facebook connects through Composio. Add the API key in Settings, then press Connect."
        )
    if platform not in APP_FOR:
        raise ValueError("Unknown platform.")
    if not can_connect(platform):
        raise ValueError(
            f"Connecting {PLATFORM_NAMES[platform]} isn't set up on this server yet."
        )
    cid, _ = app_keys(APP_FOR[platform])
    state, redirect = _new_state(platform), redirect_for(platform)
    if platform == "youtube":
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
            {
                "client_id": cid,
                "redirect_uri": redirect,
                "response_type": "code",
                "scope": YT_SCOPES,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            }
        )
    if platform == "twitter":
        verifier = secrets.token_urlsafe(48)
        _pkce[state] = verifier
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        return "https://x.com/i/oauth2/authorize?" + urlencode(
            {
                "response_type": "code",
                "client_id": cid,
                "redirect_uri": redirect,
                "scope": X_SCOPES,
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
            quote_via=quote,
        )
    if platform == "linkedin":
        return f"{LI_AUTH}/authorization?" + urlencode(
            {
                "response_type": "code",
                "client_id": cid,
                "redirect_uri": redirect,
                "scope": LI_SCOPES,
                "state": state,
            },
            quote_via=quote,
        )
    return "https://www.tiktok.com/v2/auth/authorize/?" + urlencode(
        {
            "client_key": cid,
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": TT_SCOPES,
            "state": state,
        }
    )


def connect_finish(platform: str, code: str, state: str) -> dict:
    verifier = _take_state(state, platform)
    code = (code or "").split("#")[0]  # Instagram and Threads add "#_" to the code
    if not code:
        raise ValueError("The platform did not send a sign-in code. Try again.")
    if platform == "twitter":
        return _x_finish(code, verifier)
    return {
        "youtube": _youtube_finish,
        "tiktok": _tiktok_finish,
        "linkedin": _linkedin_finish,
    }[platform](code)


def is_zernio(acc) -> bool:
    """Does this account post through Zernio, rather than through the platform's own app on this server?"""
    return bool(acc) and acc.get("via") == "zernio"


def _all() -> list:
    return [
        a
        for a in _read("accounts.json", [])
        if a.get("platform") in (ZERNIO_NAMES if is_zernio(a) else PLATFORM_NAMES)
    ]


def get(aid):
    return next((a for a in _all() if a["id"] == aid), None)


def _put(acc):
    with _lock:
        rest = [a for a in _all() if a["id"] != acc["id"]]
        _write("accounts.json", rest + [acc])


def remove(aid):
    with _lock:
        _write("accounts.json", [a for a in _all() if a["id"] != aid])


def _check(r, what):
    if r.status_code >= 400:
        raise RuntimeError(f"{what} failed ({r.status_code}): {r.text[:300]}")
    return r


def _youtube_finish(code: str) -> dict:
    cid, secret = app_keys("google")
    tok = _check(
        httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": cid,
                "client_secret": secret,
                "redirect_uri": redirect_for("youtube"),
                "grant_type": "authorization_code",
            },
            timeout=30,
        ),
        "Google sign-in",
    ).json()
    if "refresh_token" not in tok:
        raise ValueError(
            "Google did not return a long-lived sign-in. Remove Postroom's access in your Google account and connect again."
        )
    ch = _check(
        httpx.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {tok['access_token']}"},
            timeout=30,
        ),
        "Reading the channel",
    ).json()
    if not ch.get("items"):
        raise ValueError(
            "That Google account has no YouTube channel. Create one on YouTube, then connect again."
        )
    item = ch["items"][0]
    acc = {
        "id": f"yt_{item['id']}",
        "platform": "youtube",
        "name": item["snippet"]["title"],
        "added": time.time(),
        "refresh_token": tok["refresh_token"],
        "access_token": tok["access_token"],
        "expires": time.time() + tok.get("expires_in", 3600) - 60,
    }
    _put(acc)
    return acc


def _yt_token(acc) -> str:
    if acc.get("expires", 0) > time.time():
        return acc["access_token"]
    cid, secret = app_keys("google")
    tok = _check(
        httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": cid,
                "client_secret": secret,
                "refresh_token": acc["refresh_token"],
                "grant_type": "refresh_token",
            },
            timeout=30,
        ),
        "Refreshing the YouTube sign-in",
    ).json()
    acc.update(
        access_token=tok["access_token"],
        expires=time.time() + tok.get("expires_in", 3600) - 60,
    )
    _put(acc)
    return acc["access_token"]


def youtube_upload(
    acc,
    path: Path,
    title: str,
    description: str,
    tags: list,
    privacy: str,
    lang: str = "",
    recorded: float = 0,
):
    """Upload a clip as a Short. `lang`: the language spoken and written (two letters), so YouTube shows it to the
    right viewers and captions it properly; `recorded`: when the stream or video was recorded."""
    token = _yt_token(acc)
    meta = {
        "snippet": {
            "title": re.sub(r"[<>]", "", title)[:100] or "Clip",
            "description": re.sub(r"[<>]", "", description)[:4900],
            "tags": tags[:15],
            "categoryId": "20",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "embeddable": True,
            "publicStatsViewable": True,
            "license": "youtube",
            "containsSyntheticMedia": False,
        },
    }
    if re.fullmatch(r"[a-z]{2}", lang or ""):
        meta["snippet"].update(defaultLanguage=lang, defaultAudioLanguage=lang)
    parts = "snippet,status"
    if recorded:
        meta["recordingDetails"] = {
            "recordingDate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(recorded))
        }
        parts += ",recordingDetails"
    size = path.stat().st_size
    start = _check(
        httpx.post(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": parts},
            json=meta,
            headers={
                "Authorization": f"Bearer {token}",
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(size),
            },
            timeout=60,
        ),
        "Starting the YouTube upload",
    )
    with path.open("rb") as f:
        done = _check(
            httpx.put(
                start.headers["Location"],
                content=f.read(),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "video/mp4",
                },
                timeout=900,
            ),
            "Uploading to YouTube",
        ).json()
    return done["id"], f"https://www.youtube.com/shorts/{done['id']}"


def composio_import(platform: str) -> list:
    """Import supported profiles and Pages from the active Composio project."""
    from . import composio_post

    if platform not in ("instagram", "facebook", "twitter", "linkedin"):
        raise ValueError("Unknown platform.")
    if not composio_post.ready():
        raise ValueError(
            "Add a Composio API key in Settings, Connected apps, then press Connect again."
        )

    linked = composio_post.connections(platform)
    if not linked:
        name = PLATFORM_NAMES[platform]
        raise ValueError(
            f"No {name} account is connected in Composio yet. Connect it there, then press Connect again."
        )
    if platform in ("linkedin", "twitter"):
        from .social import import_profiles

        return import_profiles(platform, linked)
    names = []
    if platform == "instagram":
        for conn in linked:
            me = composio_post.instagram_profile(
                conn["id"], user_id=conn.get("user_id") or ""
            )
            uid, username = str(me.get("id") or ""), str(me.get("username") or "")
            if not uid or not username:
                raise RuntimeError("Composio did not return the Instagram account.")
            kind = str(me.get("account_type") or "").upper()
            if kind and kind not in ("BUSINESS", "MEDIA_CREATOR"):
                raise ValueError(
                    f"@{username} is a personal Instagram account. Switch it to Creator or Business, then connect again."
                )
            _put(
                {
                    "id": f"ig_{uid}",
                    "platform": "instagram",
                    "name": "@" + username,
                    "added": time.time(),
                    "user_id": uid,
                    "via": "composio",
                    "composio_account": conn["id"],
                    "composio_user_id": conn.get("user_id") or "",
                    "detail": "Posted through Composio",
                }
            )
            names.append("@" + username)
        return names
    for conn in linked:
        pages = [
            p
            for p in composio_post.facebook_pages(
                conn["id"], user_id=conn.get("user_id") or ""
            )
            if _page_can_post(p)
        ]
        for page in pages:
            pid, label = (
                str(page.get("id") or ""),
                str(page.get("name") or "Facebook Page"),
            )
            if not pid:
                continue
            _put(
                {
                    "id": f"fb_{pid}",
                    "platform": "facebook",
                    "name": label,
                    "added": time.time(),
                    "page_id": pid,
                    "via": "composio",
                    "composio_account": conn["id"],
                    "composio_user_id": conn.get("user_id") or "",
                    "detail": "Posted through Composio",
                }
            )
            names.append(label)
    if not names:
        raise ValueError(
            "That Facebook login cannot post to any Page. In Composio, reconnect Facebook and allow the Page."
        )
    return names


def _page_can_post(page: dict) -> bool:
    tasks = page.get("tasks")
    if not tasks:
        return bool(page.get("id"))
    return "CREATE_CONTENT" in tasks or "MANAGE" in tasks


def _tt(r, what):
    """TikTok answers with an "error" object even on success; anything but "ok" is a failure."""
    try:
        data = r.json()
    except ValueError:
        data = {}
    err = data.get("error") if isinstance(data.get("error"), dict) else {}
    if (
        r.status_code >= 400
        or (err and err.get("code") not in (None, "ok"))
        or (isinstance(data.get("error"), str))
    ):
        code = err.get("code") or data.get("error") or r.status_code
        msg = err.get("message") or data.get("error_description") or r.text[:200]
        e = RuntimeError(f"{what} failed ({code}): {msg}")
        e.code = code
        raise e
    return data


def _tt_tokens(form: dict) -> dict:
    cid, secret = app_keys("tiktok")
    return _tt(
        httpx.post(
            f"{TT}/oauth/token/",
            data={"client_key": cid, "client_secret": secret, **form},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        ),
        "TikTok sign-in",
    )


def _tiktok_finish(code: str) -> dict:
    tok = _tt_tokens(
        {
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_for("tiktok"),
        }
    )
    if "video.publish" not in str(tok.get("scope", "")):
        raise ValueError(
            "Postroom needs permission to post videos. Connect again and allow posting."
        )
    acc = {
        "id": f"tt_{tok['open_id']}",
        "platform": "tiktok",
        "name": "TikTok account",
        "added": time.time(),
        "open_id": tok["open_id"],
        "access_token": tok["access_token"],
        "refresh_token": tok["refresh_token"],
        "scopes": str(tok.get("scope", "")),
        "expires": time.time() + int(tok.get("expires_in", 7200)) - 120,
    }
    try:
        info = _tiktok_creator(acc)
        acc["name"] = (
            "@" + info["creator_username"]
            if info.get("creator_username")
            else info.get("creator_nickname") or acc["name"]
        )
    except Exception:  # noqa: BLE001 - the name is only for showing
        pass
    _put(acc)
    return acc


def _tt_token(acc) -> str:
    if acc.get("expires", 0) > time.time():
        return acc["access_token"]
    tok = _tt_tokens(
        {"grant_type": "refresh_token", "refresh_token": acc["refresh_token"]}
    )
    # every refresh hands out a new refresh token and retires the old one: keep the new one straight away
    acc.update(
        access_token=tok["access_token"],
        refresh_token=tok.get("refresh_token", acc["refresh_token"]),
        expires=time.time() + int(tok.get("expires_in", 7200)) - 120,
    )
    _put(acc)
    return acc["access_token"]


def _tt_post(acc, path_, body, what):
    return (
        _tt(
            httpx.post(
                f"{TT}{path_}",
                json=body,
                timeout=60,
                headers={
                    "Authorization": f"Bearer {_tt_token(acc)}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
            ),
            what,
        ).get("data")
        or {}
    )


def _tiktok_creator(acc) -> dict:
    return _tt_post(
        acc, "/post/publish/creator_info/query/", {}, "Reading the TikTok account"
    )


def _tt_chunks(size: int) -> tuple:
    """(chunk size, how many). Up to 64 MB goes in one piece; bigger files in 10 MB pieces, the last one taking the rest."""
    if size <= 64_000_000:
        return size, 1
    return 10_000_000, size // 10_000_000


def tiktok_info(aid) -> dict:
    """What TikTok says about an account, for the posting screen: asked fresh every time the screen opens."""
    acc = get(aid)
    if not acc or acc.get("platform") != "tiktok" or is_zernio(acc):
        raise ValueError("That TikTok account isn't connected.")
    d = _tiktok_creator(acc)
    return {
        "nickname": d.get("creator_nickname") or acc["name"],
        "username": d.get("creator_username") or "",
        "privacy": [x for x in d.get("privacy_level_options") or [] if x in TT_LEVELS],
        "comment_off": bool(d.get("comment_disabled")),
        "duet_off": bool(d.get("duet_disabled")),
        "stitch_off": bool(d.get("stitch_disabled")),
        "max_seconds": int(d.get("max_video_post_duration_sec") or 0),
    }


def tiktok_choices(raw):
    """What was chosen on the posting screen for TikTok: {"mode": "draft"} (the clip goes to the person's TikTok
    drafts), or the person's own choices for a post straight from Postroom. None when nothing was chosen (automatic
    posts): then it is posted the way it always was (tiktok_upload)."""
    if not isinstance(raw, dict) or raw.get("mode") not in ("draft", "direct"):
        return None
    if raw["mode"] == "draft":
        return {"mode": "draft"}
    if raw.get("privacy") not in TT_LEVELS:
        raise ValueError("Choose who can see the TikTok post.")
    out = {
        "mode": "direct",
        "privacy": raw["privacy"],
        "frame": raw.get("frame"),
        "title": str(raw.get("title") or "").strip()[:2200],
        **{
            k: raw.get(k) is True
            for k in ("comment", "duet", "stitch", "own_brand", "branded")
        },
    }
    if raw.get("disclose") is not True:
        out["own_brand"] = out["branded"] = False
    elif not (out["own_brand"] or out["branded"]):
        raise ValueError("Say if the video promotes yourself, a third party, or both.")
    if out["branded"] and out["privacy"] == "SELF_ONLY":
        raise ValueError("Branded content visibility cannot be set to private.")
    return out


def _tt_send(box: dict, path: Path, size: int, chunk: int, count: int):
    with path.open("rb") as f:
        for n in range(count):
            first = n * chunk
            last = size - 1 if n == count - 1 else first + chunk - 1
            part = f.read(last - first + 1)
            r = httpx.put(
                box["upload_url"],
                content=part,
                timeout=900,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(part)),
                    "Content-Range": f"bytes {first}-{last}/{size}",
                },
            )
            if r.status_code not in (200, 201, 206):
                raise RuntimeError(
                    f"Uploading to TikTok failed ({r.status_code}): {r.text[:200]}"
                )


def _tt_wait(acc, publish_id: str, done: tuple) -> dict:
    for _ in range(120):
        st = _tt_post(
            acc,
            "/post/publish/status/fetch/",
            {"publish_id": publish_id},
            "Checking the TikTok post",
        )
        if st.get("status") in done:
            return st
        if st.get("status") == "FAILED":
            raise RuntimeError(
                f"TikTok did not publish the video: {st.get('fail_reason') or 'no reason given'}"
            )
        time.sleep(5)
    raise RuntimeError("TikTok took too long with the video.")


def tiktok_direct(acc, path: Path, choices: dict):
    """A post straight from Postroom, exactly as the person chose it on the posting screen (tiktok_choices)."""
    info = _tiktok_creator(acc)
    level = choices["privacy"]
    if level not in (info.get("privacy_level_options") or []):
        raise ValueError(
            "TikTok no longer offers that choice of who can see it. Post it again and choose again."
        )
    most = float(info.get("max_video_post_duration_sec") or 0)
    from . import media

    if most and media.probe(path)["duration"] > most + 0.5:
        raise ValueError(
            f"This TikTok account can post videos up to {int(most)} seconds. Make the clip shorter."
        )
    size = path.stat().st_size
    chunk, count = _tt_chunks(size)
    try:
        box = _tt_post(
            acc,
            "/post/publish/video/init/",
            {
                "post_info": {
                    "title": choices["title"],
                    "privacy_level": level,
                    "disable_comment": not choices["comment"]
                    or bool(info.get("comment_disabled")),
                    "disable_duet": not choices["duet"]
                    or bool(info.get("duet_disabled")),
                    "disable_stitch": not choices["stitch"]
                    or bool(info.get("stitch_disabled")),
                    "brand_organic_toggle": choices["own_brand"],
                    "brand_content_toggle": choices["branded"],
                    "video_cover_timestamp_ms": choices["frame"] if choices.get("frame") is not None else 1000,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": chunk,
                    "total_chunk_count": count,
                },
            },
            "Starting the TikTok post",
        )
    except RuntimeError as e:
        if "unaudited" in str(getattr(e, "code", "")):
            raise ValueError(
                "This server's TikTok app hasn't passed TikTok's review yet, so it can only post as "
                "Only you. Choose Only you, or post this clip again with Send to my drafts."
            )
        raise
    _tt_send(box, path, size, chunk, count)
    st = _tt_wait(acc, box["publish_id"], ("PUBLISH_COMPLETE",))
    ids = (
        st.get("publicaly_available_post_id")
        or st.get("publicly_available_post_id")
        or []
    )
    user = info.get("creator_username") or ""
    url = f"https://www.tiktok.com/@{user}/video/{ids[0]}" if ids and user else ""
    return str(ids[0]) if ids else box["publish_id"], url


def _fit(text: str, n: int) -> str:
    """The post text cut to what the network allows, ending on "…" when shortened."""
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _x_tokens(form: dict) -> dict:
    cid, secret = app_keys("x")
    return _check(
        httpx.post(
            f"{XAPI}/oauth2/token",
            data={**form, "client_id": cid},
            auth=(cid, secret),
            timeout=30,
        ),
        "X sign-in",
    ).json()


def _x_finish(code: str, verifier: str) -> dict:
    if not verifier:
        raise ValueError("This sign-in has expired. Press Connect again.")
    tok = _x_tokens(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_for("twitter"),
            "code_verifier": verifier,
        }
    )
    scope = str(tok.get("scope", ""))
    if "tweet.write" not in scope or not (
        "media" in scope.split() or "media.write" in scope.split()
    ):
        raise ValueError(
            "Postroom needs permission to post and upload videos. Connect again and allow both."
        )
    me = (
        _check(
            httpx.get(
                f"{XAPI}/users/me",
                headers={"Authorization": f"Bearer {tok['access_token']}"},
                timeout=30,
            ),
            "Reading the X account",
        )
        .json()
        .get("data")
        or {}
    )
    acc = {
        "id": f"x_{me['id']}",
        "platform": "twitter",
        "name": "@" + me.get("username", "account"),
        "added": time.time(),
        "user_id": str(me["id"]),
        "username": me.get("username", ""),
        "access_token": tok["access_token"],
        "refresh_token": tok.get("refresh_token", ""),
        "expires": time.time() + int(tok.get("expires_in", 7200)) - 120,
    }
    _put(acc)
    return acc


def _x_token(acc) -> str:
    if acc.get("expires", 0) > time.time():
        return acc["access_token"]
    if not acc.get("refresh_token"):
        raise RuntimeError(
            "The X sign-in has ended. Connect X again in Settings, Connected apps."
        )
    tok = _x_tokens(
        {"grant_type": "refresh_token", "refresh_token": acc["refresh_token"]}
    )
    # X hands out a new refresh token each time and retires the old one: keep the new one straight away
    acc.update(
        access_token=tok["access_token"],
        refresh_token=tok.get("refresh_token", acc["refresh_token"]),
        expires=time.time() + int(tok.get("expires_in", 7200)) - 120,
    )
    _put(acc)
    return acc["access_token"]


def x_upload(acc, path: Path, text: str):
    """A video post on X: the file goes up in pieces, X processes it, then the post is made with it."""
    auth = {"Authorization": f"Bearer {_x_token(acc)}"}
    size = path.stat().st_size
    box = _check(
        httpx.post(
            f"{XAPI}/media/upload/initialize",
            json={
                "media_type": "video/mp4",
                "total_bytes": size,
                "media_category": "tweet_video",
            },
            headers=auth,
            timeout=60,
        ),
        "Starting the X upload",
    ).json()
    mid = str((box.get("data") or {}).get("id") or "")
    if not mid:
        raise RuntimeError("X didn't say where to upload the video.")
    with path.open("rb") as f:
        n = 0
        while True:
            part = f.read(X_CHUNK)
            if not part:
                break
            _check(
                httpx.post(
                    f"{XAPI}/media/upload/{mid}/append",
                    data={"segment_index": str(n)},
                    files={"media": ("clip.mp4", part, "application/octet-stream")},
                    headers=auth,
                    timeout=300,
                ),
                "Uploading to X",
            )
            n += 1
    info = (
        _check(
            httpx.post(f"{XAPI}/media/upload/{mid}/finalize", headers=auth, timeout=60),
            "Finishing the X upload",
        )
        .json()
        .get("data")
        or {}
    ).get("processing_info")
    for _ in range(120):  # X processes the video before it can be posted
        if not info or info.get("state") == "succeeded":
            break
        if info.get("state") == "failed":
            why = (
                (info.get("error") or {}).get("message")
                if isinstance(info.get("error"), dict)
                else ""
            )
            raise RuntimeError(
                f"X couldn't process the video{': ' + why if why else '.'}"
            )
        time.sleep(max(1, min(30, int(info.get("check_after_secs") or 5))))
        info = (
            _check(
                httpx.get(
                    f"{XAPI}/media/upload",
                    params={"command": "STATUS", "media_id": mid},
                    headers=auth,
                    timeout=30,
                ),
                "Checking the X upload",
            )
            .json()
            .get("data")
            or {}
        ).get("processing_info")
    else:
        raise RuntimeError("X took too long to process the video.")
    post = (
        _check(
            httpx.post(
                f"{XAPI}/tweets",
                json={"text": _fit(text, 280), "media": {"media_ids": [mid]}},
                headers=auth,
                timeout=60,
            ),
            "Posting on X",
        )
        .json()
        .get("data")
        or {}
    )
    pid = str(post.get("id") or "")
    user = acc.get("username") or ""
    return pid, (f"https://x.com/{user}/status/{pid}" if pid and user else "")


def _li_headers(acc) -> dict:
    return {
        "Authorization": f"Bearer {_li_token(acc)}",
        "LinkedIn-Version": config.LINKEDIN_VERSION,
        "X-Restli-Protocol-Version": "2.0.0",
    }


def _linkedin_finish(code: str) -> dict:
    cid, secret = app_keys("linkedin")
    tok = _check(
        httpx.post(
            f"{LI_AUTH}/accessToken",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": cid,
                "client_secret": secret,
                "redirect_uri": redirect_for("linkedin"),
            },
            timeout=30,
        ),
        "LinkedIn sign-in",
    ).json()
    if "w_member_social" not in str(tok.get("scope", "w_member_social")):
        raise ValueError(
            "Postroom needs permission to post. Connect again and allow it."
        )
    me = _check(
        httpx.get(
            f"{LI_API}/v2/userinfo",
            headers={"Authorization": f"Bearer {tok['access_token']}"},
            timeout=30,
        ),
        "Reading the LinkedIn profile",
    ).json()
    until = time.time() + int(tok.get("expires_in", 5184000)) - 3600
    acc = {
        "id": f"li_{me['sub']}",
        "platform": "linkedin",
        "name": me.get("name") or "LinkedIn profile",
        "added": time.time(),
        "urn": f"urn:li:person:{me['sub']}",
        "access_token": tok["access_token"],
        "refresh_token": tok.get("refresh_token", ""),
        "expires": until,
        "detail": "Connect again by "
        + time.strftime("%d %b %Y", time.localtime(until)),
    }
    _put(acc)
    return acc


def _li_token(acc) -> str:
    if acc.get("expires", 0) > time.time():
        return acc["access_token"]
    if not acc.get("refresh_token"):
        # LinkedIn gives ordinary apps a 60-day sign-in with no way to renew it in the background
        raise RuntimeError(
            "The LinkedIn sign-in has ended (LinkedIn makes it last 60 days). Connect LinkedIn again in "
            "Settings, Connected apps, then retry."
        )
    cid, secret = app_keys("linkedin")
    tok = _check(
        httpx.post(
            f"{LI_AUTH}/accessToken",
            data={
                "grant_type": "refresh_token",
                "refresh_token": acc["refresh_token"],
                "client_id": cid,
                "client_secret": secret,
            },
            timeout=30,
        ),
        "Refreshing the LinkedIn sign-in",
    ).json()
    until = time.time() + int(tok.get("expires_in", 5184000)) - 3600
    acc.update(
        access_token=tok["access_token"],
        refresh_token=tok.get("refresh_token", acc["refresh_token"]),
        expires=until,
    )
    _put(acc)
    return acc["access_token"]


def _li_text(text: str) -> str:
    """LinkedIn reads post text in its own format, where these characters mean something: they are escaped, so the
    text shows exactly as written."""
    return _LITTLE.sub(r"\\\1", _fit(text, 2900))


def linkedin_upload(acc, path: Path, text: str, title: str, cover=None):
    """A video post on the member's own LinkedIn profile."""
    h = _li_headers(acc)
    size = path.stat().st_size
    init = (
        _check(
            httpx.post(
                f"{LI_API}/rest/videos",
                params={"action": "initializeUpload"},
                headers=h,
                timeout=60,
                json={
                    "initializeUploadRequest": {
                        "owner": acc["urn"],
                        "fileSizeBytes": size,
                        "uploadCaptions": False,
                        "uploadThumbnail": bool(cover),
                    }
                },
            ),
            "Starting the LinkedIn upload",
        )
        .json()
        .get("value")
        or {}
    )
    video, steps = init.get("video"), init.get("uploadInstructions") or []
    if not video or not steps:
        raise RuntimeError("LinkedIn didn't say where to upload the video.")
    if cover:
        httpx.put(init["thumbnailUploadUrl"],content=cover.read_bytes(),headers={"Content-Type":"application/octet-stream"},timeout=60).raise_for_status()
    tags = []
    with path.open("rb") as f:
        for st in steps:
            first, last = int(st["firstByte"]), int(st["lastByte"])
            f.seek(first)
            r = httpx.put(
                st["uploadUrl"],
                content=f.read(last - first + 1),
                timeout=600,
                headers={"Content-Type": "application/octet-stream"},
            )
            if r.status_code >= 400:
                raise RuntimeError(f"Uploading to LinkedIn failed ({r.status_code}).")
            tags.append(r.headers.get("etag", ""))
    _check(
        httpx.post(
            f"{LI_API}/rest/videos",
            params={"action": "finalizeUpload"},
            headers=h,
            timeout=60,
            json={
                "finalizeUploadRequest": {
                    "video": video,
                    "uploadToken": init.get("uploadToken", ""),
                    "uploadedPartIds": tags,
                }
            },
        ),
        "Finishing the LinkedIn upload",
    )
    for _ in range(120):  # LinkedIn processes the video before it can be posted
        st = _check(
            httpx.get(
                f"{LI_API}/rest/videos/{quote(video, safe='')}", headers=h, timeout=30
            ),
            "Checking the LinkedIn upload",
        ).json()
        if st.get("status") == "AVAILABLE":
            break
        if st.get("status") == "PROCESSING_FAILED":
            raise RuntimeError(
                f"LinkedIn couldn't process the video: {st.get('processingFailureReason') or 'no reason given'}"
            )
        time.sleep(5)
    else:
        raise RuntimeError("LinkedIn took too long to process the video.")
    r = _check(
        httpx.post(
            f"{LI_API}/rest/posts",
            headers=h,
            timeout=60,
            json={
                "author": acc["urn"],
                "commentary": _li_text(text),
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "content": {"media": {"title": (title or "Clip")[:200], "id": video}},
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False,
            },
        ),
        "Posting on LinkedIn",
    )
    urn = r.headers.get("x-restli-id", "")
    return urn, (f"https://www.linkedin.com/feed/update/{urn}/" if urn else "")


TT_LEVELS = (
    "PUBLIC_TO_EVERYONE",
    "FOLLOWER_OF_CREATOR",
    "MUTUAL_FOLLOW_FRIENDS",
    "SELF_ONLY",
)
X_CHUNK = 4 * 1024 * 1024  # X takes pieces of up to 8 MB; 4 MB keeps each request quick
_LITTLE = re.compile(r"([\\|{}@\[\]()<>#*_~])")


def list_accounts():
    return [
        dict(
            id=a["id"],
            platform=a["platform"],
            name=a["name"],
            via=a.get("via", ""),
            label=ZERNIO_NAMES[a["platform"]],
        )
        for a in _all()
    ]
