"""Planning and growth features. No worker here publishes drafts."""

import json, time, statistics, re, tempfile, subprocess, uuid
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field
import httpx
import insights, studio
from providers import trends

SCHEMA = """
CREATE TABLE IF NOT EXISTS derivatives(id TEXT PRIMARY KEY,source TEXT);
CREATE TABLE IF NOT EXISTS recycling(account TEXT PRIMARY KEY,week TEXT,job TEXT,draft TEXT);
CREATE TABLE IF NOT EXISTS profiles(account TEXT PRIMARY KEY, prefs TEXT);
CREATE TABLE IF NOT EXISTS rivals(account TEXT,name TEXT,day TEXT,total INTEGER,views INTEGER,PRIMARY KEY(account,name,day));
CREATE TABLE IF NOT EXISTS experiments(account TEXT,kind TEXT,a TEXT,b TEXT,PRIMARY KEY(account,kind,a,b));
CREATE TABLE IF NOT EXISTS inbox(id TEXT PRIMARY KEY,account TEXT,fingerprint TEXT,remote TEXT,kind TEXT,author TEXT,body TEXT,stamp REAL,status TEXT,UNIQUE(account,fingerprint,remote));
CREATE TABLE IF NOT EXISTS briefs(account TEXT,week TEXT,report TEXT,PRIMARY KEY(account,week));
"""


class Profile(BaseModel):
    brand: str = Field(default="", max_length=60)
    tags: str = Field(default="", max_length=1000)
    cap: int = Field(default=0, ge=0, le=500)
    gap: int = Field(default=0, ge=0, le=43200)
    goal: int = Field(default=0, ge=0, le=10**10)
    handle: str = Field(default="", max_length=80)
    weekly: bool = False
    monitor: bool = False
    recycle: bool = False


def prefs(c, aid):
    row = c.execute("select prefs from profiles where account=?", (aid,)).fetchone()
    return Profile(**json.loads(row[0])) if row else Profile()


def busy(c, aid, exclude=""):
    return [
        r[0]
        for r in c.execute(
            "select due from jobs where account=? and id<>? and state in ('scheduled','sending','waiting','posted','check')",
            (aid, exclude),
        )
    ]


def conflict(p, occupied, t):
    if any(abs(t - u) < max(1, p.gap) * 60 for u in occupied):
        return "Time occupied or inside minimum interval."
    if (
        p.cap
        and sum(
            datetime.fromtimestamp(u).date() == datetime.fromtimestamp(t).date()
            for u in occupied
        )
        >= p.cap
    ):
        return "Daily posting limit reached."


def enforce(c, aid, t, exclude=""):
    p = prefs(c, aid)
    if p.gap or p.cap:
        issue = conflict(p, busy(c, aid, exclude), t)
        if issue:
            raise HTTPException(409, issue)


def performance(s, aid):
    data = insights.dashboard(s, aid)
    for post in data["posts"]:
        m = post["metrics"]
        post["rate"] = (
            round(
                100
                * sum(m.get(k) or 0 for k in ("likes", "comments", "shares"))
                / m["views"],
                3,
            )
            if m.get("views")
            else None
        )
    return data


def slots(s, aid, start, n, weekdays, spread):
    if not 1 <= n <= 200 or not time.time() <= start <= time.time() + 366 * 86400:
        raise HTTPException(
            400, "Choose a future start within one year and 1–200 posts."
        )
    hours = defaultdict(list)
    for post in performance(s, aid)["posts"]:
        if post["rate"] is not None:
            hours[datetime.fromtimestamp(post["due"]).hour].append(post["rate"])
    first = datetime.fromtimestamp(start)
    if first.second or first.microsecond:
        first = (first + timedelta(minutes=1)).replace(second=0, microsecond=0)
    ranked = sorted(hours, key=lambda h: statistics.mean(hours[h]), reverse=True)
    order = list(dict.fromkeys(ranked + [first.hour, 18, 12, 9] + list(range(24))))
    with s.db() as c:
        p, used = prefs(c, aid), busy(c, aid)
    out = []
    for i in range(n):
        day = first + timedelta(days=i * 30 // n if spread else 0)
        for offset in range(366):
            if (day + timedelta(days=offset)).timestamp() > time.time() + 367 * 86400:
                raise HTTPException(409, "No space within a year.")
            d = day + timedelta(days=offset)
            if weekdays and d.weekday() > 4:
                continue
            t = next(
                (
                    t
                    for h in order
                    if (
                        t := d.replace(
                            hour=h, minute=first.minute, second=0, microsecond=0
                        ).timestamp()
                    )
                    >= start
                    and t <= time.time() + 366 * 86400
                    and not conflict(p, used, t)
                ),
                None,
            )
            if t is not None:
                break
        else:
            raise HTTPException(409, "No space within a year. Review posting limits.")
        out.append(t)
        used.append(t)
    return dict(times=sorted(out), hours=ranked, samples=sum(map(len, hours.values())))


class Rival(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    total: int = Field(ge=0, le=10**11)
    views: int = Field(ge=0, le=10**13)


class Pair(BaseModel):
    kind: Literal["thumbnail", "hook", "caption"]
    a: str
    b: str


def report(s, aid, auto=False):
    today = datetime.now().date()
    week = str(today - timedelta(days=today.weekday()))
    with s.db() as c:
        if (
            auto
            and c.execute(
                "select 1 from briefs where account=? and week=?", (aid, week)
            ).fetchone()
        ):
            return
    data = performance(s, aid)
    posts = [
        p for p in data["posts"] if p["due"] >= time.time() - 604800 and p["metrics"]
    ]
    if not posts:
        if auto:
            return
        raise HTTPException(400, "Sync metrics for posts from the last 7 days first.")
    result = studio.ask(
        'Return {"report":"..."} with a short weekly performance summary, hypotheses and next experiment. Use only supplied metrics. These are cumulative counts for posts published in the last week.',
        dict(posts=posts[:40], followers=data["followers"][-7:]),
    )
    text = str(result["report"])
    with s.db() as c:
        c.execute("insert or replace into briefs values(?,?,?)", (aid, week, text))
    return text


def refresh_winner(s, aid):
    today = datetime.now().date()
    week = str(today - timedelta(days=today.weekday()))
    with s.db() as c:
        if c.execute(
            "select 1 from recycling where account=? and week=?", (aid, week)
        ).fetchone():
            return
        rows = c.execute(
            """select j.id,j.data from jobs j join guard g on g.job=j.id
            where j.account=? and j.state='posted' and j.due<? and j.fingerprint=?
            and not exists(select 1 from guard x join jobs y on x.job=y.id where x.signature=g.signature and x.account=j.account and y.due>j.due and y.state not in ('cancelled','failed'))""",
            (aid, time.time() - 2592000, s.b.identity(s.b.ac.get(aid))),
        ).fetchall()
    candidates = {r[0]: json.loads(r[1]) for r in rows}
    posts = [p for p in performance(s, aid)["posts"] if p["rate"] is not None]
    if not posts:
        return
    threshold = statistics.median(p["rate"] for p in posts)
    for p in sorted(posts, key=lambda x: -x["rate"]):
        if not p["rate"] or p["rate"] < threshold or p["id"] not in candidates:
            continue
        d = candidates[p["id"]]
        if not d["files"]:
            continue
        result = studio.ask(
            'Return {"caption":"...","title":"...","hashtags":"..."} with a fresh hook and original language. Avoid dated offers or claims. Keep title under 100 characters.',
            dict(
                title=p["title"],
                caption=d["caption"],
                tags=p["tags"],
                platform=s.b.ac.get(aid)["platform"],
            ),
        )
        if not isinstance(result.get("caption"), str) or not result["caption"].strip():
            return
        draft = dict(
            caption=result["caption"],
            title=str(result.get("title") or "")[:100] if p["title"] else "",
            hashtags=str(result.get("hashtags") or ""),
            when=slots(s, aid, time.time() + 86400, 1, False, False)["times"][0],
        )
        with s.db() as c:
            c.execute(
                "insert or replace into recycling values(?,?,?,?)",
                (aid, week, p["id"], json.dumps(draft)),
            )
        return


def maintain(s):
    with s.db() as c:
        settings = {k: json.loads(v) for k, v in c.execute("select * from profiles")}
        weekly = [a for a, v in settings.items() if v.get("weekly")]
    for a in s.b.channels():
        try:
            raw = s.b.ac.get(a["id"])
            if (
                a["via"] == "direct"
                and raw.get("refresh_token")
                and raw.get("expires", 0) <= time.time()
            ):
                getattr(
                    s.b.ac,
                    dict(
                        youtube="_yt_token",
                        twitter="_x_token",
                        linkedin="_li_token",
                        tiktok="_tt_token",
                    )[a["platform"]],
                )(raw)
        except Exception:
            pass
        for flag, task in [("recycle", refresh_winner), ("monitor", sync)]:
            if settings.get(a["id"], {}).get(flag):
                try:
                    task(s, a["id"])
                except Exception:
                    pass
        if a["id"] in weekly:
            try:
                report(s, a["id"], True)
            except Exception:
                pass


def register(app, s):
    @app.get("/patterns/{aid}")
    def patterns(aid: str):
        rows = [
            p
            for p in performance(s, aid)["posts"]
            if p["rate"] is not None and p["rate"] > 0
        ]
        return [
            dict(
                hook=r["caption"].splitlines()[0][:120] if r["caption"] else r["title"],
                rate=r["rate"],
            )
            for r in sorted(rows, key=lambda p: -p["rate"])[:3]
        ]

    @app.get("/profiles")
    def profiles():
        with s.db() as c:
            return {a: json.loads(v) for a, v in c.execute("select * from profiles")}

    @app.post("/profiles/{aid}")
    def save(aid: str, d: Profile):
        with s.db() as c:
            c.execute(
                "insert or replace into profiles values (?,?)",
                (aid, d.model_dump_json()),
            )
        return d

    @app.get("/slots/{aid}")
    def recommend(
        aid: str, start: float, n: int = 1, weekdays: bool = False, spread: bool = True
    ):
        return slots(s, aid, start, n, weekdays, spread)

    @app.get("/growth/{aid}")
    def growth(aid: str):
        data = performance(s, aid)
        with s.db() as c:
            for k, table in [
                ("pairs", "experiments"),
                ("reports", "briefs"),
                ("rivals", "rivals"),
            ]:
                data[k] = [
                    dict(r)
                    for r in c.execute(
                        "select * from "
                        + table
                        + " where account=? order by rowid desc",
                        (aid,),
                    )
                ]
            data["profile"] = prefs(c, aid)
            latest = c.execute(
                "select job,draft from recycling where account=?", (aid,)
            ).fetchone()
            data["winner"] = (
                dict(job=latest[0], draft=json.loads(latest[1])) if latest else None
            )
        rates = [p["rate"] for p in data["posts"] if p["rate"] is not None]
        data["baseline"] = statistics.median(rates) if rates else None
        return data

    @app.post("/rivals/{aid}")
    def rival(aid: str, d: Rival):
        with s.db() as c:
            c.execute(
                "insert or replace into rivals values(?,?,?,?,?)",
                (aid, d.name.strip(), str(datetime.now().date()), d.total, d.views),
            )
        return d

    @app.post("/pairs/{aid}")
    def pair(aid: str, d: Pair):
        ids = {p["id"] for p in performance(s, aid)["posts"]}
        if d.a == d.b or not {d.a, d.b} <= ids:
            raise HTTPException(
                400, "Choose two different published posts from this account."
            )
        with s.db() as c:
            c.execute(
                "insert or ignore into experiments values(?,?,?,?)",
                (aid, d.kind, d.a, d.b),
            )
        return d

    @app.post("/week/{aid}")
    def weekly_report(aid: str):
        try:
            return dict(report=report(s, aid))
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(502, "Check your writing provider.") from None

    @app.get("/discover")
    def discover(region: str, niche: str = ""):
        if region not in trends.REGIONS:
            raise HTTPException(400, "Unknown region")
        words = re.findall(r"\w+", niche.lower())
        return {
            k: [
                topic
                for topic in trends.cached(k, region)[0]
                if not words or any(w in topic.lower() for w in words)
            ]
            for k in ["google", "twitter"]
        }

    media_routes(app, s)
    inbox_routes(app, s)


def probe(path):
    try:
        meta = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-f",
                    "mov",
                    "-show_entries",
                    "stream=codec_type,codec_name,width,height:format=duration",
                    "-of",
                    "json",
                    str(path),
                ],
                timeout=25,
            )
        )
        v = next(x for x in meta["streams"] if x["codec_type"] == "video")
        return dict(
            width=v["width"],
            height=v["height"],
            seconds=float(meta["format"]["duration"]),
            compatible=v["codec_name"] == "h264"
            and all(
                x["codec_name"] == "aac"
                for x in meta["streams"]
                if x["codec_type"] == "audio"
            ),
        )
    except Exception:
        raise HTTPException(
            400, "Cannot read video. Export an MP4 with H.264 and AAC."
        ) from None


def validate_media(s, c, a, d):
    video = len(d["files"]) == 1 and d["files"][0]["kind"] == "video"
    via, p = a["via"], a["platform"]
    if video:
        info = probe(s.MEDIA / d["files"][0]["id"])
        if not info["compatible"]:
            raise ValueError("Convert to H.264/AAC with Optimize in Bulk planner.")
    if d.get("cover"):
        if not video or not (
            (via == "direct" and p in ("youtube", "linkedin"))
            or (via == "zernio" and p in ("youtube", "linkedin", "facebook"))
        ):
            raise ValueError("Image cover unsupported for this destination.")
        row = c.execute(
            "select kind,size from files where id=?", (d["cover"],)
        ).fetchone()
        if (
            not row
            or row[0] != "image"
            or row[1] > 2 * 1024**2
            or not (s.MEDIA / d["cover"]).is_file()
        ):
            raise ValueError("Choose a library image up to 2 MB.")
    if d.get("frame") is not None:
        if (
            not video
            or (via, p) not in [("direct", "tiktok"), ("composio", "instagram")]
            or d["frame"] >= info["seconds"] * 1000
        ):
            raise ValueError(
                "Choose a valid video frame on TikTok direct or Instagram Composio."
            )


def youtube_cover(s, a, rid, path):
    httpx.post(
        "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
        params=dict(videoId=rid, uploadType="media"),
        headers={
            "Authorization": "Bearer " + s.b.ac._yt_token(a),
            "Content-Type": "image/png" if path.suffix == ".png" else "image/jpeg",
        },
        content=path.read_bytes(),
        timeout=60,
    ).raise_for_status()


def media_routes(app, s):
    def store_derivative(out, fid):
        item = studio.store(s, out)
        with s.db() as c:
            c.execute(
                "insert into derivatives values(?,coalesce((select source from derivatives where id=?),?))",
                (item["id"], fid, fid),
            )
        return item

    @app.post("/cover-copy/{fid}")
    def cover_copy(fid: str, image: str):
        path, cover = s.writer_paths(studio.writer.Brief(files=[fid, image]))
        if path.suffix != ".mp4" or cover.suffix not in (".png", ".jpg", ".jpeg"):
            raise HTTPException(400, "Choose an MP4 and a JPG or PNG cover.")
        # Fit the still to the decoded video, preserving its aspect ratio and audio timeline.
        filters = (
            "[1:v:0][0:v:0]scale=rw:rh:force_original_aspect_ratio=decrease:force_divisible_by=2[still];"
            "[0:v:0]drawbox=color=black:t=fill:enable='lt(t,0.15)'[back];"
            "[back][still]overlay=(W-w)/2:(H-h)/2:enable='lt(t,0.15)'[v]"
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "covered.mp4"
            try:
                subprocess.run([
                    "ffmpeg", "-nostdin", "-v", "error",
                    "-protocol_whitelist", "file", "-f", "mov", "-i", str(path),
                    "-protocol_whitelist", "file", "-i", str(cover),
                    "-filter_complex", filters, "-map", "[v]", "-map", "0:a:0?",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                    "-preset", "veryfast", "-c:a", "aac", "-movflags", "+faststart", str(out)
                ], check=True, timeout=1800)
            except (OSError, subprocess.SubprocessError):
                raise HTTPException(400, "Could not make the cover copy. Check FFmpeg and free space.") from None
            return store_derivative(out, fid)

    @app.post("/optimize/{fid}")
    def optimize(fid: str, platform: str):
        path = s.writer_paths(studio.writer.Brief(files=[fid]))[0]
        if path.suffix != ".mp4":
            raise HTTPException(400, "Select a video.")
        info = probe(path)
        size = (
            "1080:1920"
            if platform in ("instagram", "tiktok", "facebook")
            else ("1920:1080" if info["width"] >= info["height"] else "1080:1920")
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "optimized.mp4"
            try:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-v",
                        "error",
                        "-protocol_whitelist",
                        "file",
                        "-f",
                        "mov",
                        "-i",
                        str(path),
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0?",
                        "-vf",
                        f"scale={size}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={size}:(ow-iw)/2:(oh-ih)/2,setsar=1",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "24",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "128k",
                        "-movflags",
                        "+faststart",
                        str(out),
                    ],
                    check=True,
                    timeout=1800,
                )
            except Exception:
                raise HTTPException(
                    400, "Video conversion failed. Check FFmpeg and available storage."
                ) from None
            return store_derivative(out, fid)


class Message(BaseModel):
    author: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=5000)
    kind: Literal["comment", "mention"] = "comment"


class Reply(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    approved: bool = False


def yt(s, a, resource, **kwargs):
    r = httpx.request(
        "POST" if "json" in kwargs else "GET",
        "https://www.googleapis.com/youtube/v3/" + resource,
        headers={"Authorization": "Bearer " + s.b.ac._yt_token(a)},
        timeout=25,
        **kwargs,
    )
    r.raise_for_status()
    return r.json()


def sync(s, aid):
    from providers.social import run

    a = s.b.ac.get(aid)
    fp = s.b.identity(a)
    p = a["platform"]
    with s.db() as c:
        ids = [
            r[0]
            for r in c.execute(
                "select remote from jobs where account=? and fingerprint=? and state='posted' and remote is not null order by due desc limit 10",
                (aid, fp),
            )
        ]
        handle = prefs(c, aid).handle.strip().lstrip("@").lower()
    count = 0

    def add(rid, author, body, mention=False):
        nonlocal count
        if not rid or not body:
            return
        kind = (
            "mention"
            if mention or (handle and "@" + handle in body.lower())
            else "comment"
        )
        with s.db() as c:
            count += c.execute(
                "insert or ignore into inbox values(?,?,?,?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    aid,
                    fp,
                    str(rid),
                    kind,
                    author or p,
                    body[:5000],
                    time.time(),
                    "new",
                ),
            ).rowcount

    if a.get("via") == "composio" and p == "twitter":
        for x in run(
            a, "TWITTER_GET_USER_MENTIONS", id=a["user_id"], max_results=50
        ).get("data", []):
            add(x.get("id"), x.get("author_id"), x.get("text"), True)
    elif a.get("via") == "composio" and p in ("instagram", "facebook"):
        for rid in ids:
            result = (
                run(
                    a,
                    "INSTAGRAM_GET_IG_MEDIA_COMMENTS",
                    ig_media_id=rid,
                    fields="id,text,username,timestamp",
                )
                if p == "instagram"
                else run(
                    a,
                    "FACEBOOK_GET_COMMENTS",
                    object_id=rid,
                    page_id=a["page_id"],
                    fields="id,from,message,created_time",
                )
            )
            for x in result.get("data", []):
                add(
                    x.get("id"),
                    x.get("username") or (x.get("from") or {}).get("name"),
                    x.get("text") or x.get("message"),
                )
    elif p == "youtube" and not s.b.ac.is_zernio(a):
        for rid in ids:
            for item in yt(
                s,
                a,
                "commentThreads",
                params=dict(
                    part="snippet", videoId=rid, maxResults=50, textFormat="plainText"
                ),
            )["items"]:
                x = item["snippet"]["topLevelComment"]
                add(
                    x["id"],
                    x["snippet"]["authorDisplayName"],
                    x["snippet"]["textDisplay"],
                )
    else:
        raise HTTPException(400, "Manual inbox only for this connection.")
    return dict(added=count)


def inbox_routes(app, s):
    @app.get("/inbox")
    def listing():
        with s.db() as c:
            return [
                dict(r)
                for r in c.execute(
                    "select id,account,kind,author,body,stamp,status,remote is not null as linked from inbox order by stamp desc limit 500"
                )
            ]

    @app.post("/collect/{aid}")
    def collect(aid: str):
        try:
            return sync(s, aid)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                502, "Sync incomplete. Check permissions in Accounts and refresh."
            ) from None

    @app.post("/inbox/{aid}")
    def manual(aid: str, m: Message):
        with s.db() as c:
            c.execute(
                "insert into inbox values(?,?,?,?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    aid,
                    "",
                    None,
                    m.kind,
                    m.author,
                    m.body,
                    time.time(),
                    "new",
                ),
            )
        return {"saved": True}

    @app.post("/respond/{mid}/{action}")
    def respond(
        mid: str, action: Literal["draft", "send", "archive"], d: Reply | None = None
    ):
        from providers.social import run

        with s.db() as c:
            r = c.execute("select * from inbox where id=?", (mid,)).fetchone()
            if not r:
                raise HTTPException(404, "Message missing.")
            if action == "archive":
                c.execute("update inbox set status='archived' where id=?", (mid,))
                return {"saved": True}
            if action == "draft":
                return studio.ask(
                    'Write a friendly short reply in the same language as this comment. No invented claims. Return {"reply":"..."}',
                    r["body"],
                )
            a = s.b.ac.get(r["account"])
            if (
                not d
                or not d.approved
                or not d.text.strip()
                or not r["remote"]
                or not a
                or s.b.identity(a) != r["fingerprint"]
                or a["platform"] not in ("instagram", "facebook", "youtube")
            ):
                raise HTTPException(
                    400, "Review account and approval. Manual replies must be copied."
                )
            if not c.execute(
                "update inbox set status='check' where id=? and status='new'", (mid,)
            ).rowcount:
                raise HTTPException(409, "Already attempted. Verify on platform.")
        try:
            if a["platform"] == "youtube":
                yt(
                    s,
                    a,
                    "comments",
                    params=dict(part="snippet"),
                    json=dict(snippet=dict(parentId=r["remote"], textOriginal=d.text)),
                )
            elif a["platform"] == "instagram":
                run(
                    a,
                    "INSTAGRAM_POST_IG_COMMENT_REPLIES",
                    ig_comment_id=r["remote"],
                    message=d.text,
                )
            else:
                run(
                    a,
                    "FACEBOOK_CREATE_COMMENT",
                    object_id=r["remote"],
                    page_id=a["page_id"],
                    message=d.text,
                )
        except Exception:
            raise HTTPException(
                502,
                "Check the conversation before replying manually. Auto-retry disabled.",
            ) from None
        with s.db() as c:
            c.execute("update inbox set status='sent' where id=?", (mid,))
        return {"sent": True}
