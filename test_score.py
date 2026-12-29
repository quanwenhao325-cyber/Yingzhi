import unittest

import numpy as np

import io
import wave

import score
import speech

MOODS5 = ["wonder", "flow", "build", "alert", "warm"]


def rms(a):
    return float(np.sqrt(np.mean(np.asarray(a, np.float64) ** 2)))


def film(music_level=100, moods=MOODS5, seconds=8):
    cuts = [round(seconds * 24 * i) for i in range(len(moods) + 1)]
    d = dict(music=True, musicLevel=music_level,
             scenes=[dict(title=f"s{i}", text="x", mood=m)
                     for i, m in enumerate(moods)])
    voice = np.zeros(round(cuts[-1] * score.SR / 24), np.float32)
    return score.mix(d, voice, cuts, 24), cuts


class ScoreArcTests(unittest.TestCase):
    def test_sections_and_intensity_arc(self):
        self.assertEqual([score.section(i, 5) for i in range(5)],
                         ["intro", "build", "build", "climax", "resolve"])
        levels = [score.intensity(i, 5) for i in range(5)]
        self.assertLess(levels[0], levels[1])
        self.assertLess(levels[1], levels[3])
        self.assertLess(levels[4], levels[3])

    def test_scene_rms_follows_arc_not_flat(self):
        a, cuts = film()
        bounds = [round(c * score.SR / 24) for c in cuts]
        levels = [rms(a[bounds[i]:bounds[i + 1]]) for i in range(5)]
        self.assertLess(levels[0], levels[1] * 0.92)   # intro under build
        self.assertLess(levels[1], levels[3] * 0.92)   # build under climax
        self.assertEqual(max(levels), levels[3])       # climax is the peak
        self.assertLess(levels[4], levels[3] * 0.9)    # resolve settles

    def test_ending_cadence_decays_to_silence(self):
        x = score.phrase("warm", score.SR * 10, 4, True, total=5)
        self.assertFalse(x[-1].any())
        self.assertLess(rms(x[-score.SR // 2:]), rms(x[score.SR * 3:score.SR * 5]) * 0.35)

    def test_no_hard_cut_between_scenes(self):
        a, cuts = film()
        mono = a.mean(axis=1)
        win = int(0.05 * score.SR)
        for c in cuts[1:-1]:
            b = round(c * score.SR / 24)
            near = [rms(mono[b + k * win:b + (k + 1) * win]) for k in range(-5, 5)]
            shoulder = rms(np.concatenate([mono[b - 25 * win:b - 5 * win],
                                           mono[b + 5 * win:b + 25 * win]]))
            # Old score faded to ~0 at every cut (ratio ~0.006).
            self.assertGreater(min(near) / shoulder, 0.12)
            jump = np.max(np.abs(np.diff(mono[b - win:b + win])))
            self.assertLess(jump, 0.08)

    def test_harmony_and_motifs_vary(self):
        self.assertGreaterEqual(len(score.MOTIFS), 4)
        self.assertEqual(len({tuple(m) for m in score.MOTIFS}), len(score.MOTIFS))
        for m in ("wonder", "flow", "warm", "space"):
            prog = score.PROGRESSIONS[m]
            self.assertNotEqual(prog["intro"], prog["climax"])
            self.assertNotEqual(prog["build"], prog["resolve"])

    def test_stereo_width_and_centered_voice(self):
        a, _ = film()
        self.assertEqual(a.shape[1], 2)
        corr = np.corrcoef(a[:, 0], a[:, 1])[0, 1]
        self.assertLess(corr, 0.97)
        self.assertGreater(rms((a[:, 0] - a[:, 1]) / 2), 0.004)
        # Music off: voice duplicated identically (centered), still stereo.
        d = dict(music=False, scenes=[dict(title="t", text="x")])
        v = np.sin(np.arange(score.SR) * 0.05).astype(np.float32) * 0.3
        out = score.mix(d, v, [0, 24], 24)
        np.testing.assert_array_equal(out[:, 0], out[:, 1])

    def test_quiet_scene_stays_silent_without_bleed(self):
        a, cuts = film(moods=["flow", "quiet", "warm"], seconds=6)
        bounds = [round(c * score.SR / 24) for c in cuts]
        self.assertFalse(a[bounds[1]:bounds[2]].any())
        self.assertTrue(a[bounds[0]:bounds[1]].any())
        self.assertTrue(a[bounds[2]:bounds[3]].any())

    def test_deterministic(self):
        x1 = score.phrase("build", score.SR * 6, 2, False, total=5, bar_offset=7)
        x2 = score.phrase("build", score.SR * 6, 2, False, total=5, bar_offset=7)
        np.testing.assert_array_equal(x1, x2)
        a1, _ = film(seconds=5)
        a2, _ = film(seconds=5)
        np.testing.assert_array_equal(a1, a2)

    def test_music_level_scales_bed(self):
        loud, _ = film(music_level=100, seconds=5)
        soft, _ = film(music_level=50, seconds=5)
        self.assertAlmostEqual(rms(soft) / rms(loud), 0.5, delta=0.03)
        silent, _ = film(music_level=0, seconds=5)
        self.assertFalse(silent.any())

    def test_raw_wav_keeps_stereo_and_mono(self):
        x = score.phrase("flow", score.SR * 2, 1, False, total=5)
        with wave.open(io.BytesIO(speech.raw_wav(x)), "rb") as w:
            self.assertEqual(w.getnchannels(), 2)
            self.assertEqual(w.getnframes(), score.SR * 2)
        with wave.open(io.BytesIO(speech.raw_wav(x[:, 0])), "rb") as w:
            self.assertEqual(w.getnchannels(), 1)

    def test_ducking_reduces_bed_under_voice(self):
        a, cuts = film(seconds=6)
        side_quiet = rms((a[:, 0] - a[:, 1]) / 2)
        d = dict(music=True, musicLevel=100,
                 scenes=[dict(title=f"s{i}", text="x", mood=m)
                         for i, m in enumerate(MOODS5)])
        t = np.arange(len(a)) / score.SR
        voice = (np.sin(2 * np.pi * 220 * t) * 0.25).astype(np.float32)
        b = score.mix(d, voice, cuts, 24)
        # Voice is centered, so the side channel is pure bed.
        self.assertLess(rms((b[:, 0] - b[:, 1]) / 2), side_quiet * 0.85)


if __name__ == "__main__":
    unittest.main()
