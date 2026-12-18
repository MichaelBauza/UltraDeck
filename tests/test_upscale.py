"""Unit tests for the upscaler's pure logic. Run: python3 -m unittest discover -s tests"""

import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py_modules"))

from ultramax import upscale  # noqa: E402


class Gain(unittest.TestCase):
    def test_native_is_no_gain(self):
        lo, hi = upscale.estimate_gain("1280x800")
        self.assertLess(hi, 1.0)  # only the FSR pass cost remains

    def test_performance_preset_hits_50_percent_band(self):
        lo, hi = upscale.estimate_gain(upscale.PRESETS["performance"]["res"][0])
        self.assertLessEqual(lo, 1.5)
        self.assertGreaterEqual(hi, 1.5)

    def test_ladder_is_monotonic(self):
        gains = [upscale.estimate_gain(upscale.PRESETS[k]["res"][0])[0] for k in upscale.LADDER]
        self.assertEqual(gains, sorted(gains))


class TargetStep(unittest.TestCase):
    def test_slow_gpu_bound_steps_down(self):
        self.assertEqual(upscale.next_level(1, 50, 98, 60)[0], 2)

    def test_slow_cpu_bound_stays(self):
        lvl, why = upscale.next_level(1, 50, 60, 60)
        self.assertEqual(lvl, 1)
        self.assertIn("CPU-bound", why)

    def test_headroom_steps_up(self):
        self.assertEqual(upscale.next_level(2, 60, 55, 60)[0], 1)

    def test_bounds(self):
        self.assertEqual(upscale.next_level(3, 20, 99, 60)[0], 3)
        self.assertEqual(upscale.next_level(0, 90, 30, 60)[0], 0)

    def test_no_data(self):
        self.assertEqual(upscale.next_level(1, None, None, 60)[0], 1)


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = upscale.UpscaleStore(os.path.join(self.dir, "u.json"))

    def test_disabled_means_no_plan(self):
        self.assertEqual(self.store.plan(570)["action"], "none")

    def test_apply_then_restore_cycle(self):
        s = self.store
        s.data["enabled"] = True
        p = s.plan(570)
        self.assertEqual(p["action"], "apply")
        self.assertEqual(p["preset"], "performance")
        self.assertFalse(p["have_originals"])
        s.record_applied(570, {"originals": {"res": "Default", "filter": 1}, "res": "960x600"})
        # originals are only captured on first touch
        s.record_applied(570, {"originals": {"res": "960x600", "filter": 3}, "res": "960x600"})
        self.assertEqual(s.game(570)["originals"]["res"], "Default")
        s.data["enabled"] = False
        r = s.plan(570)
        self.assertEqual(r["action"], "restore")
        self.assertEqual(r["originals"]["filter"], 1)
        s.record_applied(570, {"restored": True})
        self.assertEqual(s.plan(570)["action"], "none")
        # persisted
        self.assertNotIn("originals", upscale.UpscaleStore(s.path).game(570))

    def test_game_override_and_target_mode(self):
        s = self.store
        s.data["enabled"] = True
        g = s.game(10)
        g["mode"] = "target"
        g["level"] = 3
        self.assertEqual(s.plan(10)["preset"], "ultra")
        g["mode"] = "off"
        self.assertEqual(s.plan(10)["action"], "none")

    def test_measured_gain(self):
        s = self.store
        for _ in range(60):
            s.add_sample(5, "native", 30, 25, 99, 1000)
            s.add_sample(5, "performance", 45, 38, 99, 900)
        m = {x["key"]: x for x in s.measured(5)}
        self.assertEqual(m["performance"]["gain"], 1.5)
        self.assertEqual(m["native"]["gain"], 1.0)


class Recorder(unittest.TestCase):
    def test_session_end_steps_target_level(self):
        d = tempfile.mkdtemp()
        store = upscale.UpscaleStore(os.path.join(d, "u.json"))
        store.data["enabled"] = True
        g = store.game(7)
        g["mode"] = "target"
        g["target"] = 60
        g["level"] = 1
        rec = upscale.SessionRecorder(store, None, None, lambda: 7)
        rec.session = {"app": 7, "key": "balanced", "fps": [48.0] * 200, "gpu": [99.0] * 200, "t0": 0}
        rec._end_session()
        self.assertEqual(store.game(7)["level"], 2)

    def test_short_session_ignored(self):
        d = tempfile.mkdtemp()
        store = upscale.UpscaleStore(os.path.join(d, "u.json"))
        store.data["enabled"] = True
        store.game(7)["mode"] = "target"
        rec = upscale.SessionRecorder(store, None, None, lambda: 7)
        rec.session = {"app": 7, "key": "balanced", "fps": [10.0] * 50, "gpu": [99.0] * 50, "t0": 0}
        rec._end_session()
        self.assertEqual(store.game(7)["level"], upscale.LADDER.index("balanced"))


class RenderVerdict(unittest.TestCase):
    def test_ok_when_game_renders_low(self):
        st, _ = upscale.render_verdict("960x600", {"window": (960, 600), "output": (960, 600)})
        self.assertEqual(st, "ok")

    def test_game_ignores_output_size(self):
        st, msg = upscale.render_verdict("960x600", {"window": (1280, 800), "output": (960, 600)})
        self.assertEqual(st, "game_ignores")
        self.assertIn("Borderless", msg)

    def test_override_not_applied(self):
        st, msg = upscale.render_verdict("960x600", {"window": (1280, 800), "output": (1280, 800)})
        self.assertEqual(st, "not_applied")
        self.assertIn("internal and external", msg)

    def test_unknown_and_native(self):
        self.assertEqual(upscale.render_verdict("960x600", None)[0], "unknown")
        self.assertEqual(upscale.render_verdict(None, None)[0], "native")

    def test_internal_original_saved_once(self):
        d = tempfile.mkdtemp()
        s = upscale.UpscaleStore(os.path.join(d, "u.json"))
        s.data["enabled"] = True
        s.record_applied(1, {"originals": {"res": "Default"}, "res": "960x600", "internal_original": False})
        s.record_applied(1, {"res": "960x600", "internal_original": True})
        self.assertIs(s.game(1)["originals"]["internalOverride"], False)


class Effect(unittest.TestCase):
    def rows(self, nat, cur, mins=5):
        return [{"key": "native", "fps": nat, "minutes": mins}, {"key": "performance", "fps": cur, "minutes": mins}]

    def test_helps(self):
        self.assertEqual(upscale.effect_verdict(self.rows(40, 58), "performance")[0], "helps")

    def test_no_effect_recommends_ingame_upscaler(self):
        st, msg = upscale.effect_verdict(self.rows(40, 40.5), "performance")
        self.assertEqual(st, "no_effect")
        self.assertIn("own upscaler", msg)

    def test_slower(self):
        self.assertEqual(upscale.effect_verdict(self.rows(40, 37), "performance")[0], "slower")

    def test_not_enough_data(self):
        self.assertEqual(upscale.effect_verdict(self.rows(40, 37, mins=1), "performance")[0], "none")
        self.assertEqual(upscale.effect_verdict(self.rows(40, 37), None)[0], "none")

    def test_reset(self):
        d = tempfile.mkdtemp()
        s = upscale.UpscaleStore(os.path.join(d, "u.json"))
        s.add_sample(3, "native", 40, 30, 99, 900)
        s.reset_stats(3)
        self.assertEqual(s.game(3)["stats"], {})


class X11(unittest.TestCase):
    def test_no_gamescope_is_harmless(self):
        # In CI there is no gamescope: reads return None, writes return False, nothing raises.
        os.environ.pop("DISPLAY", None)
        self.assertIn(upscale.live_scaler(), (None, {"filter": None, "sharpness": None, "focused_app": None}))


if __name__ == "__main__":
    unittest.main()
