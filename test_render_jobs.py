import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

import render_jobs
from render_jobs import JobStore, RenderCancelled, revision, summary

KEY = "a" * 32
KEY2 = "b" * 32


def project(text="极光是高空大气的发光现象。"):
    return {
        "kind": "notes",
        "topic": "极光",
        "speaker": "mute",
        "width": 1280,
        "scenes": [{"title": "极光", "text": text}],
    }


def job(key=KEY, status="running", **extra):
    return {
        "id": key,
        "status": status,
        "progress": 42,
        "message": "绘制动画 · 2/5",
        "topic": "极光",
        "revision": revision(project()),
        "project": project(),
        "created": time.time(),
        "updated": time.time(),
        **extra,
    }


class RenderJobs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = JobStore(Path(self.tmp.name) / ".library")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_load_roundtrip_and_summary(self):
        self.store.save(job())
        loaded = self.store.load(KEY)
        self.assertEqual(loaded["status"], "running")
        self.assertEqual(loaded["project"]["topic"], "极光")
        self.assertNotIn("project", summary(loaded))
        # atomic write leaves no temp file behind
        self.assertEqual(list(self.store.jobs_dir.glob("*.tmp")), [])

    def test_corrupt_record_is_tolerated(self):
        self.store.jobs_dir.mkdir(parents=True)
        (self.store.jobs_dir / (KEY + ".json")).write_text("{broken", encoding="utf-8")
        (self.store.jobs_dir / (KEY2 + ".json")).write_text(
            json.dumps(job(KEY2, status="done")), encoding="utf-8"
        )
        self.assertIsNone(self.store.load(KEY))
        self.assertEqual([j["id"] for j in self.store.list()], [KEY2])
        self.assertEqual(self.store.recover(), [])

    def test_recover_marks_running_interrupted_only(self):
        self.store.save(job(KEY, status="running"))
        self.store.save(job(KEY2, status="done", progress=100))
        recovered = self.store.recover()
        self.assertEqual([j["id"] for j in recovered], [KEY])
        self.assertEqual(self.store.load(KEY)["status"], "interrupted")
        self.assertIn("可继续", self.store.load(KEY)["message"])
        self.assertEqual(self.store.load(KEY2)["status"], "done")
        # project snapshot survives for one-click resume
        self.assertEqual(self.store.load(KEY)["project"]["scenes"][0]["title"], "极光")

    def test_revision_isolates_content_changes(self):
        base = revision(project())
        self.assertEqual(base, revision(project()))
        self.assertNotEqual(base, revision(project("改过的旁白。")))
        changed = project()
        changed["width"] = 1920
        self.assertNotEqual(base, revision(changed))
        # volatile fields do not invalidate the cache
        volatile = project()
        volatile.update(movie=KEY, cuts=[0, 3.5], sources=[{"title": "x"}])
        self.assertEqual(base, revision(volatile))
        self.assertNotEqual(
            self.store.cache_dir(base), self.store.cache_dir(revision(changed))
        )

    def test_prune_cache_keeps_recent_and_protected(self):
        revs = []
        for i in range(7):
            rev = "%032x" % i
            folder = self.store.cache_dir(rev)
            (folder / "part.mp4").write_bytes(b"x")
            revs.append(rev)
            time.sleep(0.01)
        removed = self.store.prune_cache(keep=3, protected={revs[0]})
        self.assertNotIn(revs[0], removed)  # protected oldest survives
        remaining = {p.name for p in self.store.cache_root.iterdir()}
        self.assertIn(revs[0], remaining)
        self.assertIn(revs[-1], remaining)
        self.assertEqual(len(remaining), 4)  # 3 recent + 1 protected

    def test_cancelled_pipeline_raises_and_keeps_cache(self):
        import render

        cache = self.store.cache_dir(revision(project()))
        with patch.object(render, "soundtrack", return_value=(__import__("numpy").zeros(44100, dtype="float32"), [0, 24], [(0.0, 1.0, "极光")])) as _:
            with self.assertRaises(RenderCancelled):
                render.generate(
                    project(),
                    Path(self.tmp.name) / "out.mp4",
                    cache=cache,
                    revision=revision(project()),
                    cancelled=lambda: True,
                )
        self.assertTrue(cache.is_dir())

    def test_generate_cancel_during_picture(self):
        import numpy as np
        import render

        cache = self.store.cache_dir(revision(project()))
        state = {"cancel": False}

        def fake_stage(scene, picture, seconds, *args, **kwargs):
            # first chunk finishes, then the user cancels
            kwargs["check"](0)
            state["cancel"] = True
            kwargs["check"](24)
            raise AssertionError("check should have raised")

        with (
            patch.object(
                render,
                "soundtrack",
                return_value=(np.zeros(44100, dtype=np.float32), [0, 48], [(0.0, 2.0, "极光")]),
            ),
            patch.object(render.stage, "render", side_effect=fake_stage),
        ):
            with self.assertRaises(RenderCancelled):
                render.generate(
                    project(),
                    Path(self.tmp.name) / "out.mp4",
                    cache=cache,
                    revision=revision(project()),
                    cancelled=lambda: state["cancel"],
                )


if __name__ == "__main__":
    unittest.main()
