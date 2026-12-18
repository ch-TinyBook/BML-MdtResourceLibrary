# -*- coding: utf-8 -*-
"""commit_message.py 的离线单元测试。"""

import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import commit_message as cm  # noqa: E402


def core(versions, intro="readme"):
    return {"intro": intro, "versions": versions}


def release(name, time):
    return {"name": name, "time": time, "assets": {}}


class SummarizeCoreTest(unittest.TestCase):
    def test_added_removed_changed(self):
        old = core({"v8": {"160.8": release("160.8", "2026-11-01"), "160.7": release("160.7", "2026-10-01")}})
        new = core({"v8": {"160.9": release("160.9", "2026-12-01"), "160.8": release("160.8", "2026-11-02")}})
        text = cm.summarize_core(old, new)
        self.assertIn("v8", text)
        self.assertIn("新增 160.9", text)
        self.assertIn("移除 160.7", text)
        self.assertIn("更新 160.8", text)

    def test_new_file(self):
        new = core({"v8": {"160.9": release("160.9", "2026-12-01")}})
        self.assertIn("新增 160.9", cm.summarize_core(None, new))

    def test_no_change(self):
        d = core({"v8": {"160.8": release("160.8", "2026-11-01")}})
        self.assertEqual(cm.summarize_core(d, d), "无变化")

    def test_intro_changed(self):
        d = core({"v8": {"160.8": release("160.8", "2026-11-01")}})
        e = core({"v8": {"160.8": release("160.8", "2026-11-01")}}, intro="new")
        self.assertIn("README", cm.summarize_core(d, e))


class SummarizeModsTest(unittest.TestCase):
    def test_added_removed_changed(self):
        old = {"mods": [{"repo": "a/1", "name": "One", "stars": 1},
                        {"repo": "a/2", "name": "Two", "stars": 2}]}
        new = {"mods": [{"repo": "a/1", "name": "One", "stars": 9},
                        {"repo": "a/3", "name": "Three", "stars": 3}]}
        text = cm.summarize_mods(old, new)
        self.assertIn("新增 Three", text)
        self.assertIn("移除 Two", text)
        self.assertIn("更新 One", text)

    def test_no_change(self):
        d = {"mods": [{"repo": "a/1", "name": "One", "stars": 1}]}
        self.assertEqual(cm.summarize_mods(d, d), "无变化")


class BuildMessageTest(unittest.TestCase):
    def test_title_and_body(self):
        old = {
            "mdtCore/origin.json": core({"v8": {"160.8": release("160.8", "2026-11-01")}}),
            "mdtMods/mods.json": {"mods": [{"repo": "a/1", "name": "One", "stars": 1}]},
        }
        new = {
            "mdtCore/origin.json": core({"v8": {"160.9": release("160.9", "2026-12-01")}}),
            "mdtMods/mods.json": {"mods": [{"repo": "a/1", "name": "One", "stars": 2}]},
        }
        paths = ["mdtCore/origin.json", "mdtMods/mods.json", "index.json", "mdtCore/index.json"]
        with mock.patch.object(cm, "head_json", side_effect=lambda p: old.get(p)), \
                mock.patch.object(cm, "work_json", side_effect=lambda p: new.get(p)):
            msg = cm.build_message(paths, "2026-12-18T09:30:00Z")

        lines = msg.splitlines()
        self.assertEqual(lines[0], "chore(library): 同步资源 2026-12-18T09:30:00Z")
        self.assertIn("mdtCore", lines)
        self.assertTrue(any("origin.json" in l and "新增 160.9" in l for l in lines))
        self.assertIn("mdtMods", lines)
        self.assertTrue(any("更新 One" in l for l in lines))
        self.assertTrue(any("index.json" in l for l in lines))

    def test_title_only_when_no_body(self):
        with mock.patch.object(cm, "head_json", return_value=None), \
                mock.patch.object(cm, "work_json", return_value=None):
            msg = cm.build_message([], "2026-12-18T09:30:00Z")
        self.assertEqual(msg, "chore(library): 同步资源 2026-12-18T09:30:00Z\n")


if __name__ == "__main__":
    unittest.main()
