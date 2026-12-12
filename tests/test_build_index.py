# -*- coding: utf-8 -*-
"""build_index.py 的离线单元测试。"""

import hashlib
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_index as bi  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


class BuildIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(os.path.join(self.root, "mdtCore", "b.json"), '{"b": 2}\n')
        write(os.path.join(self.root, "mdtCore", "a.json"), '{"a": 1}\n')
        write(os.path.join(self.root, "mdtCore", ".hidden.json"), "{}")
        write(os.path.join(self.root, ".private", "x.json"), "{}")
        write(os.path.join(self.root, "scripts", "run.py"), "print(1)\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_folder_index(self):
        idx = bi.build_folder_index(os.path.join(self.root, "mdtCore"), "https://raw/x/mdtCore")
        self.assertEqual(list(idx["entries"]), ["a.json", "b.json"])
        entry = idx["entries"]["a.json"]
        self.assertEqual(entry["type"], "file")
        self.assertEqual(entry["url"], "https://raw/x/mdtCore/a.json")
        self.assertEqual(entry["size"], len('{"a": 1}\n'))
        expected = hashlib.sha256(b'{"a": 1}\n').hexdigest()
        self.assertEqual(entry["sha256"], expected)

    def test_data_folders_skips_hidden_and_non_json(self):
        from pathlib import Path
        names = [p.name for p in bi.data_folders(Path(self.root))]
        self.assertEqual(names, ["mdtCore"])

    def test_build_writes_both_indexes_and_hash_matches_bytes(self):
        from pathlib import Path
        base = "https://raw/x"
        root_index, folder_indexes = bi.build(Path(self.root), base)

        folder_file = Path(self.root) / "mdtCore" / "index.json"
        root_file = Path(self.root) / "index.json"
        self.assertTrue(folder_file.exists())
        self.assertTrue(root_file.exists())

        on_disk = folder_file.read_bytes()
        self.assertEqual(on_disk, bi.json_bytes(folder_indexes["mdtCore"]))
        folder_entry = root_index["entries"]["mdtCore"]
        self.assertEqual(folder_entry["type"], "folder")
        self.assertEqual(folder_entry["sha256"], hashlib.sha256(on_disk).hexdigest())
        self.assertEqual(folder_entry["size"], len(on_disk))
        self.assertEqual(
            folder_entry["url"],
            "https://raw/x/mdtCore/index.json",
        )
        self.assertEqual(json.loads(root_file.read_text(encoding="utf-8")), root_index)

    def test_build_is_deterministic(self):
        from pathlib import Path
        bi.build(Path(self.root), "https://raw/x")
        first = (Path(self.root) / "index.json").read_bytes(), \
            (Path(self.root) / "mdtCore" / "index.json").read_bytes()
        bi.build(Path(self.root), "https://raw/x")
        second = (Path(self.root) / "index.json").read_bytes(), \
            (Path(self.root) / "mdtCore" / "index.json").read_bytes()
        self.assertEqual(first, second)

    def test_schema_is_uniform_at_every_level(self):
        """根索引和文件夹索引必须是同一套 schema，启动器才能递归解析。"""
        from pathlib import Path
        root_index, folder_indexes = bi.build(Path(self.root), "https://raw/x", dry_run=True)

        self.assertEqual(set(root_index), {"version", "entries"})
        for idx in folder_indexes.values():
            self.assertEqual(set(idx), {"version", "entries"})

        for entry in root_index["entries"].values():
            self.assertEqual(set(entry), {"type", "url", "sha256", "size"})
            self.assertEqual(entry["type"], "folder")

        for idx in folder_indexes.values():
            for entry in idx["entries"].values():
                self.assertEqual(set(entry), {"type", "url", "sha256", "size"})
                self.assertEqual(entry["type"], "file")

    def test_dry_run_writes_nothing(self):
        from pathlib import Path
        bi.build(Path(self.root), "https://raw/x", dry_run=True)
        self.assertFalse((Path(self.root) / "index.json").exists())
        self.assertFalse((Path(self.root) / "mdtCore" / "index.json").exists())

    def test_dry_run_root_hash_still_matches(self):
        from pathlib import Path
        base = "https://raw/x"
        root_index, folder_indexes = bi.build(Path(self.root), base, dry_run=True)
        entry = root_index["entries"]["mdtCore"]
        self.assertEqual(
            entry["sha256"],
            hashlib.sha256(bi.json_bytes(folder_indexes["mdtCore"])).hexdigest(),
        )
        self.assertEqual(entry["size"], len(bi.json_bytes(folder_indexes["mdtCore"])))


if __name__ == "__main__":
    unittest.main()
