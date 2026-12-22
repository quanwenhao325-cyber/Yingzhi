import unittest
from pathlib import Path

from bs4 import BeautifulSoup


class Workbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = BeautifulSoup(
            Path(__file__).with_name("index.html").read_text(), "html.parser"
        )

    def test_simple_navigation(self):
        self.assertEqual(
            [b.text for b in self.page.select("nav button")],
            ["创作", "工作室", "作品库"],
        )
        for name in ("learn", "chat", "ask", "mic"):
            self.assertTrue(self.page.find(id=name).has_attr("hidden"))
        advanced = self.page.select_one("details#advanced")
        self.assertFalse(advanced.has_attr("open"))
        for name in ("bilingual", "chime", "mood"):
            self.assertIsNotNone(advanced.find(id=name))

    def test_draft_before_render(self):
        home = self.page.select_one("#home")
        self.assertEqual([b.text for b in home.select(".primary")], ["生成讲稿"])
        self.assertTrue(home.find(id="prefPane").has_attr("hidden"))
        self.assertEqual(home.find(id="seconds")["value"], "60")
        self.assertEqual(
            [o.text for o in home.select("#defaultRatio option")], ["16:9", "9:16"]
        )
        self.assertIsNotNone(self.page.select_one("#read #edit"))
        self.assertIsNotNone(self.page.select_one("#library #examples"))
        self.assertIsNone(home.select_one("#auto"))
