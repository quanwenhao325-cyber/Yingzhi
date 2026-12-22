from pathlib import Path
import skia as sk
import re, uuid, subprocess
import imageio_ffmpeg as ff
from functools import lru_cache

folder = Path(__file__).resolve().parent / ".library"
folder.mkdir(mode=0o700, exist_ok=True)


def asset(raw):
    # Only ingest a local, self-contained raster image. Keep decoded size bounded.
    codec = sk.Codec.MakeFromData(raw)
    if not codec or codec.dimensions().width() * codec.dimensions().height() > 20000000:
        raise ValueError("请选择 2000 万像素以内的 JPG / PNG 图片。")
    im = sk.Image.MakeFromEncoded(raw)
    if not im:
        raise ValueError("无法解码图片。")
    name = uuid.uuid4().hex
    im.save(str(folder / (name + ".jpg")), sk.kJPEG, 92)
    return name


@lru_cache(maxsize=4)
def get(name):
    if not name:
        return None
    if not re.fullmatch("[0-9a-f]{32}", name):
        raise ValueError("图片编号无效。")
    path = folder / (name + ".jpg")
    if not path.exists():
        raise ValueError("本机没有对应的素材，请重新选择或移除。")
    return sk.Image.open(str(path))


import httpx, tempfile, os, base64

HEADERS = {"User-Agent": "YingzhiScience/2.0 (personal study; local desktop client)"}


def commons(keyword):
    try:
        r = httpx.get(
            "https://commons.wikimedia.org/w/api.php",
            params=dict(
                action="query",
                generator="search",
                gsrsearch=keyword + " filetype:video",
                gsrnamespace=6,
                gsrlimit=16,
                prop="videoinfo",
                viprop="url|derivatives|extmetadata",
                viurlwidth=360,
                format="json",
            ),
            headers=HEADERS,
            timeout=16,
        )
        rows = r.json().get("query", {}).get("pages", {}).values()
    except Exception:
        raise ValueError("暂时无法连接 Wikimedia Commons。") from None
    out = []
    for row in sorted(rows, key=lambda x: x.get("index", 0)):
        v = (row.get("videoinfo") or [{}])[0]
        license = v.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
        if license not in ("CC0", "Public domain", "PDM"):
            continue
        files = [
            n
            for n in v.get("derivatives", [])
            if n.get("src", "").startswith("https://upload.wikimedia.org/")
            and n["src"].endswith(".webm")
            and 320 <= n.get("height", 0) <= 720
        ]
        if not files:
            continue
        out.append(
            dict(
                title=row["title"][5:][:130],
                url=v["descriptionurl"],
                license=license,
                src=min(files, key=lambda x: abs(x["height"] - 480))["src"],
            )
        )
    return out[:6]


def import_clip(src):
    if not re.fullmatch(
        r"https://upload\.wikimedia\.org/wikipedia/commons/[^?#]+\.webm", src
    ):
        raise ValueError("视频来源无效。")
    data = bytearray()
    with httpx.stream("GET", src, headers=HEADERS, timeout=28) as r:
        if r.status_code != 200:
            raise ValueError("暂时无法下载，请换一个素材。")
        for block in r.iter_bytes():
            data.extend(block)
            if len(data) > 35_000_000:
                raise ValueError("片段大于 35 MB，请另选一段。")
    return video(data)


def video(raw):
    fmt = (
        "matroska"
        if raw.startswith(b"\x1aE\xdf\xa3")
        else "mov"
        if raw[4:8] == b"ftyp"
        else ""
    )
    if not fmt:
        raise ValueError("仅支持 MP4、MOV 或 WebM。")
    k = uuid.uuid4().hex
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        src = tmp / "video"
        src.write_bytes(raw)
        cmd = [
            ff.get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-threads",
            "2",
            "-protocol_whitelist",
            "file",
            "-f",
            fmt,
            "-i",
            str(src),
            "-t",
            "123",  # 110 s narration + 12 s hold + lead-in, tail and rounding
            "-an",
            "-vf",
            "fps=24,scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease",
            "-q:v",
            "3",
            str(tmp / "%03d.jpg"),
        ]
        subprocess.run(cmd, check=True, timeout=70)
        src.unlink()
        if not (tmp / "001.jpg").exists():
            raise ValueError("没有可用画面。")
        tmp.rename(folder / k)
    return k


@lru_cache(maxsize=32)
def clipsize(name):
    return len(list((folder / name).glob("*.jpg")))


def frame(name, t):
    if not name:
        return None
    if not re.fullmatch("[0-9a-f]{32}", name):
        raise ValueError("素材编号无效")
    if (folder / name).is_dir():
        count = clipsize(name)
        if not count:
            raise ValueError("素材中没有可用视频帧。")
        # Frame directories contain pictures only. Never wrap a short take.
        number = min(count, 1 + int(max(0, t) * 24 + 1e-7))
        return sk.Image.open(str(folder / name / f"{number:03d}.jpg"))
    return get(name)


def illustrate(prompt):
    # Optional explicitly configured OpenAI Images-compatible server, not DeepSeek.
    key = os.getenv("YINGZHI_IMAGE_KEY")
    endpoint = os.getenv("YINGZHI_IMAGE_URL", "")
    if not key or not endpoint.startswith("https://"):
        raise ValueError("未配置图像服务。请使用本地插图，或在运行环境配置图像接口。")
    try:
        resp = httpx.post(
            endpoint,
            headers={"Authorization": "Bearer " + key},
            json=dict(
                model=os.getenv("YINGZHI_IMAGE_MODEL", "gpt-image-1"),
                prompt="Create an original, accurate science illustration without text or logos. "
                + prompt[:600],
                size="1536x1024",
                n=1,
            ),
            timeout=180,
        )
        resp.raise_for_status()
        return asset(base64.b64decode(resp.json()["data"][0]["b64_json"]))
    except Exception:
        raise ValueError("图像生成失败，请检查图像服务配置和余额。") from None
