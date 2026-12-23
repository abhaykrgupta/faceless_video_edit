"""Unit tests for core/timing.py -- shot planning, image pace, warnings.
Run with: python3 -m unittest tests.test_timing -v
"""
import unittest

from core.profiles import load_profile
from core.timing import (
    max_shot_for_scene, plan_shots_for_scene, plan_video,
    MIN_SHOT_SECONDS, MAX_SHOTS_PER_IMAGE, SHORT_WINDOW_SECONDS,
)

PROFILE_NAMES = ["emotional", "mystery", "pets", "motivational", "facts"]
TIMELINE_LENGTHS = [15, 60, 180, 420, 600]  # 15s, 60s, 3min, 7min, 10min


class TestMaxShotForLength(unittest.TestCase):
    """Profile.max_shot_for(): <=90s short, >=180s long, interpolated between."""

    def test_all_profiles_all_timelines(self):
        for name in PROFILE_NAMES:
            profile = load_profile(name)
            short = profile.max_shot_seconds["short"]
            long_ = profile.max_shot_seconds["long"]
            for length in TIMELINE_LENGTHS:
                value = profile.max_shot_for(length)
                with self.subTest(profile=name, length=length):
                    if length <= 90:
                        self.assertAlmostEqual(value, short)
                    elif length >= 180:
                        self.assertAlmostEqual(value, long_)
                    else:
                        self.assertGreater(value, short)
                        self.assertLess(value, long_)

    def test_interpolation_midpoint(self):
        profile = load_profile("facts")  # short=2.0, long=2.8
        mid = profile.max_shot_for(135)  # halfway between 90 and 180
        self.assertAlmostEqual(mid, 2.4)

    def test_interpolation_exact_boundaries(self):
        profile = load_profile("mystery")
        self.assertAlmostEqual(profile.max_shot_for(90), profile.max_shot_seconds["short"])
        self.assertAlmostEqual(profile.max_shot_for(180), profile.max_shot_seconds["long"])


class TestMaxShotForScene(unittest.TestCase):
    """First 15s of the video always uses 'short', regardless of total length."""

    def test_first_15s_forces_short_even_in_long_video(self):
        profile = load_profile("facts")
        value = max_shot_for_scene(profile, scene_start=5.0, total_video_seconds=600, pace="fast")
        self.assertAlmostEqual(value, profile.max_shot_seconds["short"])

    def test_after_15s_uses_length_based_value(self):
        profile = load_profile("facts")
        value = max_shot_for_scene(profile, scene_start=20.0, total_video_seconds=600, pace="fast")
        self.assertAlmostEqual(value, profile.max_shot_seconds["long"])

    def test_exactly_at_15s_boundary_is_not_short(self):
        profile = load_profile("mystery")
        value = max_shot_for_scene(profile, scene_start=SHORT_WINDOW_SECONDS, total_video_seconds=30, pace="fast")
        self.assertAlmostEqual(value, profile.max_shot_for(30))

    def test_pace_multipliers(self):
        profile = load_profile("pets")
        base = max_shot_for_scene(profile, scene_start=50.0, total_video_seconds=60, pace="fast")
        normal = max_shot_for_scene(profile, scene_start=50.0, total_video_seconds=60, pace="normal")
        slow = max_shot_for_scene(profile, scene_start=50.0, total_video_seconds=60, pace="slow")
        self.assertAlmostEqual(normal, base * 1.3)
        self.assertAlmostEqual(slow, base * 1.7)

    def test_unknown_pace_raises(self):
        profile = load_profile("pets")
        with self.assertRaises(ValueError):
            max_shot_for_scene(profile, 0.0, 60, pace="ludicrous")


class TestPlanShotsForScene(unittest.TestCase):
    def test_short_scene_single_shot_no_boundaries(self):
        boundaries, warn = plan_shots_for_scene(1.0, [], max_shot=3.0)
        self.assertEqual(boundaries, [])
        self.assertFalse(warn)

    def test_two_shots_no_words_even_split(self):
        boundaries, warn = plan_shots_for_scene(6.0, [], max_shot=3.0)
        self.assertEqual(len(boundaries), 1)
        self.assertAlmostEqual(boundaries[0], 3.0)
        self.assertFalse(warn)

    def test_boundary_snaps_to_nearest_word_end(self):
        words = [
            {"text": "a", "start": 0.0, "end": 1.0},
            {"text": "b", "start": 1.0, "end": 2.9},  # ideal boundary at 3.0 -> snaps here
            {"text": "c", "start": 2.9, "end": 4.0},
            {"text": "d", "start": 4.0, "end": 6.0},
        ]
        boundaries, _ = plan_shots_for_scene(6.0, words, max_shot=3.0)
        self.assertEqual(len(boundaries), 1)
        self.assertAlmostEqual(boundaries[0], 2.9)

    def test_caps_at_max_shots_and_warns(self):
        # 20s scene, max_shot=2.0 -> raw_shots=10 -> capped to 3, warning raised
        boundaries, warn = plan_shots_for_scene(20.0, [], max_shot=2.0)
        self.assertEqual(len(boundaries), MAX_SHOTS_PER_IMAGE - 1)
        self.assertTrue(warn)

    def test_no_shot_under_minimum(self):
        # 3s scene, max_shot=1.0 -> raw_shots=3, but 3/3=1.0s < MIN_SHOT_SECONDS -> reduce
        boundaries, warn = plan_shots_for_scene(3.0, [], max_shot=1.0)
        shots = len(boundaries) + 1
        self.assertGreaterEqual(3.0 / shots, MIN_SHOT_SECONDS - 1e-9)
        self.assertFalse(warn)

    def test_zero_duration_scene(self):
        boundaries, warn = plan_shots_for_scene(0.0, [], max_shot=3.0)
        self.assertEqual(boundaries, [])
        self.assertFalse(warn)


class TestPlanVideo(unittest.TestCase):
    def test_total_video_seconds_includes_pauses(self):
        profile = load_profile("mystery")  # pause = 0.5
        scenes = [{"duration": 5.0, "words": []}, {"duration": 3.0, "words": []}, {"duration": 2.0, "words": []}]
        plan = plan_video(scenes, profile, pace="fast")
        self.assertAlmostEqual(plan["total_video_seconds"], 5.0 + 3.0 + 2.0 + 2 * 0.5)

    def test_scene_start_accumulates_with_pauses(self):
        profile = load_profile("mystery")
        scenes = [{"duration": 5.0, "words": []}, {"duration": 3.0, "words": []}]
        plan = plan_video(scenes, profile, pace="fast")
        self.assertAlmostEqual(plan["scenes"][0]["scene_start"], 0.0)
        self.assertAlmostEqual(plan["scenes"][1]["scene_start"], 5.5)

    def test_warning_has_1_indexed_scene_number(self):
        profile = load_profile("facts")  # short max_shot = 2.0
        scenes = [{"duration": 1.0, "words": []}, {"duration": 20.0, "words": []}]
        plan = plan_video(scenes, profile, pace="fast")
        self.assertEqual(len(plan["warnings"]), 1)
        self.assertTrue(plan["warnings"][0].startswith("Scene 2 "))

    def test_no_warnings_for_well_covered_video(self):
        profile = load_profile("emotional")
        scenes = [{"duration": 4.0, "words": []}, {"duration": 3.0, "words": []}]
        plan = plan_video(scenes, profile, pace="fast")
        self.assertEqual(plan["warnings"], [])

    def test_all_five_timeline_lengths_via_repeated_scenes(self):
        """Builds scene lists whose total (with pauses) lands near each of the 5
        target timelines, and checks plan_video runs without error and produces a
        sane shot count."""
        for name in PROFILE_NAMES:
            profile = load_profile(name)
            for target in TIMELINE_LENGTHS:
                scene_len = 4.0
                pause = profile.pause_between_scenes
                n = max(1, round((target) / (scene_len + pause)))
                scenes = [{"duration": scene_len, "words": []} for _ in range(n)]
                plan = plan_video(scenes, profile, pace="fast")
                with self.subTest(profile=name, target=target):
                    self.assertGreater(plan["total_video_seconds"], 0)
                    for sc in plan["scenes"]:
                        shots = len(sc["shot_boundaries"]) + 1
                        self.assertGreaterEqual(shots, 1)
                        self.assertLessEqual(shots, MAX_SHOTS_PER_IMAGE)


if __name__ == "__main__":
    unittest.main()
