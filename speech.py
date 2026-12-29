import asyncio, edge_tts, io, wave, subprocess, re, math, os, ssl, time
import base64, json, uuid
import httpx
import imageio_ffmpeg
import numpy as np
from functools import lru_cache
import research, score, media, speech_cache, pronunciation
import cue_timeline

SR = 44100
# Bump when synthesis style changes so stale takes are not reused as if new.
STYLE = "natural3"
ONLINE = {
    # -6% measured draggy (~3.7 chars/s with long dead air); -3% keeps the
    # unhurried narration feel without the monotone drag.
    "warm": ("zh-CN-XiaoxiaoNeural", -3),
    "bright": ("zh-CN-XiaoyiNeural", -3),
    "young": ("zh-CN-YunxiNeural", -4),
    "calm": ("zh-CN-YunyangNeural", -8),
    # Yunjian is the punchy sports/novel voice: good for hooks and
    # high-energy topics where Xiaoxiao reads too gentle.
    "bold": ("zh-CN-YunjianNeural", -2),
    "english": ("en-US-JennyNeural", -5),
}

# ---- 豆包语音合成（火山引擎语音技术，付费）----
# 官方 V3 HTTP Chunked 单向流式接口；新版控制台单 API Key 鉴权
# （X-Api-Key），与火山方舟生图是同一火山账号下的另一项服务，
# 需在控制台开通「豆包语音 / 语音合成大模型 2.0」后单独获取
# API Key（旧版控制台的 AppID + Access Token 双头鉴权不再接入）。
# 密钥只存本地服务内存、不落盘、不回显，与生图/DeepSeek 相同；
# 也可用环境变量 YINGZHI_DOUBAO_TTS_KEY 预先配置。
# 费用按计费字符估算（汉字计 2、其余计 1，官方口径），默认
# ¥3/万计费字符只是估算，实际以火山引擎账单为准；计入与
# DeepSeek/Seedream 相同的本次运行预算上限，超限不发请求。
# 同文同音色同语速命中本地配音缓存，不重复付费；未配置或
# 正式合成遇错停止，草稿仅在明确同意后可用晓晓替代。
DOUBAO = {
    "doubao": "zh_female_vv_uranus_bigtts",  # Vivi 2.0，自然女声
    "doubao-male": "zh_male_m191_uranus_bigtts",  # 云舟 2.0，自然男声
}
DOUBAO_ENDPOINT = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
DOUBAO_RESOURCE = "seed-tts-2.0"
DOUBAO_DEFAULT_PRICE_PER_10K = 3.0  # 元/万计费字符，估算值
_doubao_config = None  # 界面配置（仅内存）：key/price_per_10k


def _doubao_env_price():
    try:
        return min(
            1000.0,
            max(0.0, float(os.getenv("YINGZHI_DOUBAO_TTS_PRICE_YUAN_PER_10K", ""))),
        )
    except ValueError:
        return DOUBAO_DEFAULT_PRICE_PER_10K


def _resolve_doubao_config():
    if _doubao_config:
        return dict(_doubao_config)
    key = os.getenv("YINGZHI_DOUBAO_TTS_KEY", "").strip()
    if not key:
        return None
    return dict(key=key, price_per_10k=_doubao_env_price(), source="env")


def doubao_status():
    """给设置界面看的豆包语音状态，绝不包含密钥。"""
    cfg = _resolve_doubao_config()
    if not cfg:
        return dict(
            configured=False,
            price_yuan_per_10k=_doubao_env_price(),
            source="",
        )
    return dict(
        configured=True,
        price_yuan_per_10k=cfg["price_per_10k"],
        source=cfg.get("source", "ui"),
    )


def configure_doubao(data):
    """保存界面豆包语音设置到内存。Key 留空沿用已保存的 Key。"""
    global _doubao_config
    if data.get("clear"):
        _doubao_config = None
        return doubao_status()
    price = data.get("price_yuan_per_10k", DOUBAO_DEFAULT_PRICE_PER_10K)
    if isinstance(price, bool) or not isinstance(price, (int, float)):
        raise ValueError("豆包语音单价需填写数字，单位为元/万计费字符。")
    if not 0 <= price <= 1000:
        raise ValueError("豆包语音单价需在 0 到 1000 元/万计费字符之间。")
    key = str(data.get("key", "")).strip()
    if not key:
        current = _resolve_doubao_config()
        if current:
            key = current["key"]
    if not re.fullmatch("[!-~]{8,512}", key):
        raise ValueError("请输入有效的豆包语音 API Key（仅保留在本地服务内存）。")
    _doubao_config = dict(
        key=key, price_per_10k=round(float(price), 4), source="ui"
    )
    return doubao_status()


def doubao_billing_chars(text):
    """官方计费字符口径：汉字计 2，其余（字母/标点/空格）计 1。"""
    return sum(2 if "一" <= x <= "鿿" else 1 for x in text)


def _doubao_instruction(text):
    """情感指令（context_texts，官方称该字段文本不参与计费）。"""
    stripped = text.rstrip()
    if stripped.endswith(("？", "?")):
        return "用好奇、带一点悬念的语气说，句尾自然上扬，不要播音腔。"
    if stripped.endswith(("！", "!")):
        return "用惊喜、有活力的语气说，重点词加重，不要喊。"
    if re.search(r"\d", text):
        return "用清晰讲解的语气说，数字读慢一点、读准，不要播音腔。"
    return "用自然亲切的科普讲解语气说，像跟朋友聊天，不要播音腔。"


def _doubao_payload(voice, text, speed):
    return {
        "user": {"uid": "yingzhi"},
        "req_params": {
            "text": text,
            "speaker": DOUBAO[voice],
            "audio_params": {
                "format": "mp3",
                "sample_rate": 24000,
                # speech_rate: -50=0.5x, 0=1x, 100=2x（官方口径）。
                "speech_rate": round((speed - 1) * 100),
                # TTS 2.0 字级时间戳走 enable_subtitle（原文打轴）。
                "enable_subtitle": True,
            },
            "additions": json.dumps(
                {
                    "context_texts": [_doubao_instruction(text)],
                    "explicit_language": "zh-cn",
                },
                ensure_ascii=False,
            ),
        },
    }


def _doubao_parse(body):
    """解析 HTTP Chunked 的 NDJSON 响应：拼 base64 音频 + 字级时间。

    返回 (mp3_bytes, marks, usage_chars)；marks 与 edge-tts 的
    WordBoundary 同形（offset 为 100ns 单位），字幕时序可直接复用。
    """
    audio = bytearray()
    marks = []
    usage_chars = None
    finished = False
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            raise ValueError("豆包语音返回格式异常，请稍后重试。") from None
        code = item.get("code")
        if code == 20000000:
            finished = True
            usage = item.get("usage") or {}
            if isinstance(usage.get("text_words"), int):
                usage_chars = usage["text_words"]
            continue
        if code not in (0, None):
            raise ValueError(
                {
                    45000000: "豆包语音音色未授权，请在火山引擎控制台开通语音合成大模型 2.0 并确认音色可用。",
                    40402003: "豆包语音文本过长，请拆分镜头后重试。",
                }.get(code, f"豆包语音返回错误 {code}，请检查开通状态与账号权限。")
            )
        if item.get("data"):
            try:
                audio.extend(base64.b64decode(item["data"], validate=True))
            except Exception:
                raise ValueError("豆包语音返回的音频数据损坏，请重试。") from None
        sentence = item.get("sentence") or {}
        for word in sentence.get("words") or []:
            if isinstance(word.get("startTime"), (int, float)) and word.get("word"):
                marks.append(
                    {
                        "offset": int(word["startTime"] * 1e7),
                        "text": word["word"],
                    }
                )
    if not finished or not audio:
        raise ValueError("豆包语音没有返回完整音频，请稍后重试。")
    return bytes(audio), marks, usage_chars


def _doubao_synthesize(voice, text, speed):
    cfg = _resolve_doubao_config()
    if not cfg:
        raise ValueError(
            "未配置豆包语音。请到「模型设置 → 豆包语音合成」填入 API Key，"
            "或切换其他音色。"
        )
    estimate = doubao_billing_chars(text) * cfg["price_per_10k"] / 10000
    # 与 DeepSeek/Seedream 同一预算池：超限直接拒绝、零请求发出。
    reserved = research.reserve_external(estimate, "豆包语音配音")
    try:
        resp = httpx.post(
            DOUBAO_ENDPOINT,
            headers={
                "Content-Type": "application/json",
                "X-Api-Key": cfg["key"],
                "X-Api-Resource-Id": DOUBAO_RESOURCE,
                "X-Api-Request-Id": str(uuid.uuid4()),
                "X-Control-Require-Usage-Tokens-Return": "*",
            },
            json=_doubao_payload(voice, text, speed),
            timeout=60,
        )
        resp.raise_for_status()
        body = resp.text
    except httpx.HTTPStatusError as e:
        research.release_external(reserved)
        code = e.response.status_code
        raise ValueError(
            {
                401: "豆包语音密钥校验失败，请在「模型设置 → 豆包语音合成」检查 API Key。",
                403: "豆包语音账号无此服务权限，请先在火山引擎控制台开通语音合成大模型 2.0。",
                402: "豆包语音账号余额不足，请充值后重试。",
                429: "豆包语音请求较多或额度受限，请稍后再试。",
            }.get(code, f"豆包语音返回 {code}，请检查开通状态与账号权限。")
        ) from None
    except Exception:
        research.release_external(reserved)
        raise ValueError("未能连接豆包语音，请检查网络后重试。") from None
    # 请求已被受理；解析失败也可能已计费，按估算结算不释放。
    try:
        raw, marks, usage_chars = _doubao_parse(body)
    except ValueError:
        research.settle_external(reserved, "doubao_tts_chars", doubao_billing_chars(text))
        raise
    research.settle_external(
        reserved,
        "doubao_tts_chars",
        usage_chars if usage_chars is not None else doubao_billing_chars(text),
    )
    return raw, marks


def expression(chunk):
    """Per-chunk (rate_delta_percent, pitch_delta_hz) for online voices.

    edge-tts only exposes global rate/pitch per request, but synthesis
    is already per breath group, so each group can carry its own small
    push: questions lift, exclamations brighten and hurry slightly,
    figure-bearing lines slow a touch so the number lands. Deltas stay
    small -- this is seasoning on a flat engine, not emotion control.
    """
    text = chunk.rstrip()
    rate = pitch = 0
    if text.endswith(("？", "?")):
        pitch += 4
    elif text.endswith(("！", "!")):
        pitch += 3
        rate += 2
    if re.search(r"\d", text):
        rate -= 2
    return rate, pitch


def voice_for(d, i):
    who = d.get("speaker", "local") if d.get("voice", True) else "mute"
    s = d["scenes"][i]
    if who == "duo":
        return (
            "warm"
            if s.get("role", "ask" if i % 2 == 0 else "answer") == "ask"
            else "young"
        )
    return who


_UNITS = [
    (r"km/h", "公里每小时"),
    (r"m/s", "米每秒"),
    (r"°C|℃", "摄氏度"),
    (r"°F|℉", "华氏度"),
    (r"km", "公里"),
    (r"cm", "厘米"),
    (r"mm", "毫米"),
    (r"kg", "公斤"),
    (r"mg", "毫克"),
    (r"m²", "平方米"),
    (r"m³", "立方米"),
]


def prepare(text):
    """Rewrite symbols TTS engines skip or misread into spoken Chinese.

    Synthesis only: subtitles and scripts keep the original wording, the
    same contract as the pronunciation dictionary.
    """
    for sign, spoken in ((">=", "大于等于"), ("<=", "小于等于"), ("≥", "大于等于"),
                         ("≤", "小于等于"), (">", "大于"), ("<", "小于")):
        text = text.replace(sign, spoken)
    text = re.sub(r"(?<=\d)\s*[-−]\s*(?=\d)", "减", text)
    text = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", "加", text)
    text = re.sub(r"[-−](?=\d)", "负", text)
    text = re.sub(r"[+＋](?=\d)", "正", text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"百分之\1", text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*‰", r"千分之\1", text)
    for pattern, spoken in _UNITS:
        text = re.sub(r"(?<=\d)\s*" + pattern + r"(?![a-zA-Z])", spoken, text)
    text = re.sub(r"(?<=\d)\s*[×x]\s*(?=\d)", "乘", text)
    text = re.sub(r"(?<=\d)\s*÷\s*(?=\d)", "除以", text)
    text = re.sub(r"(?<=\d)\s*[~～]\s*(?=\d)", "到", text)
    text = text.replace("≈", "约等于").replace("&", "和")
    text = re.sub(r"[*#`_]+", "", text)
    text = re.sub(r"([。！？；，、])\1+", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def synth_text(text):
    """Exact text fed to a Chinese synthesizer (and its cache key)."""
    return pronunciation.apply(prepare(text))


_PAUSES = {"。": 0.32, "！": 0.34, "？": 0.38, "；": 0.24, "…": 0.4,
           "，": 0.15, "、": 0.12, "：": 0.18}


def split_sentences(text):
    """Split narration into (chunk, pause_after_seconds) breath groups.

    One long synthesis reads as a monotone run-on; synthesizing per
    sentence restores sentence-final intonation (questions lift, full
    stops settle) and lets pauses follow punctuation instead of the
    engine's fixed guess.  Short scenes stay a single take.
    """
    if len(text) <= 36:
        return [(text, 0.0)]
    chunks = []
    for part in re.findall(r"[^。！？；…]+[。！？；…]*", text):
        while len(part) > 34:
            cut = max(
                (i + 1 for i, ch in enumerate(part[:34]) if ch in "，、：" and i > 10),
                default=0,
            )
            if not cut:
                break
            chunks.append(part[:cut])
            part = part[cut:]
        if part:
            chunks.append(part)
    merged = []
    for chunk in chunks:
        # Merge tiny comma fragments, but never swallow a short question
        # or exclamation into the next sentence: its intonation is the point.
        if (
            merged
            and len(re.sub(r"\W", "", chunk)) < 6
            and merged[-1][-1] in "，、："
        ):
            merged[-1] += chunk
        else:
            merged.append(chunk)
    return [
        (chunk, _PAUSES.get(chunk[-1], 0.2) if i < len(merged) - 1 else 0.0)
        for i, chunk in enumerate(merged)
    ]


def _voiced_rms(a):
    frame = SR // 50
    n = len(a) // frame
    if not n:
        return 0.0
    levels = np.sqrt((a[: n * frame].reshape(n, frame).astype(np.float64) ** 2).mean(axis=1))
    voiced = levels[levels > 0.004]
    return float(np.sqrt(np.mean(voiced**2))) if len(voiced) else 0.0


def trim(a, marks):
    """Trim dead air at both ends; shift word marks to match."""
    frame = SR // 100
    n = len(a) // frame
    if not n:
        return a, marks
    levels = np.sqrt((a[: n * frame].reshape(n, frame).astype(np.float64) ** 2).mean(axis=1))
    voiced = np.flatnonzero(levels > 0.004)
    if not len(voiced):
        return a, marks
    start = max(0, voiced[0] * frame - int(0.04 * SR))
    end = min(len(a), (voiced[-1] + 1) * frame + int(0.06 * SR))
    if start:
        marks = [
            {**m, "offset": max(0, m["offset"] - int(start / SR * 1e7))}
            for m in marks
        ]
    return a[start:end], marks


def polish(a, target_db=-18.5):
    """Loudness-normalize one take and soften its edges.

    Peak normalization left scene loudness wandering by ~4 dB (measured);
    matching voiced RMS keeps narration level from scene to scene.
    """
    a = np.asarray(a, np.float32).copy()
    rms = _voiced_rms(a if a.ndim == 1 else a.mean(axis=1))
    if rms > 0:
        gain = min(3.0, max(0.5, 10 ** (target_db / 20) / rms))
        peak = np.max(np.abs(a))
        if peak:
            gain = min(gain, 0.89 / peak)
        a *= gain
    fade = min(int(0.006 * SR), len(a) // 2)
    if fade > 1:
        ramp = np.linspace(0, 1, fade, dtype=np.float32)
        if a.ndim == 2:
            ramp = ramp[:, None]
        a[:fade] *= ramp
        a[-fade:] *= ramp[::-1]
    return a


async def online(voice, text, rate, pitch=0):
    actor, extra = ONLINE[voice]
    drate, dpitch = expression(text) if voice != "english" else (0, 0)
    # edge-tts ignores proxy environment variables and verifies TLS against
    # certifi only; behind a VPN/proxy with its own CA (SSL_CERT_FILE) the
    # connection fails outright.  Honor both when the environment sets them.
    cafile = os.environ.get("SSL_CERT_FILE")
    if cafile and os.path.isfile(cafile):
        import edge_tts.communicate as _ec

        _ec.SSL_CTX = ssl.create_default_context(cafile=cafile)
    engine = edge_tts.Communicate(
        text,
        actor,
        rate=f"{round(100 * (rate - 1)) + extra + drate:+d}%",
        pitch=f"{pitch + dpitch:+d}Hz",
        boundary="WordBoundary",
        proxy=os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY"),
        connect_timeout=9,
        receive_timeout=24,
    )
    audio = bytearray()
    marks = []
    async for x in engine.stream():
        if x["type"] == "audio":
            audio.extend(x["data"])
        elif x["type"] == "WordBoundary":
            marks.append(x)
    return bytes(audio), marks


def decode(raw, speed=1.0, *, pcm=False):
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        *(["-f", "f32le", "-ac", "1", "-ar", str(SR)] if pcm else []),
        "-i",
        "pipe:0",
        "-ac",
        "1",
        "-ar",
        str(SR),
    ]
    if speed != 1:
        cmd += ["-af", f"atempo={speed}"]
    cmd += ["-f", "f32le", "pipe:1"]
    return np.frombuffer(
        subprocess.run(
            cmd, input=raw, stdout=subprocess.PIPE, check=True, timeout=25
        ).stdout,
        dtype="<f4",
    )


def natural(voice, text, speed, *, on_fallback=None):
    # Preview and export both arrive here after resolving the speaker and language.
    if voice not in ONLINE and voice not in DOUBAO and voice not in ("stella", "tide"):
        raise ValueError("请选择可用音色。")
    parts, marks, offset = [], [], 0.0
    for part, (chunk, pause) in enumerate(split_sentences(text), 1):
        if voice in DOUBAO:
            try:
                audio, found = _cached_take(voice, chunk, float(speed))
            except (ValueError, OSError, httpx.HTTPError) as exc:
                if on_fallback is None:
                    reason = str(exc) if isinstance(exc, ValueError) else "服务暂时不可用"
                    raise ValueError(f"第{part}段豆包配音失败，未换声。{reason}") from None
                audio, found = _cached_take("warm", chunk, float(speed))
                on_fallback(part)
        elif voice in ONLINE:
            audio, found = _cached_take(voice, chunk, float(speed))
        else:
            # DeepSeek always returns the original take; tempo outside caches.
            audio, found = _cached_take(voice, chunk)
            if speed != 1:
                audio = decode(
                    audio.astype("<f4", copy=False).tobytes(), speed, pcm=True
                )
        audio, found = trim(audio, found)
        marks.extend(
            {**m, "offset": m["offset"] + int(offset * 1e7)} for m in found
        )
        parts.append(audio)
        offset += len(audio) / SR
        if pause:
            gap = pause / speed
            parts.append(np.zeros(int(gap * SR), np.float32))
            offset += gap
    return np.concatenate(parts), marks


@lru_cache(maxsize=24)
def _cached_take(voice, text, server_speed=None):
    identity = (SR, voice, ONLINE.get(voice) or DOUBAO.get(voice), text, STYLE)
    if server_speed is None:
        # Only the old 1.0x entry is safe to reuse as a DeepSeek original;
        # reusing it also avoids re-paying for an unchanged scene.
        legacy = (SR, voice, ONLINE.get(voice), text, 1.0)
        return speech_cache.get_or_create(
            media.folder / "tts",
            identity,
            lambda: _synthesize(voice, text, 1.0),
            legacy_identity=legacy,
        )
    return speech_cache.get_or_create(
        media.folder / "tts",
        (*identity, server_speed),
        lambda: _synthesize(voice, text, server_speed),
    )


natural.cache_clear = _cached_take.cache_clear


def cache_files(d):
    """Existing narration cache takes this project would reuse."""
    speed = d.get("speed", 1)
    found = []
    for i, scene in enumerate(d.get("scenes", [])):
        voice = voice_for(d, i)
        text = scene.get("en") if voice == "english" else scene.get("text", "")
        if voice != "english" and text:
            text = synth_text(text)
        if not text:
            continue
        identities = []
        for chunk, _pause in split_sentences(text):
            identity = (SR, voice, ONLINE.get(voice) or DOUBAO.get(voice), chunk, STYLE)
            if voice in ONLINE or voice in DOUBAO:
                identities.append((*identity, float(speed)))
            elif voice in ("stella", "tide"):
                identities += [identity, (SR, voice, None, chunk, 1.0)]
        for item in identities:
            path = media.folder / "tts" / (speech_cache.digest(item) + ".zip")
            if path.is_file() and path not in found:
                found.append(path)
    return found


def _synthesize(voice, text, speed):
    if voice in DOUBAO:
        raw, marks = _doubao_synthesize(voice, text, speed)
        a = decode(raw)
    elif voice in ONLINE:
        for attempt in range(2):
            try:
                raw, marks = asyncio.run(online(voice, text, speed))
                a = decode(raw)
                if len(a) < 3000:
                    raise ValueError()
                break
            except Exception:
                if attempt:
                    raise ValueError(
                        "在线配音暂时不可用，请稍后重试或切换本地配音。"
                    ) from None
                time.sleep(0.35)
    else:
        raw = research.request(
            "v1/tools/tts", dict(text=text, voice_id=voice, format="wav")
        )
        a = decode(raw)
        marks = []
    if not len(a) or not np.isfinite(a).all() or np.max(np.abs(a)) < 0.002:
        raise ValueError("配音为空，请调整文本。")
    return a * min(3, 0.83 / np.max(np.abs(a))), marks


def subtitle_lines(text, maxlen=23):
    out = []
    while len(text) > maxlen + 2:
        end = max(
            [
                i + 1
                for i, x in enumerate(text[: maxlen + 2])
                if x in "！？。，：、； ,." and i > 5
            ]
            or [maxlen]
        )
        if len(text) - end <= 4:
            end = max(7, len(text) // 2)
        out.append(text[:end])
        text = text[end:]
    if text:
        out.append(text)
    return out


def timings(lines, marks, length):
    # Approximate only when a synthesizer does not return word times.
    clean = lambda x: len(re.sub("[^a-zA-Z0-9一-鿿]", "", x))
    n = sum(clean(x) for x in lines) or 1
    words = []
    i = 0
    for m in marks:
        words.append((i, m["offset"] / 1e7))
        i += clean(m["text"])
    result = [0]
    j = 0
    for line in lines[:-1]:
        j += clean(line)
        t = length * j / n
        if words and abs(i - n) <= 2:
            closest = min(words, key=lambda x: abs(x[0] - j))
            if abs(closest[1] - t) < max(0.8, length * 0.15):
                t = closest[1]
        result.append(
            min(length - (len(lines) - len(result)) * 0.08, max(result[-1] + 0.08, t))
        )
    return result + [length]


def sentence(voice, text, speed, recording=None, *, on_fallback=None):
    if voice == "original":
        if not re.fullmatch("[0-9a-f]{32}", recording or ""):
            raise ValueError("该镜头没有本地原声，请切换旁白音色。")
        path = media.folder / (recording + ".wav")
        if not path.is_file() or path.with_suffix(".txt").read_text() != text:
            raise ValueError("原声与旁白不匹配或已丢失。请切换音色重新配音。")
        return decode(path.read_bytes(), speed), []
    if not re.search("[a-zA-Z0-9一-鿿]", text):
        raise ValueError("旁白需要包含可读文字。")
    if voice == "mute":
        return np.zeros(int(SR * max(1.5, len(text) / 4.4 / speed)), np.float32), []
    # Symbol/dictionary rewriting feeds synthesis (and its cache key) only;
    # subtitles and scripts keep the original wording.  English, mute and
    # original-voice takes are never rewritten.
    if voice != "english":
        text = synth_text(text)
    if voice == "local":
        from render import speak

        parts, marks = [], []
        samples = 0
        for chunk, pause in split_sentences(text):
            marks.append(dict(text=chunk, offset=round(samples / SR * 1e7), phrase=True))
            audio, _ = trim(speak(chunk, 0.95 * speed), [])
            parts.append(audio)
            samples += len(audio)
            if pause:
                gap = int(pause / speed * SR)
                parts.append(np.zeros(gap, np.float32))
                samples += gap
        return polish(np.concatenate(parts)), marks
    if on_fallback is None:
        audio, marks = natural(voice, text, speed)
    else:
        audio, marks = natural(voice, text, speed, on_fallback=on_fallback)
    return polish(audio), marks


def raw_wav(a):
    a = np.asarray(a, np.float32)
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1 if a.ndim == 1 else a.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a.clip(-1, 1) * 32767).astype("<i2").tobytes())
    return f.getvalue()


def build(d, progress, fps, *, on_fallback=None, tracks=None):
    audio = []
    cuts = [0]
    subs = []
    dur = 0
    speed = d.get("speed", 1)
    if speed not in (0.85, 1, 1.15):
        raise ValueError("语速无效")
    for i, s in enumerate(d["scenes"]):
        progress(
            int(30 * i / len(d["scenes"])), f"合成配音 · {i + 1}/{len(d['scenes'])}"
        )
        voice = voice_for(d, i)
        text = s.get("en") if voice == "english" else s["text"]
        if not text:
            raise ValueError("请先补充每个镜头的英文译文。")
        args = voice, text, speed, s.get("recording")
        try:
            if on_fallback is None:
                a, marks = sentence(*args)
            else:
                def fallback(part):
                    on_fallback(dict(scene=i + 1, part=part, voice="warm"))
                a, marks = sentence(*args, on_fallback=fallback)
        except ValueError as exc:
            raise ValueError(f"第{i+1}镜 · {exc}") from None
        if len(a) > SR * 110:
            raise ValueError("旁白过长，请拆分为多个镜头。")
        if i == 0:
            intro = 0.4
        else:
            # Breathe longer after a question or exclamation than a comma;
            # a fixed metronome gap is part of the robotic feel.
            prev = d["scenes"][i - 1]["text"].rstrip()
            intro = 0.36 if prev.endswith(("？", "！", "?")) else 0.26
        length = len(a) / SR
        if voice == "english":
            marks = []  # Never match translated words to Chinese picture labels.
        if voice == "original" and speed == 1:
            marks = cue_timeline.phrase_marks(s.get("phrases"), text, length)
        if voice == "original" and marks:
            # Use recorded phrase boundaries. Split long portrait captions
            # within a phrase, never across a pause in the narration.
            lines, times = [], []
            bounds = [m["offset"] / 1e7 for m in marks] + [length]
            for m, start, end in zip(marks, bounds, bounds[1:]):
                pieces = subtitle_lines(m["text"], 16 if d.get("ratio") == "9:16" else 26)
                lines.extend(pieces)
                times.extend(start + x for x in timings(pieces, [], end-start)[:-1])
            times.append(length)
        else:
            lines = subtitle_lines(s["text"], 16 if d.get("ratio") == "9:16" else 26)
            times = timings(lines, [] if voice == "local" else marks, length)
        if tracks is not None:
            spoken = (s["text"] if voice in ("original", "mute", "english")
                      else synth_text(s["text"]))
            tracks.append(cue_timeline.track(marks, lines, times, intro, length, spoken))
        for j, line in enumerate(lines):
            subs.append(
                (dur / SR + intro + times[j], dur / SR + intro + times[j + 1], line)
            )
        seconds = max(2.25, intro + length + 0.23) + float(s.get("hold", 0))
        frames = math.ceil(seconds * fps)
        cuts.append(cuts[-1] + frames)
        size = round(cuts[-1] * SR / fps) - dur
        pos = round(intro * SR)
        sound = np.pad(a, (pos, size - len(a) - pos))
        if d.get("chime", False):
            x = np.arange(SR) / SR
            sound[:SR] += (
                0.032
                * np.sin(
                    x * 2 * np.pi * [392, 494, 587, 659, 784, 587, 494, 392][i % 8]
                )
                * np.exp(-6 * x)
                * (1 - np.exp(-125 * x))
            )
        audio.append(sound)
        dur += size
    mixed = score.mix(d, np.concatenate(audio), cuts, fps)
    if any(voice_for(d, i) != "mute" for i in range(len(d["scenes"]))):
        # Whole-track loudness: measured exports sat at -21..-23 LUFS,
        # well under platform norms; lift toward -17 dBFS voiced RMS.
        mixed = polish(mixed, target_db=-17.0)
    return mixed, cuts, subs
