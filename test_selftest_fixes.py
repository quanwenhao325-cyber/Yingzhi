"""2026-12-29 真实自测 4 个问题的回归测试。

1. 字体回退与自检（visual.font 硬编码 PingFang SC、静默豆腐块）
2. 配图相关性下限（photos.search 退化到尾词配错图）
3. 来源去重与正文重复拼接（research.cloud_search）
4. 写稿提示词防伪冲突与字数目标（research.write_story）
"""

import unittest
from unittest.mock import patch

import photos
import research
import visual


class FakeFace:
    def __init__(self, cjk=True):
        self.cjk = cjk

    def unicharToGlyph(self, codepoint):
        return 1 if self.cjk else 0


class FakeFontMgr:
    def __init__(self, faces):
        self.faces = faces  # family -> FakeFace

    def matchFamilyStyle(self, family, style):
        return self.faces.get(family)

    def countFamilies(self):
        return len(self.faces)

    def getFamilyName(self, index):
        return list(self.faces)[index]


class FontFallbackTests(unittest.TestCase):
    def test_prefers_pingfang_when_present(self):
        mgr = FakeFontMgr(
            {"PingFang SC": FakeFace(), "Noto Sans CJK SC": FakeFace()}
        )
        self.assertIs(visual._pick_face(False, mgr), mgr.faces["PingFang SC"])

    def test_falls_back_to_noto_without_pingfang(self):
        mgr = FakeFontMgr({"Noto Sans CJK SC": FakeFace()})
        self.assertIs(visual._pick_face(False, mgr), mgr.faces["Noto Sans CJK SC"])

    def test_falls_back_to_yahei_on_windows(self):
        mgr = FakeFontMgr({"Microsoft YaHei": FakeFace()})
        self.assertIs(visual._pick_face(True, mgr), mgr.faces["Microsoft YaHei"])

    def test_skips_face_without_cjk_glyphs(self):
        # 某些系统对不存在的字体名静默返回无中文字形的默认字体，
        # 必须跳过它继续找，而不是拿去渲染豆腐块。
        mgr = FakeFontMgr(
            {"PingFang SC": FakeFace(cjk=False), "Noto Sans CJK SC": FakeFace()}
        )
        self.assertIs(visual._pick_face(False, mgr), mgr.faces["Noto Sans CJK SC"])

    def test_scans_installed_cjk_families(self):
        mgr = FakeFontMgr({"Noto Sans CJK JP": FakeFace()})
        self.assertIs(visual._pick_face(False, mgr), mgr.faces["Noto Sans CJK JP"])

    def test_raises_clear_error_when_no_cjk_font(self):
        mgr = FakeFontMgr({"Helvetica": FakeFace(cjk=False)})
        with self.assertRaises(RuntimeError) as caught:
            visual._pick_face(False, mgr)
        self.assertIn("中文字体", str(caught.exception))

    def test_real_font_renders_chinese(self):
        try:
            face = visual._face(False)
        except RuntimeError:
            self.skipTest("本机无中文字体")
        self.assertTrue(visual._has_cjk(face))
        self.assertGreater(visual.font(40, False).measureText("中文"), 0)


def photo(title, url="https://pd.w.org/photo.jpg"):
    return dict(
        src=url,
        title=title,
        artist="tester",
        license="CC0",
        url=url,
        width=2400,
        height=1600,
    )


class PhotoRelevanceTests(unittest.TestCase):
    def setUp(self):
        photos.search.cache_clear()

    def tearDown(self):
        photos.search.cache_clear()

    def test_relevant_requires_subject_word(self):
        self.assertTrue(photos.relevant("Tectonic plate boundary", "tectonic plates"))
        self.assertFalse(
            photos.relevant("Pink floral dinner plate", "tectonic plates")
        )
        self.assertTrue(photos.relevant("Octopus vulgaris", "octopus anatomy"))
        self.assertFalse(photos.relevant("Tropical coastline", "octopus anatomy"))

    def test_degrades_to_subject_word_not_tail(self):
        queried = []

        def fake_wordpress(q):
            queried.append(q)
            if q == "octopus":
                yield photo("An octopus in the reef")
            elif q in ("anatomy", "gills"):
                yield photo("Anatomy diagram plate")

        with patch.object(photos, "wordpress", fake_wordpress), patch.object(
            photos, "commons", lambda q: iter(())
        ):
            hits = photos.search("octopus anatomy", "16:9", 1)
        self.assertEqual([h["title"] for h in hits], ["An octopus in the reef"])
        self.assertNotIn("anatomy", queried)

    def test_subject_failure_gives_up_instead_of_tail_word(self):
        # tectonic 找不到相关图时放弃配图（保留图解），
        # 不能退到 plates 配一张餐盘。
        queried = []

        def fake_wordpress(q):
            queried.append(q)
            if q == "plates":
                yield photo("Pink floral dinner plates")

        with patch.object(photos, "wordpress", fake_wordpress), patch.object(
            photos, "commons", lambda q: iter(())
        ):
            hits = photos.search("tectonic plates", "16:9", 1)
        self.assertEqual(hits, [])
        self.assertNotIn("plates", queried)

    def test_irrelevant_hits_filtered_from_multiword_query(self):
        def fake_commons(q):
            yield photo(
                "Pink floral dinner plate",
                "https://upload.wikimedia.org/wikipedia/commons/a/ab/Plate.jpg",
            )
            yield photo(
                "Tectonic plates map",
                "https://upload.wikimedia.org/wikipedia/commons/c/cd/Map.jpg",
            )

        with patch.object(photos, "wordpress", lambda q: iter(())), patch.object(
            photos, "commons", fake_commons
        ):
            hits = photos.search("tectonic plates", "16:9", 1)
        self.assertEqual([h["title"] for h in hits], ["Tectonic plates map"])


ARTICLE = (
    "珠穆朗玛峰最新高程为八千八百四十八点八六米，这是二零二零年中尼两国"
    "联合测量的结果。印度板块持续向北推挤欧亚板块，山体每年隆升约四毫米，"
    "同时河流下切侵蚀使地壳回弹，两种作用共同决定了山峰的高度变化。"
)


class SourceDedupeTests(unittest.TestCase):
    def test_join_summary_content_drops_duplicate(self):
        self.assertEqual(research.join_summary_content(ARTICLE[:40], ARTICLE), ARTICLE)
        self.assertEqual(research.join_summary_content(ARTICLE, ARTICLE), ARTICLE)
        self.assertEqual(research.join_summary_content("", ARTICLE), ARTICLE)
        joined = research.join_summary_content("摘要一句。", ARTICLE)
        self.assertTrue(joined.startswith("摘要一句。"))
        self.assertIn(ARTICLE, joined)

    def test_dedupe_republished_article(self):
        sources = [
            dict(title="珠峰有多高？最新测量公布", text=ARTICLE, url="https://a.example/1", via="a"),
            dict(title="珠峰有多高？最新测量公布", text=ARTICLE, url="https://b.example/2", via="b"),
            dict(title="转载：珠峰高程", text=ARTICLE + "责任编辑：某某。", url="https://c.example/3", via="c"),
            dict(
                title="章鱼为什么有三颗心脏",
                text="章鱼有三颗心脏，两颗鳃心把血液泵向鳃，一颗系统心把含氧血液泵向全身，血液因血蓝蛋白含铜而呈蓝色。",
                url="https://d.example/4",
                via="d",
            ),
        ]
        kept = research.dedupe_sources(sources)
        self.assertEqual(len(kept), 2)
        self.assertEqual(kept[1]["title"], "章鱼为什么有三颗心脏")

    def test_cloud_search_dedupes_and_does_not_double_text(self):
        results = [
            dict(
                title="珠峰有多高？最新测量公布",
                summary=ARTICLE[:40],
                content=ARTICLE,
                url="https://a.example/1",
            ),
            dict(
                title="珠峰有多高？最新测量公布",
                summary=ARTICLE[:40],
                content=ARTICLE,
                url="https://b.example/2",
            ),
            dict(
                title="章鱼为什么有三颗心脏",
                summary="章鱼有三颗心脏。",
                content="章鱼有三颗心脏，两颗鳃心把血液泵向鳃，一颗系统心把含氧血液泵向全身，血液因血蓝蛋白含铜而呈蓝色，游泳时系统心可能暂时停跳。",
                url="https://d.example/4",
            ),
        ]
        with patch.object(
            research, "request", return_value=dict(results=results)
        ):
            sources = research.cloud_search("珠穆朗玛峰多高", "global")
        self.assertEqual(len(sources), 2)
        # 正文只出现一遍，不再摘要+正文重复拼接。
        self.assertEqual(sources[0]["text"].count("八千八百四十八点八六"), 1)


class PromptContractTests(unittest.TestCase):
    def test_write_story_prompt_guards_unit_conflicts_and_length(self):
        captured = {}

        def fake_ai(prompt, context, limit=4000):
            captured["prompt"] = prompt
            captured["context"] = context
            return dict(
                summary="s",
                caveat="c",
                quiz=[],
                scenes=[
                    dict(
                        title="珠峰",
                        text="珠峰每年隆升约四毫米。",
                        refs=[1],
                        photoQuery="mount everest",
                        tone="wonder",
                        diagram="focus",
                        labels=["隆升"],
                        role="answer",
                    )
                ],
            )

        sources = [dict(title="珠峰测量", text=ARTICLE, url="", via="test")]
        with patch.object(research, "ai", fake_ai):
            research.write_story("珠穆朗玛峰多高", sources, "通俗易懂", 60)
        prompt = captured["prompt"]
        self.assertIn("统一单位", prompt)
        self.assertIn("0.4 厘米就是 4 毫米", prompt)
        self.assertIn("不得写成「说法不一」", prompt)
        self.assertIn("逐镜中文目标字数", prompt)
        self.assertIn("全片中文目标总字数", prompt)
        self.assertEqual(
            captured["context"]["逐镜中文目标字数"],
            research.pacing_targets(60, 5),
        )
        self.assertEqual(captured["context"]["全片中文目标总字数"], 264)


if __name__ == "__main__":
    unittest.main()
