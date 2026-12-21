"""Local-only Cinetic Lab server."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os, json, sys, threading, webbrowser, tempfile, re, io, uuid, traceback
from urllib.parse import urlsplit
from pathlib import Path
from story import BOOK, preset, plan, check
from render import ROOT, generate
from visual import draw, sk
import pypdf

jobs = {}
guard = threading.Lock()
temp = tempfile.TemporaryDirectory(prefix="cinetic-lab-")
dest = Path(temp.name)


def run(key, project):
    def report(p, msg):
        jobs[key] = {"progress": p, "message": msg}

    try:
        cuts = generate(project, dest / (key + ".mp4"), report)
        jobs[key] = {"progress": 100, "message": "已生成", "cuts": cuts}
    except Exception as e:
        traceback.print_exc()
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
            "video/mp4" if p.suffix == ".mp4" else "application/x-subrip",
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
            if path in files:
                n, m = files[path]
                return self.send((ROOT / n).read_bytes(), m)
            if path == "/init":
                demo = ROOT / "demo/flight.json"
                return self.send(
                    dict(
                        topics={k: v[0] for k, v in BOOK.items()},
                        sample=preset("flight"),
                        ai=bool(os.getenv("CINETIC_API_KEY")),
                        cuts=json.loads(demo.read_text()) if demo.exists() else [],
                    )
                )
            if path.startswith("/job/"):
                return self.send(jobs.get(path[5:], {"error": "任务已过期"}))
            if re.fullmatch(r"/media/(flight|[0-9a-f]{32})\.(mp4|srt)", path):
                p = (
                    ROOT / "demo" if path.startswith("/media/flight.") else dest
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
            if self.path == "/plan":
                return self.send(
                    plan(data["topic"], data.get("note", ""), data.get("ai", False))
                )
            d = check(data["project"])
            if d.get("theme", "深海蓝") not in ("深海蓝", "松石绿", "星云紫"):
                raise ValueError("未知主题色。")
            if self.path == "/still":
                im = draw(
                    d, int(data["index"]), 0.63, 960 if data.get("large") else 320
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
            return self.send({"error": str(e)[:200]}, status=400)


if __name__ == "__main__":
    for port in range(8642, 8662):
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
