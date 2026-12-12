#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成统一格式的 index.json，给启动器用 raw 直链 + SHA-256 逐层校验。

为什么要有这层：启动器不能依赖 GitHub API（限流、被墙、匿名 60 次/小时），
只能直接 GET raw 地址。于是把「有哪些东西、各自 hash 是多少」预先写成索引。

每一层都是同一个 schema，所以启动器用同一段递归代码就能走完：

    {
      "version": 1,
      "entries": {
        "<名字>": {
          "type": "folder" | "file",
          "url": "<raw 直链>",
          "sha256": "<内容的 SHA-256>",
          "size": <字节数>
        }
      }
    }

    仓库根 /
    ├── index.json          # entries: mdtCore / mdtMods …（type=folder，url 指向下一层 index.json）
    ├── mdtCore/
    │   ├── index.json      # entries: origin.json / mindustryx.json / …（type=file）
    │   └── *.json
    └── mdtMods/
        ├── index.json
        └── mods.json

启动器流程（可递归复用）：
    index = GET 某个 index_url
    校验 sha256
    for name, entry in index.entries:
        data = 按需 GET entry.url，校验 sha256
        if entry.type == "folder": 把 data 当成新的 index 继续递归
        else: 这就是数据文件

索引是确定性的（只有 type / url / sha256 / size），内容不变就不产生 diff。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent

VERSION = 1

# raw 直链的仓库地址；仓库改名或换分支时用环境变量覆盖
DEFAULT_REPO = "ch-TinyBook/BML-MdtResourceLibrary"
DEFAULT_BRANCH = "main"

IGNORED_DIRS = {"node_modules", "__pycache__", "build", "dist", ".venv", "venv"}


for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(errors="replace")
        except Exception:
            pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def is_data_file(path: Path) -> bool:
    """数据文件：非隐藏 .json，排除索引自身。"""
    return (
        path.is_file()
        and path.suffix == ".json"
        and path.name != "index.json"
        and not path.name.startswith(".")
    )


def build_folder_index(folder, base_url: str) -> dict:
    """一个文件夹的 index.json：目录内每个数据文件一个 entry。"""
    folder = Path(folder)
    entries = {}
    for p in sorted(folder.iterdir(), key=lambda x: x.name):
        if not is_data_file(p):
            continue
        entries[p.name] = {
            "type": "file",
            "url": f"{base_url}/{quote(p.name)}",
            "sha256": sha256_file(p),
            "size": p.stat().st_size,
        }
    return {"version": VERSION, "entries": entries}


def data_folders(root: Path) -> list[Path]:
    """根目录下一层里，含数据文件的文件夹（跳过隐藏目录与构建目录）。"""
    out = []
    for d in sorted(root.iterdir(), key=lambda x: x.name):
        if not d.is_dir() or d.name.startswith(".") or d.name in IGNORED_DIRS:
            continue
        if any(is_data_file(p) for p in d.iterdir()):
            out.append(d)
    return out


def json_bytes(data: dict) -> bytes:
    """索引落盘用的规范字节：root 索引里的 hash 必须与文件字节完全一致。"""
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def build_root_index(folders: list[Path], base_url: str, folder_indexes: dict) -> dict:
    """根 index.json：每个子文件夹一个 entry，指向它在下一层的 index.json。"""
    entries = {}
    for d in folders:
        data = json_bytes(folder_indexes[d.name])
        entries[d.name] = {
            "type": "folder",
            "url": f"{base_url}/{quote(d.name)}/index.json",
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        }
    return {"version": VERSION, "entries": entries}


def write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(json_bytes(data))
    os.replace(tmp, path)


def default_base_url(repo: str, branch: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{branch}"


def build(root: Path, base_url: str, dry_run: bool = False) -> tuple[dict, dict]:
    """重建所有索引，返回 (根索引, {文件夹名: 文件夹索引})。"""
    root = Path(root)
    folders = data_folders(root)
    folder_indexes = {}
    for d in folders:
        idx = build_folder_index(d, f"{base_url}/{quote(d.name)}")
        folder_indexes[d.name] = idx
        if not dry_run:
            write_json(d / "index.json", idx)
        print(f"[{d.name}] {len(idx['entries'])} 个文件 -> {d / 'index.json'}", flush=True)

    root_index = build_root_index(folders, base_url, folder_indexes)
    if not dry_run:
        write_json(root / "index.json", root_index)
    print(f"[root] {len(root_index['entries'])} 个文件夹 -> {root / 'index.json'}", flush=True)
    return root_index, folder_indexes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成 raw 直链 + SHA-256 的 index.json")
    ap.add_argument("--root", default=str(ROOT), help="仓库根目录")
    ap.add_argument("--repo", default=os.environ.get("MDTCORE_REPO", DEFAULT_REPO),
                    help=f"raw 直链所用仓库，默认 {DEFAULT_REPO}")
    ap.add_argument("--branch", default=os.environ.get("MDTCORE_BRANCH", DEFAULT_BRANCH),
                    help=f"raw 直链所用分支，默认 {DEFAULT_BRANCH}")
    ap.add_argument("--base-url", default=os.environ.get("MDTCORE_RAW_BASE"),
                    help="直接指定 raw 根地址（覆盖 --repo/--branch）")
    ap.add_argument("--dry-run", action="store_true", help="只计算，不写文件")
    args = ap.parse_args(argv)

    base = (args.base_url or default_base_url(args.repo, args.branch)).rstrip("/")
    print(f"raw base: {base}", flush=True)
    root_index, _ = build(Path(args.root), base, dry_run=args.dry_run)
    if args.dry_run:
        print(json.dumps(root_index, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
