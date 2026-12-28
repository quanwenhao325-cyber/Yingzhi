"""User-editable pronunciation dictionary for Chinese narration.

Entries map a word to how it should sound.  Two reading forms are accepted:

* homophone text (``重复`` -> ``虫复``): sent to every voice engine as-is;
* pinyin (``chong2 fu4`` or ``chóng fù``): none of the engines used here
  (local MeloTTS, Microsoft edge-tts, DeepSeek TTS) accepts phoneme/SSML
  annotation through the interfaces Yingzhi calls, so pinyin is converted
  to homophone characters via the bundled MeloTTS lexicon before synthesis.

Replacement happens only on the text handed to the synthesizer.  Subtitles,
scripts and exported copy always keep the original wording, and the
narration cache key uses the replaced text, so editing the dictionary never
reuses a take recorded with the old reading.
"""

import json
import os
import re
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STORE = Path(
    os.getenv("YINGZHI_PRONUNCIATION_FILE", ROOT / ".library" / "pronunciation.json")
)
LEXICON = ROOT / "melo" / "lexicon.txt"

# word, homophone reading, pinyin.  Curated science-narration trouble spots:
# polyphones whose common reading is wrong in context, and element names
# engines often guess at.  Every entry is user-deletable.
DEFAULTS = [
    ("伽马射线", "嘎马射线", "gā mǎ shè xiàn"),
    ("分辨率", "分变率", "fēn biàn lǜ"),
    ("差不多", "岔不多", "chà bù duō"),
    ("重复", "虫复", "chóng fù"),
    ("重要", "众要", "zhòng yào"),
    ("重力", "众力", "zhòng lì"),
    ("行长", "航长", "háng zhǎng"),
    ("银行", "银航", "yín háng"),
    ("音乐", "音月", "yīn yuè"),
    ("朝向", "潮向", "cháo xiàng"),
    ("朝代", "潮代", "cháo dài"),
    ("长大", "掌大", "zhǎng dà"),
    ("长度", "常度", "cháng dù"),
    ("空调", "空条", "kōng tiáo"),
    ("调动", "掉动", "diào dòng"),
    ("角色", "决色", "jué sè"),
    ("出差", "出拆", "chū chāi"),
    ("龟裂", "军裂", "jūn liè"),
    ("拓片", "踏片", "tà piàn"),
    ("帧率", "真率", "zhēn lǜ"),
    ("黏性", "年性", "nián xìng"),
    ("黏液", "年液", "nián yè"),
    ("伽马", "嘎马", "gā mǎ"),
    ("蚌埠", "蹦布", "bèng bù"),
    ("六安", "陆安", "lù ān"),
    ("莆田", "葡田", "pú tián"),
    ("儋州", "丹州", "dān zhōu"),
    ("番禺", "攀鱼", "pān yú"),
    ("帧", "真", "zhēn"),
    ("铯", "色", "sè"),
    ("钚", "布", "bù"),
    ("氦", "害", "hài"),
    ("氙", "先", "xiān"),
    ("氩", "亚", "yà"),
    ("氪", "刻", "kè"),
    ("氡", "东", "dōng"),
    ("钨", "乌", "wū"),
    ("铀", "油", "yóu"),
    ("镭", "雷", "léi"),
    ("硅", "归", "guī"),
    ("磷", "林", "lín"),
    ("硫", "流", "liú"),
    ("氯", "绿", "lǜ"),
    ("溴", "秀", "xiù"),
    ("碘", "点", "diǎn"),
    ("钠", "那", "nà"),
    ("钾", "甲", "jiǎ"),
    ("钙", "盖", "gài"),
    ("镁", "美", "měi"),
    ("铝", "旅", "lǚ"),
    ("锌", "新", "xīn"),
    ("锰", "猛", "měng"),
    ("镍", "聂", "niè"),
    ("钴", "古", "gǔ"),
    ("钛", "太", "tài"),
    ("钒", "凡", "fán"),
    ("铬", "个", "gè"),
    ("钼", "木", "mù"),
    ("汞", "巩", "gǒng"),
    ("砷", "身", "shēn"),
    ("锗", "者", "zhě"),
    ("镓", "加", "jiā"),
    ("铟", "因", "yīn"),
    ("镉", "格", "gé"),
    ("铷", "如", "rú"),
    ("钫", "方", "fāng"),
    ("钍", "土", "tǔ"),
    ("镎", "拿", "ná"),
]

_lock = threading.Lock()
_cache = {"stamp": None, "entries": None}

_TONE_MARKS = {}
for _tone, _chars in enumerate(
    ["āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ"], start=1
):
    for _ch, _base in zip(_chars, "aeiouv"):
        _TONE_MARKS[_ch] = (_base, _tone)

# Characters preferred when a pinyin syllable maps to several homophones:
# common, unambiguous readings first so other engines also read them right.
_COMMON = (
    "的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经十三之进着等部度家电力里如水化高自二理起小物现实加量都两体制机当使点从业本去把性好应开它合还因由其些然前外天政四日那社义事平形相全表间样与关各重新线内数正心反你明看原又么利比或但质气第向道命此变条只没结解问意建月公无系军很情者最立代想已通并提直题党程展五果料象员革位入常文总次品式活设及管特件长求老头基资边流路级少图山统接知较将组见计别她手角期根论运农指几九区强放决西被干做必战先回则任取据处队南给色光门即保治北造百规热领七海口东导器压志世金增争济阶油思术极交受联什认六共权收证改清己美再采转更单风切打白教速花带安场身车例真务具万每目至达走积示议声报斗完类八离华名确才科张信马节话米整空元况今集温传土许步群广石记需段研界拉林律叫且究观越织装影算低持音众书布复容儿须际商非验连断深难近矿千周委素技备半办青省列习响约支般史感劳便团往酸历市克何除消构府称太准精值号率族维划选标写存候毛亲快效斯院查江型眼王按格养易置派层片始却专状育厂京识适属圆包火住调满县局照参红细引听该铁价严龙飞"
    "雪阳欧恩研夜叶业页言眼演远园原圆云运鱼雨语玉月越约岳夜银音因阴英应影硬永勇用优油游有友右又幼鱼于余宇羽育预遇元员园原源远愿院约月乐岳云匀允运晕"
)


def _lexicon_index():
    """(initial, final, tone) -> candidate characters, from MeloTTS lexicon."""
    index = {}
    try:
        lines = LEXICON.read_text(encoding="utf-8").splitlines()
    except OSError:
        return index
    for line in lines:
        parts = line.split()
        if (
            len(parts) == 5
            and len(parts[0]) == 1
            and "一" <= parts[0] <= "鿿"
            and parts[3] == parts[4]
            and parts[3] in "12345"
        ):
            index.setdefault((parts[1], parts[2], parts[3]), []).append(parts[0])
    return index


_LEXICON = None


def _syllable_parts(syllable):
    """Split one numbered pinyin syllable into lexicon (initial, final)."""
    initials = ("zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l",
                "g", "k", "h", "j", "q", "x", "r", "z", "c", "s")
    for initial in initials:
        if syllable.startswith(initial) and len(syllable) > len(initial):
            final = syllable[len(initial):]
            break
    else:
        initial, final = "", syllable
    # Spelling conventions -> lexicon finals.
    if initial in ("j", "q", "x") and final.startswith("u"):
        final = "v" + final[1:]
    if final == "ue":
        final = "ve"
    if final == "un" and initial in ("j", "q", "x"):
        final = "vn"
    if final == "i" and initial in ("zh", "ch", "sh", "r"):
        final = "ir"
    if final == "i" and initial in ("z", "c", "s"):
        final = "i0"
    if not initial:
        if final.startswith("y"):
            initial, final = "y", final[1:]
            # Lexicon spellings for zero-initial y syllables.
            final = {
                "e": "E",
                "an": "En",
                "uan": "van",
                "ue": "ve",
                "un": "vn",
                "u": "v",
            }.get(final, final)
        elif final.startswith("w"):
            initial, final = "w", final[1:]
        elif final[0] in "aoe":
            initial = {"a": "AA", "o": "OO", "e": "EE"}[final[0]]
        else:
            return None
    return initial, final


def _normalize_pinyin(reading):
    """Return [(syllable, tone)] or None if the reading is not pinyin."""
    text = reading.strip().lower().replace("ü", "v").replace("u:", "v")
    if not text or re.search(r"[^a-zv0-9\s'āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]", text):
        return None
    # Tone-marked input first: plain-letter scanning would stop at marks.
    if any(ch in _TONE_MARKS for ch in text):
        syllables = []
        for chunk in re.split(r"[\s']+", text):
            if not chunk:
                continue
            tone, plain = 5, ""
            for ch in chunk:
                if ch in _TONE_MARKS:
                    base, tone = _TONE_MARKS[ch]
                    plain += base
                elif ch.isdigit():
                    tone = int(ch)
                else:
                    plain += ch
            if not re.fullmatch(r"[a-zv]+", plain):
                return None
            syllables.append((plain, tone))
        return syllables or None
    syllables = []
    for chunk in re.split(r"[\s']+", text):
        if not chunk:
            continue
        # Split a chunk into syllables by tone digits.
        pos = 0
        while pos < len(chunk):
            match = re.match(r"[a-zv]+[1-5]?", chunk[pos:])
            if not match:
                return None
            token = match.group(0)
            tone = 5
            if token[-1].isdigit():
                tone, token = int(token[-1]), token[:-1]
            syllables.append((token, tone))
            pos += len(match.group(0))
    return syllables or None


def pinyin_to_homophones(reading):
    """Convert a pinyin reading to homophone characters, or None."""
    global _LEXICON
    syllables = _normalize_pinyin(reading)
    if not syllables:
        return None
    if _LEXICON is None:
        _LEXICON = _lexicon_index()
    out = []
    for syllable, tone in syllables:
        parts = _syllable_parts(syllable)
        if not parts:
            return None
        candidates = _LEXICON.get((parts[0], parts[1], str(tone)), [])
        if not candidates:
            return None
        preferred = "".join(r for _, r, _ in DEFAULTS) + _COMMON
        out.append(
            min(
                candidates,
                key=lambda c: preferred.find(c) if c in preferred else 9999,
            )
        )
    return "".join(out)


def _entry(word, reading, pinyin=""):
    reading = str(reading).strip()
    homophones = None
    kind = "homophone"
    if re.search(r"[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]", reading):
        kind = "pinyin"
        homophones = pinyin_to_homophones(reading)
        if not homophones:
            raise ValueError(
                f"「{word}」的拼音读法无法换算，请改用同音字写法，"
                "或把拼音按音节加空格并标声调，如 chong2 fu4。"
            )
        pinyin = pinyin or reading
        reading = homophones
    return {
        "word": str(word).strip(),
        "reading": reading,
        "pinyin": str(pinyin).strip(),
        "kind": kind,
    }


def validate(entries):
    if not isinstance(entries, list) or len(entries) > 500:
        raise ValueError("发音词典条目过多或格式无效。")
    seen, out = set(), []
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("发音词典条目格式无效。")
        word = str(item.get("word", "")).strip()
        reading = str(item.get("reading", "")).strip()
        if not word or len(word) > 12 or not re.search(r"[一-鿿]", word):
            raise ValueError("词典里的词应为 1–12 个汉字。")
        if not reading or len(reading) > 40:
            raise ValueError(f"请填写「{word}」的读法。")
        if word in seen:
            raise ValueError(f"词典里「{word}」重复了，请只保留一条。")
        seen.add(word)
        entry = _entry(word, reading, item.get("pinyin", ""))
        if entry["reading"] == word:
            continue  # a no-op entry only adds noise
        out.append(entry)
    return out


def defaults():
    return [
        {"word": w, "reading": r, "pinyin": p, "kind": "homophone"}
        for w, r, p in DEFAULTS
    ]


def load():
    """Current entries; the built-in defaults until the user saves their own."""
    with _lock:
        try:
            stamp = STORE.stat().st_mtime_ns
        except OSError:
            stamp = None
        if _cache["entries"] is not None and _cache["stamp"] == stamp:
            return [dict(e) for e in _cache["entries"]]
        entries = defaults()
        if stamp is not None:
            try:
                data = json.loads(STORE.read_text(encoding="utf-8"))
                entries = validate(data.get("entries", []))
            except Exception:
                entries = defaults()  # never let a damaged file break narration
        _cache.update(stamp=stamp, entries=entries)
        return [dict(e) for e in entries]


def save(entries):
    entries = validate(entries)
    with _lock:
        STORE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=STORE.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(
                    {"version": 1, "entries": entries}, f, ensure_ascii=False, indent=2
                )
            os.chmod(name, 0o600)
            os.replace(name, STORE)
        except Exception:
            try:
                os.unlink(name)
            except OSError:
                pass
            raise
        _cache.update(stamp=STORE.stat().st_mtime_ns, entries=entries)
    return [dict(e) for e in entries]


def reset():
    return save(defaults())


def merge(incoming):
    """Add package-carried entries without overriding the user's own."""
    current = load()
    have = {e["word"] for e in current}
    added = [e for e in validate(incoming) if e["word"] not in have]
    if added:
        save(current + added)
    return len(added)


def stamp():
    """Short hash of the active dictionary, for render cache invalidation."""
    import hashlib

    raw = json.dumps(load(), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def apply(text, entries=None):
    """Replace dictionary words in synthesis text, longest match first.

    Single left-to-right pass: replaced text is never rescanned, so entries
    cannot chain or loop.  Text without Chinese is returned untouched.
    """
    if not text or not re.search(r"[一-鿿]", text):
        return text
    entries = load() if entries is None else validate(entries)
    if not entries:
        return text
    by_first = {}
    for entry in sorted(entries, key=lambda e: -len(e["word"])):
        by_first.setdefault(entry["word"][0], []).append(entry)
    out, i = [], 0
    while i < len(text):
        hit = None
        for entry in by_first.get(text[i], ()):
            if text.startswith(entry["word"], i):
                hit = entry
                break
        if hit:
            out.append(hit["reading"])
            i += len(hit["word"])
        else:
            out.append(text[i])
            i += 1
    return "".join(out)
