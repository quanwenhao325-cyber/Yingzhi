"""Offline checks of the actual marks → scene clock → drawing and cache path."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import tempfile

import numpy as np

import art
import cue_timeline as timeline
import film
import render
import speech


def fixture(**values):
    scene = dict(title="原理", text="折射，反射，再折射。", diagram="flow",
                 labels=["折射", "反射", "再折射"], asset="0"*32)
    scene.update(values)
    return dict(topic="彩虹", kind="notes", speaker="doubao", scenes=[scene.copy(),scene])


def track(pairs, length=10, intro=.26):
    marks = [dict(text=s,offset=round(t*1e7)) for t,s in pairs]
    text = "".join(s for _,s in pairs)
    return timeline.track(marks, [text], [0,length], intro, length, text)


class Cues(TestCase):
    def test_visible_interval_including_original_failure(self):
        d = fixture()
        for n in (156, 240, 288):
            duration = n / 24
            cue = art.scene_cue(d,1,duration)
            counts = [0,0,0]
            for i in range(n):
                if art.diagram_insert_alpha(d,1,i/n,duration,cue) == 1:
                    j, _ = timeline.step(cue,i/24)
                    if j >= 0:
                        counts[j] += 1
            self.assertGreaterEqual(min(counts)/24,.60)
            self.assertLessEqual(max(counts)-min(counts),1)
            self.assertEqual(cue["mode"],"even")

    def test_irregular_durations_follow_provider_and_not_percent(self):
        d = fixture()
        data = track([(1,"折射，"),(3,"反射，"),(7.9,"再折射。")])
        for fmt in ("16:9","9:16","1:1"):
            d["ratio"] = fmt
            cue = art.scene_cue(d,1,10,data)
            self.assertEqual(cue["mode"],"word")
            for j,t in enumerate([1.26,3.26,8.16]):
                self.assertEqual(timeline.step(cue,t-.01)[0], j-1)
                self.assertEqual(timeline.step(cue,t+.01)[0], j)
                self.assertEqual(art.diagram_insert_alpha(d,1,(t+.01)/10,10,cue),1)
            self.assertFalse(art.scene_cue(d,0,10,data)["insert"])
            self.assertFalse(art.scene_cue(d,1,5,data)["insert"])

    def test_ambiguous_marks_and_too_fast_steps(self):
        bad = timeline.track([dict(text="错",offset=1)],["原文"],[0,1],.4,1,"原文")
        self.assertEqual(bad["mode"],"estimate")
        for data in (bad,track([(0,"折射"),(.1,"反射"),(.2,"再折射")])):
            self.assertEqual(art.scene_cue(fixture(),1,10,data)["mode"],"even")
        missing = fixture(labels=["不在原文","也不在"])
        self.assertEqual(art.scene_cue(missing,1,10,bad)["mode"],"even")

    def test_spoken_rewrite_maps_back_to_original_card(self):
        d = fixture(text="当比例降到80%，会有变化。",labels=["当比例","80%","变化"])
        data = track([(0,"当比例"),(1,"降到"),(4,"百分之80"),(6,"会有"),(7,"变化")])
        cue = art.scene_cue(d,1,10,data)
        self.assertEqual(cue["number_mode"],"word")
        self.assertEqual(cue["number"],4.26)
        self.assertEqual(cue["steps"][1],4.26)
        self.assertEqual(cue["figure"],"80%")
        with patch.object(film,"txt") as draw:
            film.number_card(None,d["scenes"][1],4.25,720,1280,10,"ffffff",cue)
            draw.assert_not_called()

    def test_dictionary_rewrite_and_repeated_word(self):
        data = track([(0,"虫复"),(1,"然后"),(3,"虫复")])
        times, mode = timeline.locate(data,["重复","重复"],lambda x:x.replace("重复","虫复"))
        self.assertEqual(times,[.26,3.26])
        self.assertEqual(mode,"word")

    def test_original_phrase_timing_in_portrait_and_cache(self):
        d = fixture(phrases=[[0,"折射，"],[2,"反射，"],[7,"再折射。"]])
        d.update(speaker="original",ratio="9:16")
        audio = np.zeros(10*speech.SR,np.float32)
        with tempfile.TemporaryDirectory() as folder, patch.object(
                speech,"sentence",return_value=(audio,[])) as mock:
            args = (d,lambda *_:None,Path(folder),"revision")
            tracks, cached = [], []
            _,_,subs = render._soundtrack_cached(*args,tracks=tracks)
            render._soundtrack_cached(*args,tracks=cached)
            self.assertEqual(mock.call_count,2)
            self.assertEqual(tracks,cached)
            self.assertEqual(cached[1]["mode"],"phrase")
            self.assertAlmostEqual(subs[1][0],2.4)
            self.assertEqual(art.scene_cue(d,1,11,cached[1])["steps"],[.26,2.26,7.26])

    def test_invalid_recording_offsets_ignored(self):
        for phrases in ([[0,"别的原声"]],[[1,"甲"],[.5,"乙"]],[[0,"甲"],[9,"乙"]], [[]]):
            self.assertEqual(timeline.phrase_marks(phrases,"甲乙",5),[])

    def test_real_render_path_tracks_visible_label_and_hides_future_answer(self):
        d = fixture()
        data = track([(2,"折射，"),(4,"反射，"),(7,"再折射。")])
        cue = art.scene_cue(d,1,10,data)
        image = art.sk.Surface(320,180).makeImageSnapshot()
        for fmt in ("16:9","9:16"):
            d["ratio"] = fmt
            with patch.object(art,"txt",wraps=art.txt) as draw:
                art.draw(d,1,.30,1280,10,media=image,cue=cue)
                words = [c.args[1] for c in draw.call_args_list]
                self.assertIn("折射",words)
                self.assertNotIn("反射",words)
                self.assertNotIn("再折射",words)

    def test_manual_shift_moves_whole_diagram_and_number_not_the_original_track(self):
        d = fixture(cueShift=-.2, text="折射，反射，再折射。42度。")
        data = track([(1,"折射，"),(3,"反射，"),(7,"再折射。"),(8,"42度。")])
        original = data["starts"].copy()
        for source in (data, None):
            shifted = art.scene_cue(d, 1, 10, source)
            normal = art.scene_cue(fixture(), 1, 10, source)
            for a, b in zip(shifted["steps"], normal["steps"]):
                self.assertAlmostEqual(a, b-.2)
                self.assertAlmostEqual(art.diagram_insert_alpha(d,1,(a+.01)/10,10,shifted),1)
            if source:
                self.assertAlmostEqual(shifted["number"], 8.06)
        self.assertEqual(data["starts"], original)

    def test_manual_shift_clamps_at_edges_and_preserves_step_spacing(self):
        import story
        data = track([(.03,"折射，"),(3,"反射，"),(9.2,"再折射。")], intro=0)
        for value in (-1, 1):
            d = story.check(fixture(cueShift=value))
            cue = art.scene_cue(d,1,10,data)
            self.assertGreaterEqual(cue["steps"][0],0)
            self.assertLessEqual(cue["steps"][-1],10-timeline.MIN_STEP)
            self.assertAlmostEqual(cue["steps"][-1]-cue["steps"][0],9.17)
            self.assertGreaterEqual(cue["window"][1]-cue["steps"][-1],.6)
        for invalid in (None, False, "1", -2, 1.05, float("nan")):
            with self.assertRaises(ValueError):
                story.check(fixture(cueShift=invalid))
