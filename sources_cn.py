"""Public Chinese reading suggestions and short sourced extracts."""

from bs4 import BeautifulSoup
import httpx, re
from urllib.parse import quote


def relevant(term, name):
    term = term.strip()
    return (
        term in name
        or (len(name) >= 2 and name in term)
        or (
            len(term) > 4
            and sum(term[i : i + 2] in name for i in range(len(term) - 1)) >= 2
        )
    )


def get(url, params=None):
    r = httpx.get(
        url,
        params=params,
        timeout=7,
        follow_redirects=True,
        headers={
            "User-Agent": "YingzhiScience/2.0 (personal study; local desktop client)"
        },
    )
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser"), str(r.url)


def baike(q):
    doc, url = get("https://www.baike.com/wiki/" + quote(q, safe=""))
    name = doc.title.get_text(strip=True).split("-快懂百科")[0]
    text = doc.select_one("meta[name=description]")["content"].strip()
    if not relevant(q, name) or len(text) < 40:
        return []
    en = re.search("（([a-zA-Z ]{3,40})[，）]", text)
    return [
        dict(
            title=name,
            text=text[:420],
            # The meta description is useful for discovery, not verbatim evidence.
            original="\n".join(p.get_text().strip() for p in doc.select("article p, main p"))[:1200],
            url=url,
            via="快懂百科",
            english=en.group(1) if en else "",
        )
    ]


def kepu(q):
    doc, _ = get("https://www.kepuchina.cn/search/index", {"search": q})
    results = []
    for link in doc.select(".sl_item .st_name a"):
        name = link.get_text(strip=True)
        url = link["href"]
        if (
            not url.startswith("https://www.kepuchina.cn/article/articleinfo?")
            or "classify=0" not in url
            or not relevant(q, name)
        ):
            continue
        priority = (4 if name == q or name.startswith(q + "[") else 0) + (
            2 if any(x in name for x in ("为什么", "如何", "原理", "什么是")) else 0
        )
        results.append((priority, name, url))
    if not results:
        return []
    _, name, url = max(results, key=lambda x: x[0])
    detail, url = get(url)
    paragraphs = [
        p.get_text().strip()
        for p in detail.select("article p")
        if len(p.get_text().strip()) >= 28
    ]
    text = re.sub(r"\[\d+\]", "", " ".join(paragraphs))
    if len(text) < 40 or q[:2] not in text[:500]:
        return []
    en = re.search("（([a-zA-Z ]{3,40})[，）]", text)
    return [
        dict(
            title=name,
            text=text[:600],
            original="\n".join(paragraphs)[:1200],
            url=url,
            via="科普中国",
            english=en.group(1) if en else "",
        )
    ]
