#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""根据本轮工作区的变化生成 commit message（标题 + 正文）。

在 workflow 里于 `build_index.py` 之后、`git commit` 之前运行：

    python scripts/commit_message.py > "$RUNNER_TEMP/commit_message.txt"
    git commit -F "$RUNNER_TEMP/commit_message.txt"

正文按数据文件对比 HEAD 生成：
  mdtCore/<源>.json  -> 每个分类新增 / 移除 / 更新了哪些版本
  mdtMods/mods.json  -> 新增 / 移除 / 更新了哪些 mod
  index.json         -> 是否随之重建
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_NAMES = 8

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            # 输出必须固定 UTF-8：Windows 控制台默认 GBK，重定向到文件会写坏 commit message
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def git(*args: str) -> list[str]:
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def head_json(path: str):
    proc = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def work_json(path: str):
    try:
        with open(os.path.join(ROOT, path), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _names(items: list[str]) -> str:
    items = sorted(items)
    shown = items[:MAX_NAMES]
    text = "、".join(shown)
    if len(items) > MAX_NAMES:
        text += f" 等 {len(items)} 个"
    return text


def summarize_core(old: dict | None, new: dict | None) -> str:
    """mdtCore 数据文件：按分类列出新增 / 移除 / 更新的版本。"""
    old_v = (old or {}).get("versions", {}) or {}
    new_v = (new or {}).get("versions", {}) or {}
    parts = []
    for cls in sorted(set(old_v) | set(new_v)):
        o = old_v.get(cls, {}) or {}
        n = new_v.get(cls, {}) or {}
        added = [k for k in n if k not in o]
        removed = [k for k in o if k not in n]
        changed = [k for k in n if k in o and n[k] != o[k]]
        bits = []
        if added:
            bits.append(f"新增 {_names(added)}")
        if removed:
            bits.append(f"移除 {_names(removed)}")
        if changed:
            bits.append(f"更新 {_names(changed)}")
        if bits:
            parts.append(f"{cls} " + "，".join(bits))
    if old is not None and new is not None and old.get("intro") != new.get("intro"):
        parts.append("README 简介有更新")
    return "；".join(parts) if parts else "无变化"


def summarize_mods(old: dict | None, new: dict | None) -> str:
    """mdtMods/mods.json：列出新增 / 移除 / 更新的 mod。"""
    def index(doc):
        return {m.get("repo"): m for m in ((doc or {}).get("mods") or [])
                if isinstance(m, dict) and m.get("repo")}

    o = index(old)
    n = index(new)
    added = [n[r].get("name") or r for r in n if r not in o]
    removed = [o[r].get("name") or r for r in o if r not in n]
    changed = [n[r].get("name") or r for r in n if r in o and n[r] != o[r]]
    parts = []
    if added:
        parts.append(f"新增 {_names(added)}")
    if removed:
        parts.append(f"移除 {_names(removed)}")
    if changed:
        parts.append(f"更新 {_names(changed)}")
    return "；".join(parts) if parts else "无变化"


def changed_paths() -> list[str]:
    paths = git("diff", "--name-only", "--", "mdtCore", "mdtMods", "index.json")
    paths += git("ls-files", "--others", "--exclude-standard", "--", "mdtCore", "mdtMods", "index.json")
    return sorted(set(p for p in paths if p))


def build_message(paths: list[str], timestamp: str) -> str:
    core_lines = []
    mods_lines = []
    index_changed = False

    for path in paths:
        name = os.path.basename(path)
        if name == "index.json":
            index_changed = True
            continue
        if path.startswith("mdtCore/") and path.endswith(".json"):
            summary = summarize_core(head_json(path), work_json(path))
            core_lines.append(f"- {name}：{summary}")
        elif path == "mdtMods/mods.json":
            mods_lines.append(f"- {summarize_mods(head_json(path), work_json(path))}")

    body = []
    if core_lines:
        body.append("mdtCore")
        body.extend(core_lines)
        body.append("")
    if mods_lines:
        body.append("mdtMods")
        body.extend(mods_lines)
        body.append("")
    if index_changed:
        body.append("index.json：已随数据重建")

    # 去掉尾部空行
    while body and not body[-1].strip():
        body.pop()

    title = f"chore(library): 同步资源 {timestamp}"
    if body:
        return title + "\n\n" + "\n".join(body) + "\n"
    return title + "\n"


def main() -> int:
    ts = os.environ.get("COMMIT_TIMESTAMP") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    sys.stdout.write(build_message(changed_paths(), ts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
