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


import httpx, tempfile, os, base64, hashlib, json, threading

import research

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
            "15",
            "-an",
            "-vf",
            "fps=24,scale=1920:1080:force_original_aspect_ratio=decrease",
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
        return sk.Image.open(
            str(folder / name / f"{1 + int(t * 24) % clipsize(name):03d}.jpg")
        )
    return get(name)


# ---- AI 插画（生图）----
# 两种配置方式，界面配置优先，环境变量兼容旧用法：
# 1. 「模型设置 → AI 插画（生图）」里选服务商并填 Key，只存本地服务
#    内存，不落盘、不回显，断开或退出服务即清除（与 DeepSeek 相同）。
# 2. 环境变量 YINGZHI_IMAGE_URL / YINGZHI_IMAGE_KEY / YINGZHI_IMAGE_MODEL，
#    模型名含 seedream 或端点为火山方舟时自动按 Seedream 预设发请求。
# 单价 YINGZHI_IMAGE_PRICE_YUAN 可调，默认约 ¥0.13/张只是估算，
# 实际以服务商账单为准；费用计入与 DeepSeek 相同的本次运行预算上限。

SEEDREAM_ENDPOINT = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
SEEDREAM_MODEL = "doubao-seedream-5-5-261028"
# 2048x1152 是精确 16:9，总像素 2359296，在官方 921600–4624220 范围内。
# 用像素值而不用 1.5K 档位：档位要靠提示词描述宽高比、结果比例不确定，
# 像素值能保证横版构图与字幕安全区位置稳定。
SEEDREAM_SIZE = "2048x1152"
DEFAULT_IMAGE_PRICE_YUAN = 0.13  # 估算值，以火山方舟账单为准
_MAX_IMAGE_BYTES = 20_000_000

_image_config = None  # 界面配置（仅内存）：provider/key/model/endpoint/price
_image_locks = [threading.Lock() for _ in range(64)]


def _env_price():
    try:
        return min(100.0, max(0.0, float(os.getenv("YINGZHI_IMAGE_PRICE_YUAN", ""))))
    except ValueError:
        return DEFAULT_IMAGE_PRICE_YUAN


def _is_seedream(model, endpoint):
    return "seedream" in (model or "").lower() or "volces.com" in (endpoint or "")


def _resolve_image_config():
    """当前生效的生图配置；未配置返回 None。密钥不离开本进程。"""
    if _image_config:
        return dict(_image_config)
    key = os.getenv("YINGZHI_IMAGE_KEY", "").strip()
    endpoint = os.getenv("YINGZHI_IMAGE_URL", "").strip()
    model = os.getenv("YINGZHI_IMAGE_MODEL", "").strip()
    if not key or not endpoint.startswith("https://"):
        return None
    seedream = _is_seedream(model, endpoint)
    return dict(
        provider="seedream" if seedream else "custom",
        key=key,
        endpoint=endpoint,
        model=model or (SEEDREAM_MODEL if seedream else "gpt-image-1"),
        price=_env_price(),
        source="env",
    )


def image_status():
    """给设置界面看的生图状态，绝不包含密钥。"""
    cfg = _resolve_image_config()
    if not cfg:
        return dict(
            configured=False,
            provider="none",
            model=SEEDREAM_MODEL,
            price_yuan=_env_price(),
            source="",
        )
    return dict(
        configured=True,
        provider=cfg["provider"],
        model=cfg["model"],
        price_yuan=cfg["price"],
        source=cfg.get("source", "ui"),
    )


def configure_image(data):
    """保存界面生图设置到内存。Key 留空表示沿用同服务商已保存的 Key。"""
    global _image_config
    provider = data.get("provider", "none")
    if provider == "none" or data.get("clear"):
        _image_config = None
        return image_status()
    if provider not in ("seedream", "custom"):
        raise ValueError("生图服务商不受支持。")
    price = data.get("price_yuan", DEFAULT_IMAGE_PRICE_YUAN)
    if isinstance(price, bool) or not isinstance(price, (int, float)):
        raise ValueError("生图单价需填写数字，单位为元/张。")
    if not 0 <= price <= 100:
        raise ValueError("生图单价需在 0 到 100 元/张之间。")
    model = str(data.get("model", "")).strip()[:120]
    endpoint = SEEDREAM_ENDPOINT
    if provider == "custom":
        endpoint = str(data.get("endpoint", "")).strip()
        if not endpoint.startswith("https://"):
            raise ValueError("自定义生图端点需填写完整的 HTTPS 地址。")
        model = model or "gpt-image-1"
    else:
        model = model or SEEDREAM_MODEL
    key = str(data.get("key", "")).strip()
    if not key:
        # 沿用已保存的同服务商密钥（界面不回显，改模型/单价不必重填）；
        # 换服务商时不串用旧密钥，环境变量同服务商时也可沿用。
        current = _resolve_image_config()
        if current and current["provider"] == provider and current["endpoint"] == endpoint:
            key = current["key"]
    if not re.fullmatch("[!-~]{8,512}", key):
        raise ValueError("请输入有效的生图 API Key（仅保留在本地服务内存）。")
    _image_config = dict(
        provider=provider,
        key=key,
        endpoint=endpoint,
        model=model,
        price=round(float(price), 4),
        source="ui",
    )
    return image_status()


def _seedream_payload(cfg, prompt):
    # 官方建议中文提示词 ≤300 字：约束语固定占位，正文截断补齐。
    guard = (
        "16:9 横版科普插画，主体清晰居中，底部留字幕安全区，"
        "画面无文字、无字母、无数字、无 logo、无水印字样。"
        "只画一个主体现象，不重复堆叠同一自然现象或同类物体"
        "（如只画一道彩虹、一个太阳），数量与科学事实一致。内容："
    )
    text = guard + " ".join(str(prompt).split())[: 300 - len(guard)]
    # watermark 保持官方默认 true（右下角「AI 生成」合规标识），
    # 只有环境变量显式关闭才关，界面不提供关闭开关。
    watermark = os.getenv("YINGZHI_IMAGE_WATERMARK", "").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )
    return dict(
        model=cfg["model"],
        prompt=text,
        size=SEEDREAM_SIZE,
        response_format="b64_json",  # 避开 url 形式 24 小时过期
        output_format="jpeg",
        watermark=watermark,
    )


def _image_payload(cfg, prompt):
    if cfg["provider"] == "seedream" or _is_seedream(cfg["model"], cfg["endpoint"]):
        return _seedream_payload(cfg, prompt)
    # 通用 OpenAI 兼容路径保持原行为。
    return dict(
        model=cfg["model"],
        prompt="Create an original, accurate science illustration without text or logos. "
        + str(prompt)[:600],
        size="1536x1024",
        n=1,
    )


def _download_image(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("图像服务返回的下载地址不是 HTTPS，已拒绝下载。")
    data = bytearray()
    try:
        with httpx.stream("GET", url, headers=HEADERS, timeout=60) as r:
            if r.status_code != 200:
                raise ValueError("生成图片下载失败，请重试（本次生成可能已计费）。")
            for block in r.iter_bytes():
                data.extend(block)
                if len(data) > _MAX_IMAGE_BYTES:
                    raise ValueError("生成图片超过 20 MB，已拒绝保存。")
    except ValueError:
        raise
    except Exception:
        raise ValueError("生成图片下载失败，请检查网络后重试。") from None
    return bytes(data)


def _response_image_bytes(data):
    """解析 data[0] 的 b64_json 或 url；错误信息不带原始响应。"""
    try:
        item = data["data"][0]
    except Exception:
        raise ValueError("图像服务没有返回图片，请检查模型与账号权限。") from None
    if not isinstance(item, dict):
        raise ValueError("图像服务返回格式异常，请检查模型与账号权限。")
    if item.get("b64_json"):
        encoded = item["b64_json"]
        if not isinstance(encoded, str) or len(encoded) > _MAX_IMAGE_BYTES * 4 // 3 + 4:
            raise ValueError("生成图片超过 20 MB，已拒绝保存。")
        try:
            return base64.b64decode(encoded, validate=True)
        except Exception:
            raise ValueError("图像服务返回的图片数据损坏，请重试。") from None
    if item.get("url"):
        return _download_image(item["url"])
    raise ValueError("图像服务没有返回图片，请检查模型与账号权限。")


def _cache_path(payload):
    identity = json.dumps(
        ["image-v1", payload], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return folder / "illustrations" / (digest + ".json")


def _cached_asset(payload):
    try:
        name = json.loads(_cache_path(payload).read_text())["id"]
    except Exception:
        return None
    if isinstance(name, str) and re.fullmatch("[0-9a-f]{32}", name):
        if (folder / (name + ".jpg")).exists():
            return name
    return None


def _remember_asset(payload, name):
    path = _cache_path(payload)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"id": name}))
        tmp.replace(path)
    except OSError:
        pass  # 缓存写失败不影响本次图片，重启后可能重新付费生成。


def illustrate(prompt):
    cfg = _resolve_image_config()
    if not cfg:
        raise ValueError(
            "未配置图像服务。请到「模型设置 → AI 插画（生图）」选择服务商并填入 API Key，"
            "或直接导入已有插画。"
        )
    payload = _image_payload(cfg, prompt)
    # 相同模型+尺寸+最终提示词命中本地缓存时直接复用，不发请求、不付费。
    digest = _cache_path(payload).stem
    with _image_locks[int(digest[:2], 16) % len(_image_locks)]:
        cached = _cached_asset(payload)
        if cached:
            return cached
        # 调用前按本次运行预算上限预检（与 DeepSeek 同一预算池），
        # 超限直接拒绝、零请求发出。
        estimate = research.reserve_external(cfg["price"], "生图")
        try:
            resp = httpx.post(
                cfg["endpoint"],
                headers={"Authorization": "Bearer " + cfg["key"]},
                json=payload,
                timeout=180,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            research.release_external(estimate)
            code = e.response.status_code
            raise ValueError(
                {
                    401: "生图密钥校验失败，请在「模型设置 → AI 插画（生图）」检查 API Key。",
                    403: "生图账号无此模型权限，请先在服务商控制台开通该模型。",
                    402: "生图账号余额不足，请充值后重试。",
                    429: "生图请求较多或额度受限，请稍后再试。",
                }.get(code, f"图像服务返回 {code}，请检查模型、端点与账号权限。")
            ) from None
        except Exception:
            research.release_external(estimate)
            raise ValueError("未能连接图像服务，请检查网络与端点后重试。") from None
        # 生成请求已被受理并返回，按单价结算；之后下载/解码失败也已产生费用。
        research.settle_external(estimate, "images")
        name = asset(_response_image_bytes(data))
        _remember_asset(payload, name)
        return name
