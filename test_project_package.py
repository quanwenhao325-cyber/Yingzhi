import hashlib
import json
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path

import project_package as pkg


def make_project(asset, photo, recording):
    return {
        "kind": "notes",
        "topic": "测试作品",
        "speaker": "local",
        "sources": [],
        "scenes": [
            {"title": "一", "text": "第一镜旁白。", "asset": asset},
            {
                "title": "二",
                "text": "第二镜旁白。",
                "photos": [{"id": photo, "title": "照片", "license": "CC0"}],
                "recording": recording,
            },
            {"title": "三", "text": "第三镜旁白。", "photos": [{"id": "look"}]},
        ],
    }


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.library = self.root / "library"
        self.library.mkdir()
        self.asset = uuid.uuid4().hex
        self.photo = uuid.uuid4().hex
        self.recording = uuid.uuid4().hex
        (self.library / (self.asset + ".jpg")).write_bytes(b"\xff\xd8asset-image")
        (self.library / (self.photo + ".jpg")).write_bytes(b"\xff\xd8photo-image")
        (self.library / (self.recording + ".wav")).write_bytes(b"RIFF-voice")
        (self.library / (self.recording + ".txt")).write_text("第二镜旁白。")
        # Unrelated library file must not be packed.
        (self.library / (uuid.uuid4().hex + ".jpg")).write_bytes(b"unrelated")
        self.project = make_project(self.asset, self.photo, self.recording)
        self.package = self.root / "work.yingzhi"

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, **kw):
        return pkg.export_package(self.project, self.library, self.package, **kw)

    def test_round_trip_remaps_ids_and_keeps_bundled_photo(self):
        manifest = self.export()
        self.assertEqual(manifest["version"], 1)
        self.assertFalse(manifest["include_tts"])
        self.assertEqual(len(manifest["assets"]), 4)  # asset+photo+wav+txt
        other = self.root / "other"
        result = pkg.import_package(self.package, other)
        project = result["project"]
        self.assertEqual(result["assets"], 4)
        self.assertEqual(result["tts"], 0)
        new_asset = project["scenes"][0]["asset"]
        new_photo = project["scenes"][1]["photos"][0]["id"]
        new_recording = project["scenes"][1]["recording"]
        for old, new in [
            (self.asset, new_asset),
            (self.photo, new_photo),
            (self.recording, new_recording),
        ]:
            self.assertNotEqual(old, new)
        self.assertEqual(
            (other / (new_asset + ".jpg")).read_bytes(), b"\xff\xd8asset-image"
        )
        self.assertEqual(
            (other / (new_recording + ".txt")).read_text(), "第二镜旁白。"
        )
        self.assertEqual(project["scenes"][2]["photos"][0]["id"], "look")
        self.assertNotIn("id", project)

    def test_video_frame_folder_round_trip(self):
        frames = self.library / self.asset
        (self.library / (self.asset + ".jpg")).unlink()
        frames.mkdir()
        for i in (1, 2, 3):
            (frames / f"{i:03d}.jpg").write_bytes(b"frame" + bytes([i]))
        self.export()
        other = self.root / "other"
        result = pkg.import_package(self.package, other)
        new_asset = result["project"]["scenes"][0]["asset"]
        self.assertEqual(
            sorted(p.name for p in (other / new_asset).glob("*.jpg")),
            ["001.jpg", "002.jpg", "003.jpg"],
        )

    def test_tts_cache_optional(self):
        tts = self.library / "tts"
        tts.mkdir()
        take = tts / ("a" * 64 + ".zip")
        take.write_bytes(b"take")
        manifest = self.export(include_tts=True, tts_files=[take])
        self.assertTrue(manifest["include_tts"])
        other = self.root / "other"
        result = pkg.import_package(self.package, other)
        self.assertEqual(result["tts"], 1)
        self.assertEqual((other / "tts" / take.name).read_bytes(), b"take")

    def test_missing_asset_fails_export(self):
        (self.library / (self.photo + ".jpg")).unlink()
        with self.assertRaisesRegex(ValueError, "已丢失"):
            self.export()

    def rewrite(self, mutate):
        self.export()
        with zipfile.ZipFile(self.package) as archive:
            items = {n: archive.read(n) for n in archive.namelist()}
        mutate(items)
        with zipfile.ZipFile(self.package, "w") as archive:
            for name, data in items.items():
                archive.writestr(name, data)

    def test_tampered_asset_rejected(self):
        def mutate(items):
            name = f"assets/{self.asset}.jpg"
            items[name] = b"\xff\xd8tampered!!"

        self.rewrite(mutate)
        with self.assertRaisesRegex(ValueError, "校验失败"):
            pkg.import_package(self.package, self.root / "other")

    def test_missing_file_rejected(self):
        self.rewrite(lambda items: items.pop(f"assets/{self.photo}.jpg"))
        with self.assertRaisesRegex(ValueError, "清单不一致"):
            pkg.import_package(self.package, self.root / "other")

    def test_path_traversal_rejected(self):
        def mutate(items):
            items["../evil.jpg"] = b"x"

        self.rewrite(mutate)
        with self.assertRaisesRegex(ValueError, "不允许的文件路径"):
            pkg.import_package(self.package, self.root / "other")
        self.assertFalse((self.root / "evil.jpg").exists())

    def test_newer_version_rejected(self):
        def mutate(items):
            manifest = json.loads(items["manifest.json"])
            manifest["version"] = pkg.VERSION + 1
            items["manifest.json"] = json.dumps(manifest).encode()

        self.rewrite(mutate)
        with self.assertRaisesRegex(ValueError, "更新版本"):
            pkg.import_package(self.package, self.root / "other")

    def test_unreferenced_extra_entry_rejected(self):
        def mutate(items):
            items["assets/" + "b" * 32 + ".jpg"] = b"extra"

        self.rewrite(mutate)
        with self.assertRaisesRegex(ValueError, "清单不一致"):
            pkg.import_package(self.package, self.root / "other")

    def test_manifest_hashes_match_files(self):
        manifest = self.export()
        with zipfile.ZipFile(self.package) as archive:
            for entry in manifest["assets"]:
                data = archive.read(entry["path"])
                self.assertEqual(len(data), entry["size"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])


if __name__ == "__main__":
    unittest.main()
