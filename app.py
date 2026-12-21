"""Local-only Cinetic Lab server."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os, json, sys, threading, webbrowser, re, io, uuid
from urllib.parse import urlsplit
from story import BOOK, preset, check
from render import ROOT, generate
from art import draw, sk
import research, media, speech, cosmos
import pypdf

jobs = {}
guard = threading.Lock()
dest = media.folder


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


def run(key, project):
    def report(p, msg):
        jobs[key] = {"progress": p, "message": msg}

    try:
        cuts = generate(project, dest / (key + ".mp4"), report)
        jobs[key] = {"progress": 100, "message": "已生成", "cuts": cuts}
    except Exception as e:
        pass
        jobs[key] = {"error": str(e)[:180] or "生成失败，请检查配置和磁盘空间。"}
    finally:
        guard.release()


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
                        status=research.status(),
                        images=bool(
                            os.getenv("YINGZHI_IMAGE_URL")
                            and os.getenv("YINGZHI_IMAGE_KEY")
                        ),
                    )
                )
            if path == "/status":
                return self.send(research.status())
            if path.startswith("/job/"):
                return self.send(jobs.get(path[5:], {"error": "任务已过期"}))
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
                return self.send(research.connect(data))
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
            if self.path == "/listen":
                if data.get("speed", 1) not in (0.85, 1, 1.15):
                    raise ValueError("语速超出范围。")
                samples, _ = speech.sentence(
                    data["speaker"], data["text"][:220], data.get("speed", 1)
                )
                return self.send(speech.raw_wav(samples), "audio/wav")
            d = check(data["project"])
            if d.get("theme", "深海蓝") not in ("深海蓝", "松石绿", "星云紫"):
                raise ValueError("未知主题色。")
            if self.path in ("/still", "/cover"):
                i = int(data.get("index", 0))
                cover = self.path == "/cover"
                im = draw(
                    d,
                    i,
                    0.54,
                    1280 if cover else (960 if data.get("large") else 384),
                    cover=cover,
                    media=media.frame(d["scenes"][i].get("asset"), 1),
                )
                return self.send(bytes(im.encodeToData(sk.kJPEG, 92)), "image/jpeg")
            if self.path == "/render":
                if not guard.acquire(blocking=False):
                    raise ValueError("已有任务在渲染，完成后再试。")
                key = uuid.uuid4().hex
                jobs[key] = {"progress": 0, "message": "初始化本地引擎"}
                threading.Thread(target=run, args=(key, d), daemon=True).start()
                return self.send({"id": key})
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
