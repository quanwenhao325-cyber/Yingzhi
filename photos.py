"""Select stills from the local CC0 roll or public photo indices."""

import html
import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import httpx
import skia as sk

import media

DIR = Path(__file__).parent / "photos"
PACK = json.loads((DIR / "credits.json").read_text())
HEADERS = {
    "User-Agent": "YingzhiStudio/2.1 (personal science video editor; macOS) httpx/0.28.1"
}
FELINE = re.compile(
    r"猫咪|小猫|家猫|猫科动物中的家猫|猫[的到为在会砂粮怕应]|^猫[咪儿食爪眼]|养猫|^猫$|\b(?:cats?|kittens?|tabby)\b",
    re.I,
)
SHOTS = [
    (r"嗅|鼻|气味|闻|sniff", "look nose scent"),
    (r"地盘|领地|标记|territory", "home sofa hide"),
    (r"叠加|噪声|声音|警觉|紧张|stress", "wide peek alert"),
    (r"警报|身体的|警示|躲|藏|hide|hiding", "blanket eyes rest"),
    (r"适应|安心|安抚|放松|安全区|毯子|blanket", "room safe sleep"),
    (r"睡|休息|sleep", "sleep paws rest"),
    (r"眼|瞳|夜视|eye", "eyes wide look"),
    (r"探索|好奇|观察|peek", "peek sniff quiet"),
]


def feline(s):
    return FELINE.search(s) and not re.search(
        "熊猫|猫头鹰|龙猫|猫鼬|猫鲨|猫科动物|薛定谔", s
    )


def local(scene, i):
    for pattern, names in SHOTS:
        if re.search(pattern, scene["title"], re.I):
            return [PACK[k] for k in names.split()]
    for pattern, names in SHOTS:
        if re.search(pattern, scene.get("text", ""), re.I):
            return [PACK[k] for k in names.split()]
    keys = list(PACK)
    return [PACK[keys[(i * 3 + j) % len(keys)]] for j in range(3)]


@lru_cache(maxsize=5)
def load(key):
    if key in PACK:
        return sk.Image.open(str(DIR / (key + ".jpg"))).makeRasterImage()
    return media.get(key).makeRasterImage()


def getjson(url, **params):
    r = httpx.get(url, params=params, headers=HEADERS, timeout=6)
    r.raise_for_status()
    return r.json()


def commons(q):
    data = getjson(
        "https://commons.wikimedia.org/w/api.php",
        action="query",
        generator="search",
        gsrsearch=q + " filetype:bitmap filew:>1920 haswbstatement:P275=Q6938433",
        gsrnamespace=6,
        gsrlimit=18,
        prop="imageinfo",
        iiprop="url|size|extmetadata",
        iiextmetadatafilter="LicenseShortName|Artist",
        format="json",
    )
    rows = data.get("query", {}).get("pages", {}).values()
    for row in sorted(rows, key=lambda x: x.get("index", 0)):
        v = row["imageinfo"][0]
        meta = v["extmetadata"]
        lic = meta.get("LicenseShortName", {}).get("value")
        if lic not in ("CC0", "Public domain", "PDM"):
            continue
        artist = html.unescape(
            re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", ""))
        )
        yield dict(
            src=v["url"],
            title=row["title"][5:][:110],
            artist=artist.strip()[:100],
            license=lic,
            url=v["descriptionurl"],
            width=v["width"],
            height=v["height"],
        )


def wordpress(q):
    root = "https://wordpress.org/photos/wp-json/wp/v2/"
    tags = getjson(root + "photo-tags", slug=q.lower().replace(" ", "-"))
    if not tags:
        return
    rows = getjson(
        root + "photos",
        **{
            "photo-tags": tags[0]["id"],
            "per_page": 24,
            "_embed": "wp:featuredmedia,author",
        },
    )
    for item in rows:
        data = item.get("_embedded", {})
        if not data.get("wp:featuredmedia"):
            continue
        v = data["wp:featuredmedia"][0]
        meta = v.get("media_details", {})
        yield dict(
            src=v.get("source_url", ""),
            title=html.unescape(
                re.sub("<[^>]+>", "", item["content"]["rendered"])
            ).strip()[:110],
            artist=data.get("author", [{}])[0].get("name", "")[:100],
            license="CC0",
            url=item["link"],
            width=meta.get("width", 0),
            height=meta.get("height", 0),
        )


def valid(size, ratio):
    w, h = size
    a, b = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}[ratio]
    return (
        w >= a
        and h >= b
        and w * h <= 20_000_000
        and (ratio == "1:1" or (w >= h) == (a >= b))
    )


def allowed(src):
    return (
        re.fullmatch(
            r"https://(?:upload\.wikimedia\.org/wikipedia/commons/|pd\.w\.org/)[^?#\s]+\.(?i:jpe?g|png|webp)",
            src,
        )
        is not None
    )


STOPWORDS = {
    "close",
    "up",
    "view",
    "portrait",
    "night",
    "detail",
    "sky",
    "light",
    "world",
    "in",
    "the",
    "with",
    "wild",
    "macro",
    "and",
    "of",
    "a",
    "an",
}


def content_words(q):
    """查询里的实词（小写）；首词即主体词。"""
    return [
        w
        for w in re.findall(r"[a-z]+", q.lower())
        if len(w) > 2 and w not in STOPWORDS
    ]


def _title_has(title, word):
    text = re.sub(r"[_-]+", " ", title.lower())
    stem = word[:-1] if word.endswith("s") and len(word) > 3 else word
    return re.search(r"\b" + re.escape(stem) + r"s?\b", text) is not None


def relevant(title, q):
    """相关性下限：标题必须命中查询主体词（首个实词）。

    零命中说明多半是同名异物（tectonic plates 退化成餐盘那类），
    宁可放弃配图保留图解。无英文实词的查询无法用标题判断，放行。
    """
    words = content_words(q)
    if not words:
        return True
    return _title_has(title, words[0])


def title_score(title, q):
    return sum(_title_has(title, w) for w in content_words(q))


@lru_cache(maxsize=120)
def search(q, ratio, bucket):
    if q.lower() in ("aurora borealis", "northern lights", "极光"):
        q = "aurora"
    for provider in [wordpress, commons] if q.isascii() else [commons]:
        try:
            hits = [
                p
                for p in provider(q)
                if allowed(p["src"])
                and valid((p["width"], p["height"]), ratio)
                and relevant(p["title"], q)
            ]
            if hits:
                return sorted(hits, key=lambda p: -title_score(p["title"], q))
        except (ValueError, TypeError, KeyError, IndexError, httpx.HTTPError):
            continue
    words = content_words(q)
    if 2 <= len(q.split()) <= 4 and q.isascii() and words:
        # 多词查询无相关结果时只退化到主体词（首词）：octopus anatomy
        # 退到 octopus 能找到章鱼图；退到尾词 anatomy/plates 只会配错图，
        # 主体词也无相关图时放弃配图、保留图解。
        return search(words[0], ratio, bucket)
    return []


def download(item, ratio):
    url = item["src"]
    if not allowed(url):
        raise ValueError("不支持该图片来源。")
    buf = bytearray()
    with httpx.stream("GET", url, headers=HEADERS, timeout=8) as r:
        r.raise_for_status()
        if not r.headers.get("content-type", "").startswith("image/"):
            raise ValueError("图片不可用。")
        for part in r.iter_bytes(65536):
            buf.extend(part)
            if len(buf) > 15_000_000:
                raise ValueError("图片太大。")
    raw = bytes(buf)
    codec = sk.Codec.MakeFromData(raw)
    if not codec or not valid(
        (codec.dimensions().width(), codec.dimensions().height()), ratio
    ):
        raise ValueError("清晰度不足。")
    im = sk.Image.MakeFromEncoded(raw)
    if not im or not im.makeRasterImage():
        raise ValueError("图片损坏。")
    k = uuid.uuid4().hex
    (media.folder / (k + ".jpg")).write_bytes(raw)
    return dict(id=k, **{a: b for a, b in item.items() if a != "src"})


TOPICS = {
    "极光": "aurora",
    "北极光": "aurora",
    "火山": "volcano",
    "老虎": "tiger",
    "月亮": "moon",
    "月球": "moon",
    "太阳": "sun",
    "彩虹": "rainbow",
    "闪电": "lightning",
    "海豚": "dolphin",
    "鲸鱼": "whale",
    "珊瑚": "coral",
    "蜜蜂": "bee",
    "蝴蝶": "butterfly",
    "熊猫": "panda",
    "企鹅": "penguin",
    "猫头鹰": "owl",
    "大象": "elephant",
    "星空": "stars",
    "银河": "milky way",
    "地球": "earth",
    "飞机": "airplane",
    "雪花": "snowflake",
    "天空": "sky",
    "云朵": "cloud",
    "大海": "ocean",
    "森林": "forest",
    "冰川": "glacier",
    "蘑菇": "mushroom",
}


def subject(text):
    return next((word for key, word in TOPICS.items() if key in text), None)


def assign(d, only=None, manual="", online=False):
    scenes = d["scenes"]
    out = {}
    indices = (
        [only]
        if only is not None
        else [
            i
            for i, s in enumerate(scenes)
            if not s.get("asset") and not s.get("photos") and not s.get("diagramOnly")
        ]
    )
    ratio = d.get("ratio", "16:9")
    base = (
        manual
        or next(
            (s.get("english") for s in d.get("sources", []) if s.get("english")), None
        )
        or (d.get("sources") or [{}])[0].get("title")
        or d["topic"]
    )

    def clean(a):
        return re.sub(r"[^a-zA-Z0-9一-鿿 -]", " ", str(a))[:64].strip()

    base = (subject(manual) if manual else None) or clean(base)
    if not manual and not base.isascii():
        base = subject(d.get("topic", "")) or base
    queries = {}
    for i in indices:
        s = scenes[i]
        if feline(manual or d["topic"]) or (
            not manual
            and not re.search("熊猫|猫头鹰|龙猫|猫鼬|猫鲨|薛定谔", d["topic"])
            and feline(s["title"])
        ):
            out[i] = local(dict(title=manual) if manual else s, i)
        elif online:
            q = clean(
                base if manual else (s.get("photoQuery") or subject(s["title"]) or base)
            )
            if q:
                queries[i] = q
    if queries:
        # One batch is bounded. More scenes can be filled with the next click.
        queries = dict(list(queries.items())[:10])
        uniq = list(dict.fromkeys(queries.values()))
        with ThreadPoolExecutor(max_workers=3) as pool:
            found = dict(
                zip(
                    uniq,
                    pool.map(lambda q: search(q, ratio, int(time.time() / 1200)), uniq),
                )
            )
        used = {p.get("url") for s in scenes for p in s.get("photos", [])}
        requests = []
        # Give every scene one picture before filling longer scenes with inserts.
        choices = {}
        for i, q in queries.items():
            candidates = found[q]
            if not candidates and base and base != q and not manual and base.isascii():
                candidates = search(base, ratio, int(time.time() / 1200))
            choices[i] = candidates
        for turn in range(3):
            for i, candidates in choices.items():
                if len(requests) >= 15:
                    break
                if only is None and len(scenes[i]["text"]) < turn * 26:
                    continue
                for row in candidates:
                    if row["url"] not in used:
                        requests.append((i, row))
                        used.add(row["url"])
                        break

        def fetch(pair):
            index, item = pair
            try:
                return index, download(item, ratio)
            except (httpx.HTTPError, RuntimeError, ValueError, TypeError):
                return index, None

        with ThreadPoolExecutor(max_workers=3) as pool:
            for i, p in pool.map(fetch, requests):
                if p:
                    out.setdefault(i, []).append(p)
    return out
