# -*- coding: utf-8 -*-
"""fetch_mods.py 的离线单元测试。"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fetch_mods as fm  # noqa: E402


def entry(repo, stars, name="N", internal="i", version="1.0"):
    return {
        "repo": repo,
        "internalName": internal,
        "name": name,
        "stars": stars,
        "version": version,
        "lastUpdated": "2026-01-01T00:00:00Z",
    }


class PickTopTest(unittest.TestCase):
    def test_sorted_by_stars_and_limited(self):
        entries = [entry("a/1", 5), entry("a/2", 99), entry("a/3", 5)]
        picked = fm.pick_top(entries, limit=2)
        self.assertEqual([e["repo"] for e in picked], ["a/2", "a/1"])

    def test_tie_break_is_stable(self):
        entries = [entry("b/x", 10), entry("a/x", 10)]
        self.assertEqual([e["repo"] for e in fm.pick_top(entries, 2)], ["a/x", "b/x"])

    def test_skips_entries_without_repo(self):
        self.assertEqual(fm.pick_top([{"stars": 3}], 10), [])


class ModIdTest(unittest.TestCase):
    def test_uses_internal_name(self):
        self.assertEqual(fm.mod_id(entry("xpdustry/claj", 46, internal="claj")), "claj")

    def test_falls_back_to_repo_name(self):
        self.assertEqual(fm.mod_id(entry("a/MyMod", 1, internal="")), "mymod")


class CollectTest(unittest.TestCase):
    def test_maps_fields(self):
        e = entry("xpdustry/claj", 46, name="CLaJ", internal="claj", version="2.4.5")
        items = fm.collect([e], {}, lambda slug: "https://raw/README.md")
        self.assertEqual(items, [{
            "name": "CLaJ",
            "repo": "https://github.com/xpdustry/claj",
            "readme": "https://raw/README.md",
            "version": "2.4.5",
            "stars": 46,
            "MdtModID": "claj",
        }])

    def test_reuses_previous_readme(self):
        e = entry("a/b", 1)
        calls = []
        items = fm.collect([e], {"https://github.com/a/b": "https://old"}, calls.append)
        self.assertEqual(items[0]["readme"], "https://old")
        self.assertEqual(calls, [])

    def test_fetches_missing_readme(self):
        e = entry("a/b", 1)
        calls = []

        def fetch(slug):
            calls.append(slug)
            return "https://new"

        items = fm.collect([e], {}, fetch)
        self.assertEqual(items[0]["readme"], "https://new")
        self.assertEqual(calls, ["a/b"])


class EndToEndTest(unittest.TestCase):
    def test_writes_deterministic_index(self):
        registry = [
            entry("a/one", 10, name="One", internal="one"),
            entry("a/two", 30, name="Two", internal="two"),
            entry("a/three", 20, name="Three", internal="three"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            reg = os.path.join(tmp, "registry.json")
            with open(reg, "w", encoding="utf-8") as f:
                json.dump(registry, f)
            out = os.path.join(tmp, "out")

            with mock.patch.object(fm, "fetch_readme_urls",
                                   return_value={"a/two": "https://r/two"}):
                self.assertEqual(fm.main(["--registry", reg, "--out-dir", out, "--limit", "2"]), 0)

            path = os.path.join(out, "mods.json")
            with open(path, encoding="utf-8") as f:
                first = f.read()
            data = json.loads(first)
            self.assertEqual(data["version"], 1)
            self.assertEqual([m["MdtModID"] for m in data["mods"]], ["two", "three"])
            self.assertEqual(data["mods"][0]["readme"], "https://r/two")
            self.assertIsNone(data["mods"][1]["readme"])

            # 再跑一次：有直链的复用；没有 README 的那个会再试一次（仍无），结果逐字节一致
            with mock.patch.object(fm, "fetch_readme_urls",
                                   return_value={"a/three": None}) as m:
                self.assertEqual(fm.main(["--registry", reg, "--out-dir", out, "--limit", "2"]), 0)
            self.assertEqual(m.call_args[0][0], ["a/three"])
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), first)


if __name__ == "__main__":
    unittest.main()
