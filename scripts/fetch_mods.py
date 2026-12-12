#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 mdtMods/mods.json —— 启动器 mods 首页用的 mod 索引。

数据源是 Mindustry 游戏内 mod 浏览器同款的官方索引
[Anuken/MindustryMods](https://github.com/Anuken/MindustryMods)：
它已经筛过「有 mod.hjson / 有 mindustry-mod topic / 有 release」，每 2 小时自动更新。

取 star 前 500（50 × 10）。每个 mod 只存启动器需要的字段：

    name      显示名称
    repo      仓库地址（完整 URL）
    readme    README 的 raw 直链（没有 README 时为 null）
    version   最新版本（索引里的 version）
    stars     star 数
    MdtModID  模组内部 ID —— 就是 mod.hjson 里的 name，例如 Claj 的 "claj"

readme 直链通过 GitHub API `GET /repos/{repo}/readme` 拿到（它会自动处理
README.md / README / 默认分支），已拿到过的会复用旧值，日常运行只查新增 mod。

输出是确定性的：按 (-stars, repo) 排序，没有时间戳，内容不变就不产生 diff。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.error import HTTPError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_releases as fr  # noqa: E402  复用 HTTP 重试 / token / 代理绕行

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT_DIR = os.path.join(ROOT, "mdtMods")

REGISTRY_URL = os.environ.get(
    "MDTMODS_REGISTRY",
    "https://raw.githubusercontent.com/Anuken/MindustryMods/master/mods.json",
)
LIMIT = int(os.environ.get("MDTMODS_LIMIT", "500"))
MAX_WORKERS = 16


def log(msg: str) -> None:
    print(msg, flush=True)


def load_registry(source: str) -> list:
    """source 可以是 URL，也可以是本地文件（本地调试用）。"""
    if os.path.exists(source):
        with open(source, "r", encoding="utf-8") as f:
            return json.load(f)
    return fr.get_json(source)


def pick_top(entries: list, limit: int = LIMIT) -> list:
    """按 star 降序取前 limit 个；star 相同按 repo 名，保证结果稳定。"""
    valid = [e for e in entries if isinstance(e, dict) and e.get("repo")]
    valid.sort(key=lambda e: (-int(e.get("stars") or 0), e["repo"]))
    return valid[:limit]


def repo_url(slug: str) -> str:
    return f"https://github.com/{slug}"


def mod_id(entry: dict) -> str:
    """MdtModID：registry 的 internalName 就是 mod.hjson 的 name。"""
    internal = (entry.get("internalName") or "").strip()
    if internal:
        return internal
    return entry["repo"].rsplit("/", 1)[-1].lower()


def collect(entries: list, previous: dict, fetch_readme) -> list:
    """把 registry 条目变成索引条目。

    previous: {repo_url: readme_url}，用于复用已拿到的 readme 直链。
    fetch_readme(slug) -> str | None
    """
    items = []
    for e in entries:
        slug = e["repo"]
        url = repo_url(slug)
        readme = previous.get(url)
        if readme is None:
            readme = fetch_readme(slug)
        items.append({
            "name": e.get("name") or slug.rsplit("/", 1)[-1],
            "repo": url,
            "readme": readme,
            "version": e.get("version"),
            "stars": int(e.get("stars") or 0),
            "MdtModID": mod_id(e),
        })
    return items


def fetch_readme_urls(slugs: list) -> dict:
    """并发查 GitHub API 拿 README 的 download_url。"""
    out: dict = {}
    if not slugs:
        return out

    def one(slug: str):
        try:
            data = fr.get_json(f"{fr.API_BASE}/repos/{slug}/readme")
            return slug, (data.get("download_url") or data.get("html_url"))
        except HTTPError as exc:
            if exc.code == 404:
                return slug, None
            raise
        except Exception as exc:
            log(f"  ! README 查询失败 {slug}: {type(exc).__name__}: {exc}")
            return slug, None

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(one, s) for s in slugs]
        for f in as_completed(futures):
            slug, url = f.result()
            out[slug] = url
    return out


def load_previous(path: str) -> dict:
    """上一次的 mods.json -> {repo_url: readme_url}。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    out = {}
    for m in data.get("mods", []) if isinstance(data, dict) else []:
        if isinstance(m, dict) and m.get("repo") and m.get("readme"):
            out[m["repo"]] = m["readme"]
    return out


def write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成 mdtMods/mods.json")
    ap.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    ap.add_argument("--registry", default=REGISTRY_URL, help="registry URL 或本地文件")
    ap.add_argument("--limit", type=int, default=LIMIT)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    path = os.path.join(args.out_dir, "mods.json")
    previous = load_previous(path)

    log(f"读取 registry: {args.registry}")
    try:
        entries = load_registry(args.registry)
    except Exception as exc:
        log(f"registry 读取失败：{exc}")
        return 2
    log(f"registry 共 {len(entries)} 个 mod，取 star 前 {args.limit}")

    selected = pick_top(entries, args.limit)
    missing = [e["repo"] for e in selected
               if repo_url(e["repo"]) not in previous]
    if missing:
        log(f"需要补查 {len(missing)} 个 README 直链")
        fetched = fetch_readme_urls(missing)
    else:
        fetched = {}

    items = collect(
        selected,
        previous,
        lambda slug: fetched.get(slug),
    )

    payload = {"version": 1, "mods": items}
    if args.dry_run:
        log(f"干跑：{len(items)} 个 mod，示例：{json.dumps(items[0], ensure_ascii=False)}")
        return 0

    write_json(path, payload)
    with_readme = sum(1 for m in items if m["readme"])
    log(f"写入 {path}：{len(items)} 个 mod，{with_readme} 个有 README 直链")
    return 0


if __name__ == "__main__":
    sys.exit(main())
