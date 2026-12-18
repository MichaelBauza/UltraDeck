"""Unit tests for lsfg-vk config handling. Run: python3 -m unittest discover -s tests"""

import os
import sys
import tomllib
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py_modules"))

from ultramax import framegen as fg  # noqa: E402

GAMES = {"2475040": {"exe": "RoadCraft.exe", "multiplier": 2, "flow_scale": 0.8, "performance_mode": True,
                     "name": 'Road "Craft"'}}


class Conf(unittest.TestCase):
    def test_new_file_is_valid_toml(self):
        text = fg.merge_conf("", fg.render_block(GAMES), dll="/x/Lossless Scaling/Lossless.dll")
        d = tomllib.loads(text)
        self.assertEqual(d["version"], 2)
        self.assertTrue(d["global"]["allow_fp16"])
        self.assertEqual(d["global"]["dll"], "/x/Lossless Scaling/Lossless.dll")
        p = d["profile"][0]
        self.assertEqual(p["active_in"], ["RoadCraft.exe"])
        self.assertEqual(p["multiplier"], 2)
        self.assertAlmostEqual(p["flow_scale"], 0.8)
        self.assertIn('Road "Craft"', p["name"])

    def test_user_content_kept_and_block_replaced(self):
        user = 'version = 2\n\n[global]\nallow_fp16 = false\n\n[[profile]]\nname = "mine"\nactive_in = ["mpv"]\nmultiplier = 3\n'
        once = fg.merge_conf(user, fg.render_block(GAMES))
        changed = dict(GAMES)
        changed["2475040"] = {**GAMES["2475040"], "multiplier": 4}
        twice = fg.merge_conf(once, fg.render_block(changed))
        d = tomllib.loads(twice)
        self.assertFalse(d["global"]["allow_fp16"])
        self.assertEqual([p["name"] for p in d["profile"]][0], "mine")
        self.assertEqual(len(d["profile"]), 2)
        self.assertEqual(d["profile"][1]["multiplier"], 4)
        self.assertEqual(twice.count(fg.BEGIN), 1)

    def test_empty_block_keeps_file_valid(self):
        user = 'version = 2\n[global]\n'
        d = tomllib.loads(fg.merge_conf(user, fg.render_block({})))
        self.assertNotIn("profile", d)

    def test_game_without_exe_skipped(self):
        self.assertNotIn("[[profile]]", fg.render_block({"1": {"exe": None}}))


if __name__ == "__main__":
    unittest.main()
