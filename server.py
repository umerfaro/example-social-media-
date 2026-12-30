import hashlib, shutil, tempfile
import fcntl, json, os, re, sqlite3, subprocess, time, uuid
from contextlib import asynccontextmanager, contextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
from threading import Event, Thread

from fastapi import FastAPI, UploadFile, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from PIL import Image
from pydantic import BaseModel, Field
import bridge as b
import workflow
from providers import posting
from connections import router

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("MANAGER_DATA", HERE / "data"))
MEDIA = DATA / "media"
os.umask(0o077)
MEDIA.mkdir(parents=True, exist_ok=True)


@contextmanager
def db():
    c = sqlite3.connect(DATA / "schedule.db", timeout=15)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def setup():
    with db() as c:
        c.executescript(
            workflow.SCHEMA
            + """
        CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, name TEXT, kind TEXT, size INTEGER);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, batch TEXT, account TEXT, fingerprint TEXT,
          label TEXT, via TEXT, due REAL, data TEXT, state TEXT DEFAULT 'scheduled',
          remote TEXT, link TEXT, note TEXT DEFAULT '', updated REAL, UNIQUE(batch,account));
        CREATE TABLE IF NOT EXISTS library(id TEXT PRIMARY KEY, folder TEXT DEFAULT '', digest TEXT);
        CREATE TABLE IF NOT EXISTS tracking(account TEXT PRIMARY KEY,fingerprint TEXT,enabled INTEGER,last_day TEXT DEFAULT '',saved INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS metrics(job TEXT,day TEXT,views INTEGER,likes INTEGER,comments INTEGER,shares INTEGER,PRIMARY KEY(job,day));
        CREATE TABLE IF NOT EXISTS followers(account TEXT,day TEXT,total INTEGER,PRIMARY KEY(account,day));
        CREATE TABLE IF NOT EXISTS voices(account TEXT PRIMARY KEY,voice TEXT);
        CREATE TABLE IF NOT EXISTS guard(job TEXT PRIMARY KEY,account TEXT,signature TEXT,attempt INTEGER DEFAULT 0, next REAL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS signature_idx ON guard(account,signature);
        CREATE INDEX IF NOT EXISTS due ON jobs(state,due);
        UPDATE jobs SET state='check',note='Interrupted. Check the destination before scheduling again.' WHERE state='sending';
        """
        )


def signature(c, d):
    hashes = []
    for f in d["files"]:
        source = c.execute(
            "select source from derivatives where id=?", (f["id"],)
        ).fetchone()
        if source and (MEDIA / source[0]).is_file():
            f = dict(f, id=source[0])
        row = c.execute("select digest from library where id=?", (f["id"],)).fetchone()
        digest = row[0] if row else None
        if not digest:
            with (MEDIA / f["id"]).open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            c.execute(
                "insert into library(id,digest) values(?,?) on conflict(id) do update set digest=excluded.digest",
                (f["id"], digest),
            )
        hashes.append(digest)
    return (
        ",".join(sorted(hashes))
        or "text:"
        + hashlib.sha256(" ".join(d["text"].casefold().split()).encode()).hexdigest()
    )


class Target(BaseModel):
    cover: str = ""
    frame: int | None = Field(default=None, ge=0)
    destination: str = ""
    first_comment: str = Field(default="", max_length=500)
    reuse: bool = False
    account: str
    files: list[str] = Field(max_length=10)
    caption: str = Field(default="", max_length=5000)
    hashtags: str = Field(default="", max_length=1000)
    title: str = Field(default="", max_length=100)
    when: float | Literal["now"]
    privacy: str = ""
    consent: bool = False
    comment: bool = False
    duet: bool = False
    stitch: bool = False


class Plan(BaseModel):
    batch: uuid.UUID
    targets: list[Target] = Field(min_length=1, max_length=50)


def can_comment(a):
    return a.get("via") == "composio" and a["platform"] in ("instagram", "facebook")


def schedule(plan):
    return schedule_many([plan], False)


def schedule_many(plans, bulk=True, preview=False):
    available = {a["id"]: a for a in b.channels()}
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        for plan in plans:
            batch = str(plan.batch)
            immediate = any(t.when == "now" for t in plan.targets)
            if immediate and (bulk or any(t.when != "now" for t in plan.targets)):
                raise ValueError("Post now requires one immediate plan for all selected accounts.")
            confirmed_at = time.time()
            prior = c.execute(
                "select account,data,state,due from jobs where batch=?", (batch,)
            ).fetchall()
            if prior:
                submitted = {t.account: t.model_dump() for t in plan.targets}
                mismatch = "This review was already submitted with different details. Check Schedule before trying again."
                if len(prior) != len(plan.targets) or len(submitted) != len(prior):
                    raise ValueError(mismatch)
                for old in prior:
                    saved = json.loads(old["data"])
                    saved["files"] = [x["id"] for x in saved["files"]]
                    original = Target.model_validate(saved).model_dump()
                    # Compare the original intent on retries, independent of the server clock.
                    original_due = original["when"]
                    if saved.get("immediate"):
                        original["when"] = "now"
                    if (
                        original != submitted.get(old["account"])
                        or old["state"] in ("cancelled", "failed", "missed", "check")
                        or abs(old["due"] - original_due) > 1
                    ):
                        raise ValueError(mismatch)
                continue
            seen = set()
            for t in plan.targets:
                a = available.get(t.account)
                if not a or t.account in seen:
                    raise ValueError("Refresh your connected accounts.")
                seen.add(t.account)
                d = t.model_dump()
                d["files"] = []
                for fid in t.files:
                    f = c.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
                    if not f or not (MEDIA / fid).is_file() or dict(f) in d["files"]:
                        raise ValueError("Missing or repeated attachment.")
                    d["files"].append(dict(f))
                d["tags"] = [
                    x.lstrip("#")
                    for x in re.split(r"[,\s]+", t.hashtags)
                    if x.strip("#")
                ]
                d["text"] = (
                    t.caption.strip() + "\n\n" + " ".join("#" + x for x in d["tags"])
                ).strip()
                d["title"] = t.title.strip()
                try:
                    if immediate:
                        due = confirmed_at
                        d.update(when=due, immediate=True)
                    else:
                        if t.when <= time.time():
                            raise ValueError("Choose a future date and time.")
                        due = posting._when(t.when)
                    b.validate(a, d, d["files"])
                    workflow.enforce(c, t.account, due)
                    workflow.validate_media(sys.modules[__name__], c, a, d)
                except ValueError as e:
                    raise ValueError(a["label"] + " · " + str(e)) from None
                acc = b.ac.get(t.account)
                if t.destination and t.destination != b.identity(acc):
                    raise ValueError("Account changed. Rebuild this review.")
                if t.first_comment.strip() and not can_comment(a):
                    raise ValueError(
                        "First comments need a Composio Facebook or Instagram account."
                    )
                for old in c.execute(
                    "SELECT id,data FROM jobs WHERE account=? AND state NOT IN ('cancelled','failed') AND id NOT IN (SELECT job FROM guard)",
                    (t.account,),
                ).fetchall():
                    try:
                        old_sig = signature(c, json.loads(old["data"]))
                    except OSError:
                        continue
                    c.execute(
                        "insert into guard(job,account,signature) values(?,?,?)",
                        (old["id"], t.account, old_sig),
                    )
                sig = signature(c, d)
                conflict = c.execute(
                    """SELECT state,due FROM guard JOIN jobs ON jobs.id=guard.job
                    WHERE guard.account=? AND signature=? AND state NOT IN ('cancelled','failed')
                    ORDER BY abs(due-?) LIMIT 1""",
                    (t.account, sig, due),
                ).fetchone()
                if conflict and (not t.reuse or abs(due - conflict["due"]) < 900):
                    raise ValueError(
                        f"{a['name']} · Duplicate content ({conflict['state']}). For intentional repeats allow reuse and separate by at least 15 minutes."
                    )
                if (
                    bulk
                    and c.execute(
                        "select 1 from jobs where account=? and abs(due-?)<60 and state in ('scheduled','sending','waiting')",
                        (t.account, due),
                    ).fetchone()
                ):
                    raise ValueError(
                        f"{a['name']} · Time slot occupied. Pick another minute."
                    )
                jid = uuid.uuid4().hex
                c.execute(
                    "insert into guard(job,account,signature) values(?,?,?)",
                    (jid, t.account, sig),
                )
                c.execute(
                    """INSERT INTO jobs(id,batch,account,fingerprint,label,via,due,data,updated)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        jid,
                        batch,
                        t.account,
                        b.identity(acc),
                        a["label"] + " · " + a["name"],
                        a["via"],
                        due,
                        json.dumps(d),
                        time.time(),
                    ),
                )
        if preview:
            c.rollback()
            return {"valid": True}
    return {"saved": True}


class Bulk(BaseModel):
    plans: list[Plan] = Field(min_length=1, max_length=300)


def finish(jid, state, note="", remote=None, link=None):
    with db() as c:
        c.execute(
            "UPDATE jobs SET state=?,note=?,remote=coalesce(?,remote),link=?,updated=? WHERE id=?",
            (
                state,
                note,
                remote,
                link if str(link).startswith("https://") else None,
                time.time(),
                jid,
            ),
        )


def work(row):
    jid = row["id"]
    if row["state"] == "waiting":
        try:
            status, detail = b.z.state(row["remote"])
            if status == "posted":
                finish(jid, "posted", link=detail)
            elif status == "failed":
                finish(
                    jid,
                    "failed",
                    "Check this post in Zernio for the platform response.",
                )
            elif time.time() - row["due"] > 172800:
                finish(jid, "check", "Check Zernio for the final status.")
        except Exception:
            finish(jid, "waiting", "Status unavailable. Check Zernio.")
        return
    try:
        a = b.ac.get(row["account"])
        if not a or b.identity(a) != row["fingerprint"]:
            return finish(
                jid, "failed", "The connection changed. Reconnect and schedule again."
            )
        d = json.loads(row["data"])
        paths = [MEDIA / f["id"] for f in d["files"]]
        if not all(x.is_file() for x in paths):
            return finish(jid, "failed", "Attachment missing.")
        # Only retry transient transport failures before any publishing request.
        import socket
        from urllib.parse import urlparse

        host = (
            "backend.composio.dev"
            if a.get("via") == "composio"
            else urlparse(b.ac.config.ZERNIO_API).hostname
            if b.ac.is_zernio(a)
            else {
                "youtube": "www.googleapis.com",
                "linkedin": "api.linkedin.com",
                "twitter": "api.x.com",
                "tiktok": "open.tiktokapis.com",
            }.get(a["platform"])
        )
        if host and (
            a.get("composio_account") or a.get("access_token") or a.get("zid")
        ):
            try:
                with socket.create_connection((host, 443), timeout=5):
                    pass
            except OSError:
                with db() as c:
                    c.execute(
                        "INSERT OR IGNORE INTO guard(job,account,signature) VALUES(?,?,?)",
                        (jid, row["account"], signature(c, d)),
                    )
                    tries = c.execute(
                        "select attempt from guard where job=?", (jid,)
                    ).fetchone()[0]
                    if tries < 3:
                        c.execute(
                            "update guard set attempt=attempt+1,next=? where job=?",
                            (time.time() + [30, 90, 240][tries], jid),
                        )
                        c.execute(
                            "update jobs set state='scheduled',note=? where id=?",
                            (
                                f"Offline before sending. Retry {tries + 1}/3 pending.",
                                jid,
                            ),
                        )
                        return
                return finish(jid, "failed", "Network unavailable. No post sent.")
        if d.get("cover"):
            d["_cover_path"] = MEDIA / d["cover"]
        rid, url = b.send(a, d, paths, jid)
        if not rid:
            raise RuntimeError()
        note = ""
        if d.get("first_comment", "").strip() and can_comment(a):
            try:
                from providers.social import run

                if a["platform"] == "instagram":
                    run(
                        a,
                        "INSTAGRAM_POST_IG_MEDIA_COMMENTS",
                        ig_media_id=str(rid),
                        message=d["first_comment"],
                    )
                else:
                    run(
                        a,
                        "FACEBOOK_CREATE_COMMENT",
                        object_id=str(rid),
                        page_id=a["page_id"],
                        message=d["first_comment"],
                    )
                note = "First comment sent."
            except Exception:
                note = "Post sent. Check first comment manually."
        if d.get("cover") and a["platform"] == "youtube" and not b.ac.is_zernio(a):
            try:
                workflow.youtube_cover(sys.modules[__name__], a, rid, d["_cover_path"])
            except Exception:
                note += " Video sent. Set the thumbnail manually in YouTube Studio."
        finish(
            jid,
            "waiting" if b.ac.is_zernio(a) else "posted",
            note=note,
            remote=str(rid),
            link=url,
        )
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        finish(
            jid,
            "check",
            f"{row['via']} · {code or type(exc).__name__}. Check the destination and connection before resubmitting.",
        )


def claim():
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = c.execute(
            """SELECT * FROM jobs WHERE (state='scheduled' AND due<=? AND NOT EXISTS(SELECT 1 FROM guard WHERE job=jobs.id AND next>strftime('%s','now')+0))
                    OR (state='waiting' AND updated<=?) ORDER BY due LIMIT 1""",
            (now, now - 45),
        ).fetchone()
        if row:
            if row["state"] == "scheduled" and now - row["due"] > 900:
                c.execute(
                    "UPDATE jobs SET state='missed',note='Over 15 minutes late. Pick another time.' WHERE id=?",
                    (row["id"],),
                )
                return
            c.execute(
                "UPDATE jobs SET state=?,updated=? WHERE id=?",
                (
                    "sending" if row["state"] == "scheduled" else "waiting",
                    now,
                    row["id"],
                ),
            )
            return dict(row)


def backup():
    folder = DATA / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / (time.strftime("schedule-%Y-%m-%d") + ".db")
    if dest.exists():
        return
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        name = Path(tmp) / "snapshot"
        out = sqlite3.connect(name)
        try:
            with db() as c:
                c.backup(out)
        finally:
            out.close()
        name.replace(dest)


def maintenance(stop):
    while not stop.is_set():
        try:
            backup()
        except (OSError, sqlite3.Error):
            pass
        try:
            workflow.maintain(sys.modules[__name__])
        except Exception:
            pass
        stop.wait(3600)


def daily_metrics(stop):
    import insights

    while not stop.is_set():
        try:
            insights.collect_daily(sys.modules[__name__], stop)
        except Exception:
            pass
        stop.wait(3600)


def loop(stop):
    with ThreadPoolExecutor(5) as pool:
        active = {}
        while not stop.wait(1):
            active = {k: v for k, v in active.items() if not v.done()}
            try:
                while len(active) < 5 and (row := claim()):
                    if row["id"] not in active:
                        active[row["id"]] = pool.submit(work, row)
            except sqlite3.Error:
                stop.wait(3)


@asynccontextmanager
async def lifespan(app):
    with (DATA / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        setup()
        stop = Event()
        worker = Thread(target=loop, args=(stop,), daemon=True)
        worker.start()
        Thread(target=daily_metrics, args=(stop,), daemon=True).start()
        Thread(target=maintenance, args=(stop,), daemon=True).start()
        try:
            yield
        finally:
            stop.set()
            worker.join()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Framework validation details can contain the original credential payload.
    return JSONResponse({"detail": "Check the required fields and value formats."},
                        422, headers={"Cache-Control": "no-store"})


@app.middleware("http")
async def local(request: Request, next_handler):
    path = request.url.path
    callback = re.fullmatch(r"/oauth/[^/]+/callback", path)
    public_read = request.method == "GET" and (
        path in {"/", "/app.js", "/studio.js", "/workflow.js"}
        or callback or path.startswith("/media/")
    )
    if not public_read and request.headers.get("x-manager") != "1":
        return JSONResponse({}, 403)
    if not (callback and public_read):
        origin = request.headers.get("origin")
        if origin is not None and origin != "http://" + request.headers.get("host", ""):
            return JSONResponse({}, 403)
        if path.startswith("/media/") and request.headers.get("sec-fetch-site") in {
            "same-site", "cross-site"
        }:
            return JSONResponse({}, 403)

    # Bound request size before multipart spooling or JSON parsing. Browser
    # FormData and the local MCP client both send known-length uploads.
    if request.method != "GET":
        if "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Send a known-length request."}, 411)
        length = request.headers.get("content-length", "0")
        if not re.fullmatch(r"[0-9]{1,16}", length):
            return JSONResponse({}, 400)
        limit = 513 if path.rstrip("/") == "/media" else 16
        if int(length) > limit * 1024**2:
            return JSONResponse({"detail": "Request too large."}, 413)
    r = await next_handler(request)
    r.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        }
    )
    return r


@app.get("/")
def home():
    return FileResponse(HERE / "index.html")


@app.get("/app.js")
def js():
    return FileResponse(HERE / "app.js", media_type="application/javascript")


@app.get("/studio.js")
def studio_script():
    return FileResponse(HERE / "studio.js", media_type="application/javascript")


@app.get("/backups")
def snapshots():
    return {
        "latest": max(
            (p.stat().st_mtime for p in (DATA / "backups").glob("schedule-*.db")),
            default=None,
        )
    }


@app.get("/accounts")
def accounts():
    return dict(
        accounts=[
            dict(a, destination=b.identity(b.ac.get(a["id"]))) for a in b.channels()
        ],
        zernio=bool(b.z.key()),
        composio=b.cp.ready(),
    )


@app.get("/creator/{aid}")
def creator(aid: str):
    try:
        return b.ac.tiktok_info(aid)
    except Exception:
        raise HTTPException(
            400, "Could not load TikTok permissions. Check Accounts."
        ) from None


@app.post("/media")
def upload(file: UploadFile):
    name = Path(file.filename or "").name[:200]
    ext = Path(name).suffix.lower()
    kind = {
        ".jpg": "image",
        ".jpeg": "image",
        ".png": "image",
        ".mp4": "video",
        ".pdf": "document",
    }.get(ext)
    if (
        not kind
        or not file.size
        or file.size > dict(image=20, video=512, document=100)[kind] * 1024**2
    ):
        raise HTTPException(
            400, "Choose JPG/PNG up to 20 MB, MP4 up to 512 MB or PDF up to 100 MB."
        )
    path = MEDIA / (uuid.uuid4().hex + ext)
    created = False
    try:
        if kind == "image":
            with Image.open(file.file, formats=("PNG", "JPEG")) as img:
                if (
                    img.format != ("PNG" if ext == ".png" else "JPEG")
                    or img.width * img.height > 50000000
                ):
                    raise ValueError()
                img.verify()
        elif kind == "document":
            if file.file.read(5) != b"%PDF-":
                raise ValueError()
        else:
            if file.file.read(8)[4:] != b"ftyp":
                raise ValueError()
        file.file.seek(0)
        with path.open("xb") as dest:
            created = True

            shutil.copyfileobj(file.file, dest)
        if kind == "video":
            info = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-f",
                    "mov",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=codec_name",
                    "-of",
                    "csv=p=0",
                    str(path),
                ],
                timeout=20,
            )
            if not info.strip():
                raise ValueError()
    except Exception:
        if created:
            path.unlink(missing_ok=True)
        raise HTTPException(
            400, "Invalid or unreadable media. Check the format and ffprobe."
        ) from None
    try:
        with db() as c:
            c.execute(
                "INSERT INTO files VALUES (?,?,?,?)", (path.name, name, kind, file.size)
            )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return dict(id=path.name, name=name, kind=kind, size=file.size)


@app.get("/media/{fid}")
def media(fid: str):
    with db() as c:
        row = c.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
    if not row:
        raise HTTPException(404)
    return FileResponse(
        MEDIA / fid, filename=row["name"] if row["kind"] == "document" else None
    )


@app.post("/jobs")
def create(plan: Plan):
    try:
        return schedule(plan)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/jobs")
def jobs():
    with db() as c:
        rows = c.execute("""SELECT id,label,via,due,data,state,note,link,updated FROM jobs
            ORDER BY state IN ('scheduled','sending','waiting') DESC,
            CASE WHEN state='scheduled' THEN due ELSE -due END""")
        return [dict(r, data=json.loads(r["data"])) for r in rows]


@app.post("/jobs/{jid}")
def change(jid: str, when: float | None = None):
    try:
        due = posting._when(when) if when is not None else None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if (
            due
            and c.execute(
                """select 1 from guard a join guard g on a.signature=g.signature and a.account=g.account join jobs j on j.id=g.job where a.job=? and g.job<>a.job and j.state not in ('cancelled','failed') and abs(j.due-?)<900""",
                (jid, due),
            ).fetchone()
        ):
            raise HTTPException(409, "Duplicate within 15 minutes.")
        if (
            due
            and c.execute(
                "select 1 from jobs where id<>? and account=(select account from jobs where id=?) and state in ('scheduled','sending','waiting') and abs(due-?)<60",
                (jid, jid, due),
            ).fetchone()
        ):
            raise HTTPException(409, "This time is occupied. Choose another minute.")
        if due:
            row = c.execute("select account from jobs where id=?", (jid,)).fetchone()
            if row:
                workflow.enforce(c, row[0], due, jid)
        c.execute("update guard set attempt=0,next=0 where job=?", (jid,))
        result = c.execute(
            """UPDATE jobs SET state=?,due=coalesce(?,due),note='',updated=?
            WHERE id=? AND state IN ('scheduled','missed')""",
            ("scheduled" if due else "cancelled", due, time.time(), jid),
        )
        if not result.rowcount:
            raise HTTPException(409, "Post already processed. Refresh the queue.")
    return {"saved": True}


from providers import writer


@app.get("/writer")
def writer_status():
    return writer.settings()


@app.post("/writer/settings")
def writer_settings(body: writer.Settings):
    return writer.save(body)


def writer_paths(body: writer.Brief):
    paths = []
    with db() as c:
        for fid in body.files:
            if (
                not re.fullmatch(r"[0-9a-f]{32}\.(?:jpg|jpeg|png|mp4|pdf)", fid)
                or not c.execute("select 1 from files where id=?", (fid,)).fetchone()
                or not (MEDIA / fid).is_file()
            ):
                raise HTTPException(400, "Missing attachment. Import it again.")
            paths.append(MEDIA / fid)
    return paths


@app.post("/writer/transcript")
def local_transcript(body: writer.Brief):
    paths = writer_paths(body)
    if len(paths) != 1 or paths[0].suffix != ".mp4":
        raise HTTPException(400, "Choose one uploaded MP4.")
    return writer.speech.transcript(paths[0], body.language)


@app.post("/writer")
def suggest_text(body: writer.Brief):
    with db() as c:
        voices = dict(c.execute("select account,voice from voices"))
    body.voices = (
        {
            a["platform"]: voices[a["id"]]
            for a in b.channels()
            if a["id"] in body.accounts and voices.get(a["id"])
        }
        if body.accounts
        else {}
    )
    return writer.suggest(body, writer_paths(body))


@app.post("/writer/models")
def writer_models(body: writer.models.Choice):
    return writer.models.list_models(body)


@app.post("/bulk")
def submit_bulk(body: Bulk, preview: bool = False):
    if len({p.batch for p in body.plans}) != len(body.plans):
        raise HTTPException(400, "Repeated batch ID.")
    try:
        return schedule_many(body.plans, preview=preview)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@app.get("/library")
def library():
    with db() as c:
        return [
            dict(x)
            for x in c.execute(
                "select files.*,coalesce(folder,'') folder from files left join library using(id) order by files.rowid desc"
            )
        ]


class Folder(BaseModel):
    id: str
    folder: str = Field(max_length=60)


@app.post("/library")
def organize(body: Folder):
    with db() as c:
        if not c.execute("select 1 from files where id=?", (body.id,)).fetchone():
            raise HTTPException(404)
        c.execute(
            "insert into library(id,folder) values(?,?) on conflict(id) do update set folder=excluded.folder",
            (body.id, body.folder.strip()),
        )
    return {"saved": True}


import sys, studio

studio.register(app, sys.modules[__name__])
workflow.register(app, sys.modules[__name__])


@app.get("/workflow.js")
def workflow_script():
    return FileResponse(HERE / "workflow.js", media_type="application/javascript")
