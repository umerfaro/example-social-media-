"""Local cumulative snapshots. Missing provider fields stay unknown."""

import datetime as dt
import json, time
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field
from providers.social import run

KEYS = ("views", "likes", "comments", "shares")


class Snapshot(BaseModel):
    account: str
    job: str = ""
    day: dt.date
    followers: int | None = Field(None, ge=0, le=10**15)
    views: int | None = Field(None, ge=0, le=10**15)
    likes: int | None = Field(None, ge=0, le=10**15)
    comments: int | None = Field(None, ge=0, le=10**15)
    shares: int | None = Field(None, ge=0, le=10**15)


def record(s, d):
    if d.day > dt.date.today():
        raise HTTPException(400, "Choose today or a past date.")
    with s.db() as c:
        values = [getattr(d, k) for k in KEYS]
        if any(x is not None for x in values):
            row = c.execute(
                "select due from jobs where account=? and id=? and state='posted'",
                (d.account, d.job),
            ).fetchone()
            if not row or dt.date.fromtimestamp(row[0]) > d.day:
                raise HTTPException(
                    400, "Select a published post and a date on or after publication."
                )
            c.execute(
                """insert into metrics values(?,?,?,?,?,?) on conflict(job,day) do update set
            views=coalesce(excluded.views,views), likes=coalesce(excluded.likes,likes),
            comments=coalesce(excluded.comments,comments),shares=coalesce(excluded.shares,shares)""",
                (d.job, d.day.isoformat(), *values),
            )
        elif d.followers is None:
            raise HTTPException(400, "Enter at least one count.")
        if d.followers is not None:
            c.execute(
                "insert or replace into followers values(?,?,?)",
                (d.account, d.day.isoformat(), d.followers),
            )
    return {"saved": True}


def dashboard(s, account):
    with s.db() as c:
        posts = []
        for r in c.execute(
            "select id,due,data from jobs where state='posted' and account=? order by due desc",
            (account,),
        ):
            data = json.loads(r["data"])
            point = c.execute(
                "select * from metrics where job=? order by day desc limit 1",
                (r["id"],),
            ).fetchone()
            posts.append(
                dict(
                    id=r["id"],
                    due=r["due"],
                    caption=data.get("text", "")[:350],
                    title=data.get("title", ""),
                    tags=data.get("tags", []),
                    metrics=dict(point) if point else {},
                )
            )
        return dict(
            posts=posts,
            followers=[
                dict(r)
                for r in c.execute(
                    "select day,total from followers where account=? order by day",
                    (account,),
                )
            ],
        )


def yt(s, a, resource, **params):
    token = s.b.ac._yt_token(a)
    return (
        httpx.get(
            "https://www.googleapis.com/youtube/v3/" + resource,
            params=dict(part="statistics", **params),
            headers={"Authorization": "Bearer " + token},
            timeout=20,
        )
        .raise_for_status()
        .json()["items"][0]["statistics"]
    )


def read_counts(s, a, remote=None):
    platform = a["platform"]
    if platform == "youtube" and not s.b.ac.is_zernio(a):
        if not remote:
            return {
                "followers": yt(s, a, "channels", mine="true").get("subscriberCount")
            }
        r = yt(s, a, "videos", id=remote)
        return dict(
            views=r.get("viewCount"),
            likes=r.get("likeCount"),
            comments=r.get("commentCount"),
        )
    if a.get("via") != "composio":
        return {}
    if platform == "instagram":
        if not remote:
            return dict(
                followers=run(
                    a,
                    "INSTAGRAM_GET_USER_INFO",
                    ig_user_id=a.get("user_id") or "me",
                    fields="followers_count",
                ).get("followers_count")
            )
        r = run(
            a,
            "INSTAGRAM_GET_IG_MEDIA",
            ig_media_id=remote,
            fields="id,like_count,comments_count",
        )
        result = dict(likes=r.get("like_count"), comments=r.get("comments_count"))
        try:
            for m in run(
                a,
                "INSTAGRAM_GET_IG_MEDIA_INSIGHTS",
                ig_media_id=remote,
                metric=["views", "shares"],
            )["data"]:
                if m["name"] in ("views", "shares"):
                    result[m["name"]] = m["values"][0]["value"]
        except Exception:
            pass
        return result
    if platform == "facebook":
        if not remote:
            pages = run(
                a,
                "FACEBOOK_LIST_MANAGED_PAGES",
                user_id="me",
                fields="id,followers_count",
            )["data"]
            return dict(
                followers=next(
                    p for p in pages if str(p["id"]) == str(a["page_id"])
                ).get("followers_count")
            )
        r = run(
            a,
            "FACEBOOK_GET_POST",
            post_id=remote,
            page_id=a["page_id"],
            fields="shares,likes.limit(0).summary(true),comments.limit(0).summary(true)",
        )
        return dict(
            likes=r.get("likes", {}).get("summary", {}).get("total_count"),
            comments=r.get("comments", {}).get("summary", {}).get("total_count"),
            shares=r.get("shares", {}).get("count"),
        )
    return {}


def health(s, live=False):
    out = []
    for item in s.b.channels():
        a = s.b.ac.get(item["id"])
        expires = a.get("expires") or 0
        status = item["problem"] or "Configured locally"
        if live and not item["problem"]:
            try:
                if item["via"] == "composio":
                    r = s.b.cp._request(
                        "GET",
                        "/connected_accounts/" + a["composio_account"],
                        timeout=12,
                    )
                    status = (
                        "Active"
                        if r.get("status") == "ACTIVE"
                        else "Check Composio connection"
                    )
                elif item["via"] == "zernio":
                    status = (
                        "Listed in Zernio"
                        if any(
                            x.get("id") == a["zid"]
                            and x.get("status") not in ("disconnected", "parked")
                            for x in s.b.z._list_accounts(s.b.z.key())
                        )
                        else "Reconnect in Zernio"
                    )
                elif item["platform"] == "youtube":
                    yt(s, a, "channels", mine="true")
                    expires = s.b.ac.get(item["id"]).get("expires")
                    status = "Active"
            except Exception:
                status = "Could not verify · check provider"
        if expires and expires < time.time() + 86400:
            status += (
                " · token expired"
                if expires < time.time()
                else " · token expires within 24h"
            ) + (" (refresh available)" if a.get("refresh_token") else "")
        out.append(
            dict(id=item["id"], name=item["name"], status=status, expires=expires)
        )
    return out


def register(app, s):
    @app.get("/health/accounts")
    def check():
        return health(s)

    @app.post("/health/accounts")
    def live():
        return health(s, True)

    @app.get("/analytics")
    def report(account: str):
        data = dashboard(s, account)
        a = s.b.ac.get(account)
        if not a:
            raise HTTPException(404, "Unknown account")
        with s.db() as c:
            row = c.execute(
                "select enabled,last_day,saved from tracking where account=? and fingerprint=?",
                (account, s.b.identity(a)),
            ).fetchone()
        return dict(data, available=supported(a), tracking=dict(row) if row else {})

    @app.post("/analytics")
    def save(d: Snapshot):
        if not s.b.ac.get(d.account):
            raise HTTPException(404, "Unknown account")
        return record(s, d)

    @app.post("/sync")
    def fetch(account: str):
        return sync(s, account)

    @app.post("/daily")
    def daily(account: str, enabled: bool):
        a = s.b.ac.get(account)
        if not a or (enabled and not supported(a)):
            raise HTTPException(400, "Daily sync not supported for this account.")
        with s.db() as c:
            c.execute(
                "insert or replace into tracking(account,fingerprint,enabled) values(?,?,?)",
                (account, s.b.identity(a), enabled),
            )
        return {"enabled": enabled}


def supported(a):
    return (
        a.get("via") == "composio" and a["platform"] in ("facebook", "instagram")
    ) or (a.get("via") in ("", "direct", None) and a["platform"] == "youtube")


def collect_daily(s, stop):
    today = dt.date.today().isoformat()
    with s.db() as c:
        accounts = c.execute(
            "select account,fingerprint from tracking where enabled=1 and last_day<>?",
            (today,),
        ).fetchall()
    for account, fingerprint in accounts:
        if stop.is_set():
            return
        a = s.b.ac.get(account)
        if not a or s.b.identity(a) != fingerprint or not supported(a):
            continue
        with s.db() as c:
            if not c.execute(
                "update tracking set last_day=? where account=? and enabled=1 and last_day<>?",
                (today, account, today),
            ).rowcount:
                continue
        result = sync(s, account)
        with s.db() as c:
            c.execute(
                "update tracking set saved=? where account=?",
                (result["saved"], account),
            )


def sync(s, account: str):
    a = s.b.ac.get(account)
    if not a:
        raise HTTPException(404, "Unknown account")
    with s.db() as c:
        jobs = c.execute(
            "select id,remote from jobs where account=? and state='posted' and fingerprint=? and remote is not null order by due desc limit 30",
            (account, s.b.identity(a)),
        ).fetchall()
    count = 0
    for jid, remote in [("", None), *jobs]:
        try:
            data = read_counts(s, a, remote)
            if not any(v is not None for v in data.values()):
                continue
            record(s, Snapshot(day=dt.date.today(), account=account, job=jid, **data))
            count += 1
        except Exception:
            continue
    return {"saved": count, "checked": len(jobs) + 1}
