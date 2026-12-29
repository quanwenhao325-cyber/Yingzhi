"""Local-only Cinetic Lab server."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os, json, sys, threading, time, webbrowser, re, io, uuid, tempfile
from urllib.parse import urlsplit
from story import BOOK, preset, check
from render import ROOT, generate
from render_jobs import JobStore, RenderCancelled, revision, summary
from art import draw, sk
import research, media, speech, cosmos, score, photos, project_package, pronunciation
import pypdf

dest = media.folder
store = JobStore(dest)
store.recover()
active = {}  # key -> {"job": dict, "cancel": threading.Event}
guard = threading.Lock()


def lessons():
    result = {"hole": cosmos.demo()}
    for key in BOOK:
        d = preset(key)
        for i, s in enumerate(d["scenes"]):
            s["shot"] = i
        result[key] = d
    for k in ["flight", "hole"]:
        result[k].update(
            movie=k, cuts=json.loads((ROOT / "demo" / (k + ".json")).read_text())
        )
    return result


def _update(key, **fields):
    entry = active.get(key)
    if entry:
        entry["job"].update(fields, updated=time.time())
        store.save(entry["job"])
        return entry["job"]
    job = store.load(key)
    if job:
        job.update(fields, updated=time.time())
        store.save(job)
    return job


def run(key, project):
    entry = active[key]
    job = entry["job"]
    last = [0.0]

    def report(p, msg):
        job["progress"] = p
        job["message"] = msg
        now = time.time()
        if now - last[0] >= 1:
            last[0] = now
            _update(key)

    try:
        _update(key, status="running", message="初始化本地引擎", error=None)
        cuts = generate(
            project,
            dest / (key + ".mp4"),
            report,
            cache=store.cache_dir(job["revision"]),
            revision=job["revision"],
            cancelled=entry["cancel"].is_set,
            on_fallback=job["fallbacks"].append if job["draftFallback"] else None,
            on_cues=lambda cues: job.update(cues=cues),
        )
        if entry["cancel"].is_set():
            raise RenderCancelled("渲染已取消")
        _update(
            key,
            status="done",
            progress=100,
            message="已生成",
            cuts=cuts,
            result=key + ".mp4",
            error=None,
        )
        store.prune_cache(keep=5, protected=store.protected_revisions())
    except Exception as e:
        if entry["cancel"].is_set() or isinstance(e, RenderCancelled):
            _update(
                key,
                status="cancelled",
                message="渲染已取消，已完成片段已保留，可继续渲染",
                error=None,
            )
        else:
            _update(
                key,
                status="error",
                message="生成失败",
                error=str(e)[:180] or "生成失败，请检查配置和磁盘空间。",
            )
    finally:
        active.pop(key, None)
        guard.release()


def start_job(project, key=None, *, draft_fallback=False):
    """Start (or resume) a render. Caller must hold ``guard``."""
    key = key or uuid.uuid4().hex
    job = store.load(key) or {}
    job.update(
        id=key,
        status="running",
        progress=job.get("progress", 0) if key else 0,
        message="初始化本地引擎",
        topic=str(project.get("topic", ""))[:160],
        revision=revision(project),
        draftFallback=draft_fallback,
        fallbacks=[],
        cues=[],
        project=project,
        created=job.get("created") or time.time(),
        updated=time.time(),
        error=None,
    )
    if job["progress"] >= 100:
        job["progress"] = 0
    store.save(job)
    active[key] = {"job": job, "cancel": threading.Event()}
    threading.Thread(target=run, args=(key, project), daemon=True).start()
    return job


def get_pdf(data):
    pdf = pypdf.PdfReader(io.BytesIO(data))
    text = "\n".join(page.extract_text() or "" for page in pdf.pages[:25]).strip()
    if not text:
        raise ValueError("没有读取到文字。扫描件请先识别文字，再粘贴进来。")
    return text[:30000]


class Web(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):
        pass

    def allowed(self):
        host = "127.0.0.1:" + str(self.server.server_port)
        return (
            self.headers.get("Host") == host
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def send(self, body, mime="application/json", status=200):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, p, mime):
        size = p.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        with p.open("rb") as f:
            while True:
                block = f.read(512 * 1024)
                if not block:
                    break
                self.wfile.write(block)

    def media(self, p):
        size = p.stat().st_size
        rg = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        a, b = (
            (int(rg[1]), min(int(rg[2] or size - 1), size - 1)) if rg else (0, size - 1)
        )
        if a > b:
            return self.send_error(416)
        self.send_response(206 if rg else 200)
        self.send_header(
            "Content-Type",
            {".mp4": "video/mp4", ".m4a": "audio/mp4", ".srt": "application/x-subrip"}[
                p.suffix
            ],
        )
        self.send_header("Accept-Ranges", "bytes")
        if rg:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.send_header("Content-Length", str(b - a + 1))
        self.end_headers()
        with p.open("rb") as f:
            f.seek(a)
            while a <= b:
                block = f.read(min(b + 1 - a, 512 * 1024))
                if not block:
                    break
                self.wfile.write(block)
                a += len(block)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path = urlsplit(self.path).path
        try:
            files = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/lab.js": ("lab.js", "text/javascript"),
                "/style.css": ("style.css", "text/css"),
            }
            if re.fullmatch("/thumb/(hole|moon|flight|sky|sound|rain)\\.jpg", path):
                return self.send((ROOT / path[1:]).read_bytes(), "image/jpeg")
            if path in files:
                n, m = files[path]
                return self.send((ROOT / n).read_bytes(), m)
            if path == "/init":
                return self.send(
                    dict(
                        lessons=lessons(),
                        moods=score.MOODS,
                        version="2.1",
                        featured=json.loads((dest / "featured.json").read_text())
                        if (dest / "featured.json").is_file()
                        else None,
                        status={**research.status(), "image": media.image_status(), "doubao": speech.doubao_status()},
                        images=media.image_status()["configured"],
                    )
                )
            if path == "/status":
                return self.send({**research.status(), "image": media.image_status(), "doubao": speech.doubao_status()})
            if path == "/pronunciation":
                return self.send({"entries": pronunciation.load()})
            if path == "/jobs":
                return self.send(
                    {"jobs": [summary(j) for j in store.list()]}
                )
            if path.startswith("/job/"):
                key = path[5:]
                entry = active.get(key)
                job = entry["job"] if entry else store.load(key)
                if not job:
                    return self.send({"error": "没有找到这个渲染任务。"})
                return self.send(job if job["status"] == "done" else summary(job))
            if re.fullmatch(r"/media/(hole|flight|[0-9a-f]{32})\.(mp4|srt|m4a)", path):
                p = (
                    ROOT / "demo"
                    if path.startswith(("/media/flight.", "/media/hole."))
                    else dest
                ) / path[7:]
                if p.exists():
                    return self.media(p)
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        if not self.allowed() or self.headers.get("X-Lab") != "1":
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if self.path == "/asset":
                if not 0 < n <= 50000000:
                    raise ValueError("请选择 50 MB 内的文件。")
                raw = self.rfile.read(n)
                if raw[:4] == b"\x1aE\xdf\xa3" or raw[4:8] == b"ftyp":
                    return self.send(dict(id=media.video(raw)))
                return self.send(dict(id=media.asset(raw)))
            if self.path == "/package/import":
                if not 0 < n <= project_package.MAX_PACKAGE:
                    raise ValueError("项目包不能超过 512 MB。")
                fd, name = tempfile.mkstemp(dir=dest, suffix=".yingzhi")
                try:
                    left = n
                    with os.fdopen(fd, "wb") as f:
                        while left:
                            block = self.rfile.read(min(left, 512 * 1024))
                            if not block:
                                raise ValueError("项目包上传中断，请重试。")
                            f.write(block)
                            left -= len(block)
                    result = project_package.import_package(name, dest)
                    carried = result.pop("pronunciation", [])
                    result["pronunciation_added"] = (
                        pronunciation.merge(carried) if carried else 0
                    )
                    return self.send(result)
                finally:
                    os.unlink(name)
            if not 0 < n <= 12000000:
                raise ValueError("文件不能超过 12 MB。")
            body = self.rfile.read(n)
            if self.path == "/pdf":
                try:
                    return self.send({"text": get_pdf(body)})
                except Exception:
                    raise ValueError(
                        "PDF 无法提取文字，请使用未加密的文字版 PDF 或粘贴原文。"
                    )
            data = json.loads(body)
            if self.path == "/connect":
                return self.send({**research.connect(data), "image": media.image_status(), "doubao": speech.doubao_status()})
            if self.path == "/budget":
                return self.send(
                    {**research.set_budget(data), "image": media.image_status(), "doubao": speech.doubao_status()}
                )
            if self.path == "/image-config":
                media.configure_image(data)
                return self.send({**research.status(), "image": media.image_status(), "doubao": speech.doubao_status()})
            if self.path == "/doubao-config":
                speech.configure_doubao(data)
                return self.send({**research.status(), "image": media.image_status(), "doubao": speech.doubao_status()})
            if self.path == "/pronunciation":
                return self.send(
                    {"entries": pronunciation.save(data.get("entries", []))}
                )
            if self.path == "/pronunciation/reset":
                return self.send({"entries": pronunciation.reset()})
            if self.path == "/plan":
                return self.send(research.source_plan(data))
            if self.path == "/assist":
                return self.send(research.assist(data))
            if self.path == "/commons":
                return self.send(dict(clips=media.commons(data["query"][:80])))
            if self.path == "/useClip":
                return self.send(dict(id=media.import_clip(data["src"])))
            if self.path == "/illustrate":
                return self.send(dict(id=media.illustrate(data["prompt"])))
            job_action = re.fullmatch(r"/job/([0-9a-f]{32})/(cancel|resume)", self.path)
            if job_action:
                key, action = job_action.groups()
                entry = active.get(key)
                job = entry["job"] if entry else store.load(key)
                if not job:
                    raise ValueError("没有找到这个渲染任务。")
                if action == "cancel":
                    if entry:
                        entry["cancel"].set()
                        _update(key, message="正在取消渲染…")
                    elif job["status"] in ("running", "interrupted"):
                        job = _update(
                            key,
                            status="cancelled",
                            message="渲染已取消，已完成片段已保留，可继续渲染",
                            error=None,
                        )
                    return self.send(summary(job))
                # resume
                if job["status"] == "done":
                    return self.send({**summary(job), "project": job.get("project")})
                if entry:
                    raise ValueError("这个任务正在渲染中。")
                if not job.get("project"):
                    raise ValueError("任务记录缺少项目内容，无法继续，请重新生成。")
                if not guard.acquire(blocking=False):
                    raise ValueError(
                        "已有任务在渲染中，请等它完成或先取消它，再继续这个任务。"
                    )
                try:
                    project = check(job["project"])
                except Exception:
                    guard.release()
                    raise
                job = start_job(project, key=key, draft_fallback=job.get("draftFallback") is True)
                return self.send({**summary(job), "project": project})
            if self.path == "/listen":
                if data.get("speed", 1) not in (0.85, 1, 1.15):
                    raise ValueError("语速超出范围。")
                samples, _ = speech.sentence(
                    data["speaker"],
                    data["text"][:400 if data["speaker"] == "english" else 220],
                    data.get("speed", 1),
                    data.get("recording"),
                )
                return self.send(speech.raw_wav(samples), "audio/wav")
            d = check(data["project"])
            if d.get("theme", "深海蓝") not in ("深海蓝", "松石绿", "星云紫"):
                raise ValueError("未知主题色。")
            if self.path == "/package/export":
                include_tts = data.get("include_tts") is True
                fd, name = tempfile.mkstemp(dir=dest, suffix=".yingzhi")
                os.close(fd)
                try:
                    project_package.export_package(
                        d,
                        dest,
                        name,
                        include_tts=include_tts,
                        tts_files=speech.cache_files(d) if include_tts else (),
                        pronunciation=pronunciation.load(),
                    )
                    return self.send_file(
                        dest / os.path.basename(name), "application/zip"
                    )
                finally:
                    os.unlink(name)
            if self.path == "/photos":
                j = data.get("index")
                if j is not None and (type(j) != int or not 0 <= j < len(d["scenes"])):
                    raise ValueError("请选择有效镜头。")
                return self.send(
                    dict(
                        photos=photos.assign(
                            d,
                            j,
                            data.get("keyword", "")[:64],
                            data.get("online") is True,
                        )
                    )
                )
            if self.path == "/cues":
                return self.send(
                    dict(
                        cues=[
                            score.mood(s, i, len(d["scenes"]))
                            for i, s in enumerate(d["scenes"])
                        ]
                    )
                )
            if self.path == "/score":
                j = int(data["index"])
                m = score.mood(d["scenes"][j], j, len(d["scenes"]))
                a = score.phrase(
                    m,
                    round(
                        min(
                            14,
                            max(
                                3, len(d["scenes"][j]["text"]) / 4.4 / d.get("speed", 1)
                            ),
                        )
                        * score.SR
                    ),
                    j,
                    j == len(d["scenes"]) - 1,
                    total=len(d["scenes"]),
                )
                return self.send(
                    speech.raw_wav(a * float(d.get("musicLevel", 100)) / 50),
                    "audio/wav",
                )
            if self.path in ("/still", "/cover"):
                i = int(data.get("index", 0))
                cover = self.path == "/cover"
                if data.get("rawPhoto") and d["scenes"][i].get("photos"):
                    photo = photos.load(d["scenes"][i]["photos"][0]["id"])
                    width = min(photo.width(), 1920 if data.get("large") else 320)
                    im = photo.resize(
                        width,
                        round(width * photo.height() / photo.width()),
                        sk.SamplingOptions(sk.FilterMode.kLinear),
                    )
                    return self.send(bytes(im.encodeToData(sk.kJPEG, 93)), "image/jpeg")
                im = draw(
                    d,
                    i,
                    0.15 if d["scenes"][i].get("photos") or cover else 0.54,
                    1920 if cover or data.get("large") else 480,
                    cover=cover,
                    caption=(
                        d["scenes"][i]["phrases"][0][1]
                        if d.get("speaker") == "original"
                        and d["scenes"][i].get("phrases")
                        and d.get("ratio", "16:9") == "16:9"
                        else None
                    ),
                    media=media.frame(d["scenes"][i].get("asset"), 1),
                )
                return self.send(bytes(im.encodeToData(sk.kJPEG, 95)), "image/jpeg")
            if self.path == "/render":
                if not guard.acquire(blocking=False):
                    raise ValueError(
                        "已有任务在渲染中，请等它完成或先取消它，再开始新的渲染。"
                    )
                try:
                    job = start_job(d, draft_fallback=data.get("draftFallback") is True)
                except Exception:
                    guard.release()
                    raise
                return self.send({"id": job["id"], "revision": job["revision"]})
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            return self.send(
                {
                    "error": str(e)[:200]
                    if isinstance(e, ValueError)
                    else "处理失败，请检查网络、文件或项目格式。"
                },
                status=400,
            )


if __name__ == "__main__":
    for port in range(8643, 8663):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", port), Web)
            break
        except OSError:
            pass
    else:
        raise RuntimeError("无法启动本地服务器。请检查端口或网络权限。")
    url = "http://127.0.0.1:" + str(port)
    print(
        "映知 · Cinetic Lab  " + url + "\n请保持此窗口打开。按 Control+C 可退出。",
        flush=True,
    )
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
