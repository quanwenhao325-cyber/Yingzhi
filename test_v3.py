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

    def test_studio_panels_and_screenshots(self):
        import struct

        ids = [el["id"] for el in self.page.select("[id]")]
        self.assertEqual(len(ids), len(set(ids)))
        panels = self.page.select("#desk .workspace > *")
        self.assertEqual(len(panels), 3)
        for panel, selectors in zip(panels, [
            ["#frames", "#add"], ["#player", "#script", "#sceneSource"],
            ["#advanced", "#prompt", "#own"],
        ]):
            for selector in selectors:
                self.assertIsNotNone(panel.select_one(selector), selector)
        docs = Path(__file__).with_name("docs")
        for width, height in [(1440, 900), (390, 844)]:
            with (docs / f"studio-{width}x{height}.png").open("rb") as f:
                self.assertEqual(struct.unpack(">II", f.read(24)[16:24]), (width, height))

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


class Sources(unittest.TestCase):
    def test_verbatim_only(self):
        import research

        sources = [dict(text="简体文字。", original="原始文字不能改寫。")]
        row = dict(sentence="这是讲稿。", source=1, quote="原始文字")
        scene = dict(
            text=row["sentence"],
            evidence=[row, dict(row, quote="文字不能改写"), dict(row, source=2)],
        )
        legacy = dict(text="原始文字", url="https://example.org")
        self.assertEqual(research.proof_for(scene, [legacy], [1]), [])
        self.assertEqual(research.proof_for(scene, [dict(legacy, url="")], [1]), [row])
        self.assertEqual(research.proof_for(scene, sources, [1]), [row])
        sources[0]["original"] = ""
        self.assertEqual(research.proof_for(scene, sources, [1]), [])


class Footage(unittest.TestCase):
    def test_real_mp4_is_silent_truncated_or_frozen(self):
        import subprocess
        import tempfile
        from unittest.mock import patch

        import imageio_ffmpeg
        import media
        import numpy as np
        import photos
        import render

        ff = imageio_ffmpeg.get_ffmpeg_exe()

        def run(*args):
            return subprocess.check_output([ff, "-v", "error", *args], timeout=35)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(media, "folder", Path(tmp)),
        ):
            scenes = []
            for seconds in (16, 1):
                file = Path(tmp) / f"{seconds}.mp4"
                run(
                    "-f",
                    "lavfi",
                    "-i",
                    "color=red:s=96x64:r=24",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=1000",
                    "-vf",
                    "drawbox=c=blue:t=fill:enable='gte(t,0.5)'",
                    "-t",
                    str(seconds),
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    str(file),
                )
                asset = media.video(file.read_bytes())
                self.assertEqual(media.clipsize(asset), seconds * 24)
                self.assertEqual(
                    {p.suffix for p in (Path(tmp) / asset).iterdir()}, {".jpg"}
                )
                scenes.append(dict(asset=asset, title="原片", text="原片测试。"))
            doc = dict(
                kind="notes",
                topic="猫",
                speaker="mute",
                music=False,
                width=1280,
                scenes=scenes,
            )
            self.assertEqual(photos.assign(doc, online=True), {})
            target = Path(tmp) / "out.mp4"
            cuts = render.generate(doc, target)
            self.assertEqual(cuts, [0, 2.25, 4.5])
            audio = run("-i", str(target), "-f", "s16le", "-")
            self.assertFalse(np.frombuffer(audio, dtype="<i2").any())
            # Second clip starts with red. At 1.1s it must still be blue, not looping red.
            for time, is_red in [(2.35, True), (3.35, False), (4.42, False)]:
                frame = run(
                    "-ss",
                    str(time),
                    "-i",
                    str(target),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=1:1",
                    "-pix_fmt",
                    "rgb24",
                    "-f",
                    "rawvideo",
                    "-",
                )
                self.assertEqual(frame[0] > frame[2], is_red)


class RenderControl(unittest.TestCase):
    def setUp(self):
        import tempfile
        from render_jobs import RenderJobs

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.queue = RenderJobs(self.folder)
        self.project = dict(
            topic="测试",
            kind="notes",
            speaker="mute",
            width=1280,
            scenes=[dict(title="甲", text="开头。"), dict(title="乙", text="下一镜。")],
        )

    def wait_job(self, key):
        import time

        for _ in range(500):
            state = self.queue.status(key)
            if (
                state.get("cancelled")
                or "error" in state
                or state.get("progress") == 100
            ):
                return state
            time.sleep(0.02)
        self.fail("render job timed out")

    def test_cancel_mid_frame_and_release(self):
        import threading
        from unittest.mock import patch
        import render

        ready, resume = threading.Event(), threading.Event()
        draw = render.draw

        def pause(*a, **kw):
            ready.set()
            self.assertTrue(resume.wait(4))
            return draw(*a, **kw)

        with patch("render.draw", side_effect=pause):
            key = self.queue.start(self.project)
            self.assertTrue(ready.wait(4))
            self.assertFalse(self.queue.cancel("different"))
            self.assertTrue(self.queue.cancel(key))
            resume.set()
            self.assertTrue(self.wait_job(key)["cancelled"])
        self.assertFalse(list(self.folder.iterdir()))
        next_key = self.queue.start(self.project)
        self.assertEqual(self.wait_job(next_key)["progress"], 100)
        self.assertFalse(self.queue.cancel(next_key))

    def test_failure_has_precise_scene_and_safe_log(self):
        import json
        from unittest.mock import patch
        import render

        draw = render.draw

        def fail(d, i, *a, **kw):
            if i == 1:
                raise ValueError("private exception data")
            return draw(d, i, *a, **kw)

        with patch("render.draw", side_effect=fail):
            state = self.wait_job(self.queue.start(self.project))
        self.assertEqual((state["stage"], state["scene"]), ("绘制动画", 2))
        log = (self.folder / "render.log").read_text()
        self.assertEqual(json.loads(log)["scene"], 2)
        for value in ("private exception data", "下一镜。"):
            self.assertNotIn(value, log + str(state))
        self.assertFalse(list(self.folder.glob("*.mp4")))


class Publication(unittest.TestCase):
    def test_release_has_only_the_five_public_files(self):
        import io
        import tempfile
        import zipfile

        from publication import write_package

        doc = dict(
            movie="a" * 32,
            topic="星光",
            sources=[dict(title="星图", url="https://example.org/star",
                          text="不要发布原始导入内容", via="维基百科 · zh")],
            scenes=[
                dict(title="第一镜", text="简介备选。", refs=[1, 99],
                     photos=[dict(title="夜晚", url="https://example.org/night",
                                  license="CC0", artist="摄影师")]),
                dict(title="第二镜", asset="b" * 32, text="本地素材。"),
            ],
            history=[dict(q="不要发布的历史")],
        )
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / (doc["movie"] + ".mp4")).write_bytes(b"movie bytes")
            out = io.BytesIO()
            write_package(out, doc, folder, folder, b"jpeg bytes", "我编辑的简介")
            with zipfile.ZipFile(out) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(set(z.namelist()), {
                    "视频.mp4", "封面.jpg", "标题.txt", "简介.txt", "来源.txt"
                })
                self.assertEqual(z.read("视频.mp4"), b"movie bytes")
                self.assertEqual(z.read("封面.jpg"), b"jpeg bytes")
                self.assertEqual(z.read("标题.txt").decode(), doc["topic"])
                self.assertEqual(z.read("简介.txt").decode(), "我编辑的简介")
                text = z.read("来源.txt").decode()
                for label in ["星图", "/star", "CC BY-SA", "/night", "摄影师", "CC0", "本机导入"]:
                    self.assertIn(label, text)
                for hidden in ["[99]", "不要发布", doc["scenes"][1]["asset"], tmp]:
                    self.assertNotIn(hidden, text)

    def test_only_completed_local_movies_and_demos_are_allowed(self):
        import io
        import tempfile
        import zipfile
        from publication import write_package

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            library = folder / "library"
            library.mkdir()
            (folder / "flight.mp4").write_bytes(b"demo")
            (library / ("b" * 32 + ".mp4")).symlink_to(folder / "flight.mp4")
            draft = dict(topic="飞机", scenes=[dict(title="升力", text="用于简介。")])
            for movie in (None, "", "../flight", "a" * 32, "b" * 32):
                with self.subTest(movie=movie), self.assertRaises(ValueError):
                    write_package(io.BytesIO(), dict(draft, movie=movie), library, folder, b"", "")
            out = io.BytesIO()
            write_package(out, dict(draft, movie="flight"), library, folder, b"jpg", "")
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.read("视频.mp4"), b"demo")
                self.assertEqual(z.read("简介.txt").decode(), "用于简介。")
