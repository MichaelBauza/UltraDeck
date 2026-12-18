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


class Detect(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.home = tempfile.mkdtemp()
        self._home, fg.HOME = fg.HOME, self.home

    def tearDown(self):
        fg.HOME = self._home

    def _layer(self, name, body):
        d = os.path.join(self.home, ".local/share/vulkan/implicit_layer.d")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name), "w") as f:
            f.write(body)

    def test_v2_layer_name(self):
        self._layer("VkLayer_LSFGVK_frame_generation.json", "{}")
        self.assertTrue(fg.find_layer().endswith("VkLayer_LSFGVK_frame_generation.json"))

    def test_legacy_layer_name(self):
        self._layer("VkLayer_LS_frame_generation.json", '{"layer": {"name": "VK_LAYER_LS_frame_generation"}}')
        self.assertIsNotNone(fg.find_layer())

    def test_unrelated_layer_ignored(self):
        self._layer("MangoHud.x86_64.json", '{"layer": {"name": "VK_LAYER_MANGOHUD_overlay"}}')
        self.assertIsNone(fg.find_layer())
        self.assertIn(os.path.join(self.home, ".local/share/vulkan/implicit_layer.d"), fg.CHECKED)

    def test_plugin_by_manifest(self):
        d = os.path.join(self.home, "homebrew/plugins/SomeFolder")
        os.makedirs(d)
        with open(os.path.join(d, "plugin.json"), "w") as f:
            f.write('{"name": "Lossless Scaling", "publish": {"tags": ["lsfg"]}}')
        self.assertEqual(fg.decky_lsfg_plugin(), "SomeFolder")

    def test_v1_config_gets_game_tables(self):
        text = fg.merge_conf("version = 1\n[global]\n", fg.render_block(GAMES, version=1))
        d = tomllib.loads(text)
        self.assertEqual(d["game"][0]["exe"], "RoadCraft.exe")
        self.assertNotIn("profile", d)
        self.assertEqual(fg.conf_version(text), 1)


if __name__ == "__main__":
    unittest.main()
