"""End-to-end smoke test: offline project -> render -> probe the MP4.

Guards the core export chain (soundtrack, frame drawing, FFmpeg mux)
without network or paid services: two muted scenes at 720p, about
five seconds. Runs in CI on every push/PR and locally via unittest.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import imageio_ffmpeg

import render


def probe(path):
    """Return (duration_seconds, [(kind, codec), ...]) via ffmpeg -i.

    imageio-ffmpeg ships ffmpeg but not ffprobe, so parse its banner.
    """
    result = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)],
        capture_output=True,
        text=True,
    )
    banner = result.stderr
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", banner)
    if not match:
        raise AssertionError(f"无法解析成片时长：{banner[-500:]}")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    streams = re.findall(r"Stream #\d+:\d+.*?: (Video|Audio): (\w+)", banner)
    return duration, [(kind.lower(), codec) for kind, codec in streams]


class SmokeE2E(unittest.TestCase):
    def test_offline_render_produces_playable_mp4(self):
        project = {
            "kind": "notes",
            "topic": "冒烟测试",
            "voice": False,  # muted: no TTS engine, no network, no cost
            "chime": False,
            "width": 1280,
            "scenes": [
                {"title": "极光", "text": "极光是高空大气的发光现象。"},
                {"title": "成因", "text": "太阳风粒子撞击大气，激发气体发光。"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "smoke.mp4"
            cuts = render.generate(project, output)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 10_000)
            # sidecar exports ride along with the render
            self.assertTrue(output.with_suffix(".srt").is_file())
            self.assertTrue(output.with_suffix(".m4a").is_file())

            duration, streams = probe(output)
            self.assertIn(("video", "h264"), streams)
            self.assertIn(("audio", "aac"), streams)
            # two scenes, each at least 2.25s by design
            self.assertGreaterEqual(duration, 4.0)
            self.assertLessEqual(duration, 8.0)
            self.assertAlmostEqual(duration, cuts[-1], delta=0.5)


if __name__ == "__main__":
    unittest.main()
