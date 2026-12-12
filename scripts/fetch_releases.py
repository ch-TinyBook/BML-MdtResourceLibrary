#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把三个 BML 下载源的 GitHub Releases 同步到仓库根目录 mdtCore/。

逻辑搬自 BookMdtLauncher（下称 BML）下载页的「全量搜索」：
  src/utils/pages/downloads/sources/origin.py
  src/utils/pages/downloads/sources/mindustryx.py
  src/utils/pages/downloads/sources/mindustryarc.py
  src/utils/pages/downloads/sources/_init.py
      Template._fetch_and_merge / _merge_releases / _sort_versions / _normalize_class

产出的 JSON 与 BML 的本地缓存 BML/cache/search/games/*.json 结构一致：

    {
      "intro": "<仓库 README>",
      "versions": {
        "<分类>": {
          "<名称>": {
            "class":    "<分类>",
            "name":     "<名称>",
            "title":    "<release 标题>",
            "intro":    "<release 正文>",
            "time":     "YYYY-MM-DD HH:MM:SS",
            "releaseUrl": "<release 页面>",
            "gameLinear": "<主下载直链>",
            "assets": { "<文件名>": {"name": "...", "linear": "..."} }
          }
        }
      }
    }

分类规则（与 BML 完全一致）：
  origin       Anuken/Mindustry                     name 里 "v8 Build 160.8" → v8
  mindustryx   TinyLake/MindustryX                  name 含 "X" → alpha，含 "B" → beta
  mindustryarc Jackson11500/Mindustry-CN-ARC-Builds 无分类（沿用 BML 的 "." 键）

只依赖 Python 标准库，GitHub Actions 里直接 `python scripts/fetch_releases.py`。
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT_DIR = os.path.join(ROOT, "mdtCore")

PER_PAGE = 100          # BML 全量搜索用的每页条数
MAX_PAGES = 10          # BML 最多翻 10 页（1000 个 release）
TIMEOUT = 30            # 单次请求超时（秒）
MAX_ATTEMPTS = 4        # 单个请求最多尝试次数
USER_AGENT = "BML-MdtResourceLibrary/1.0 (+https://github.com/ch-TinyBook)"

# 默认走 GitHub 公共 API；测试/镜像时可用环境变量替换
API_BASE = os.environ.get("MDTCORE_API_BASE", "https://api.github.com").rstrip("/")

TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""

# Windows 控制台默认是 GBK，日志里的中文会直接抛 UnicodeEncodeError；
# Actions 里是 UTF-8，不受影响。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(errors="replace")
        except Exception:
            pass


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def _build_request(url: str, params: dict | None = None, accept: str = "application/vnd.github+json"):
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {
        "Accept": accept,
        "User-Agent": USER_AGENT,
        # 固定 API 版本，避免 GitHub 以后改默认行为
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN and url.startswith(API_BASE):
        # token 只发给 API；raw.githubusercontent.com 之类的直链不需要，
        # 也不该把凭据带过去。
        headers["Authorization"] = f"Bearer {TOKEN}"
    return urllib.request.Request(url, headers=headers)


def _retry_delay(exc: BaseException, attempt: int) -> float:
    """返回本次失败后该等多久。

    403 / 429 优先按 GitHub 的限流头算；否则指数退避。
    单次最多等 120 秒，避免 Actions 里拖到超时。
    """
    headers = getattr(exc, "headers", None)
    if headers is not None:
        reset = headers.get("X-RateLimit-Reset")
        if reset:
            try:
                wait = int(reset) - int(time.time()) + 2
            except (TypeError, ValueError):
                wait = 60
            return max(5, min(wait, 120))
        retry_after = headers.get("Retry-After")
        if retry_after:
            try:
                return max(1, min(int(retry_after), 120))
            except (TypeError, ValueError):
                pass
        date = headers.get("Date")
        if date and getattr(exc, "code", None) in (403, 429):
            try:
                now = parsedate_to_datetime(date)
                wait = int((now.timestamp() + 60) - time.time())
                return max(5, min(wait, 120))
            except Exception:
                pass
    return min(2 ** attempt, 30)


def _read_once(url: str, params: dict | None, accept: str) -> bytes:
    req = _build_request(url, params, accept)
    # 本机回环地址永远不该走系统代理（Windows 的加速器会把 127.0.0.1 也代理掉，
    # 本地测试/镜像时会直接连不上）。公网地址保持系统代理不变。
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in ("127.0.0.1", "localhost", "::1"):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    else:
        opener = urllib.request.build_opener()
    with opener.open(req, timeout=TIMEOUT) as resp:
        return resp.read()


def _fetch(url: str, params: dict | None = None, accept: str = "application/vnd.github+json",
           parse=None):
    """GET 一个 URL，把「网络失败」和「响应解析失败」都放进同一个重试循环。

    截断的响应（代理/中间设备常见）会表现为 JSON 解析失败，这里也重试，
    而不是直接把这一轮同步判死。
    """
    last_exc: BaseException | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            raw = _read_once(url, params, accept)
            return parse(raw) if parse else raw
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code not in (403, 408, 429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
            last_exc = exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            last_exc = exc
        if attempt == MAX_ATTEMPTS - 1:
            break
        delay = _retry_delay(last_exc, attempt)
        print(f"  ! {type(last_exc).__name__}: {last_exc} -> {delay:.0f}s 后重试",
              file=sys.stderr, flush=True)
        time.sleep(delay)
    raise RuntimeError(f"请求失败（已重试 {MAX_ATTEMPTS} 次）：{url}：{last_exc}")


def _read_url(url: str, params: dict | None = None,
              accept: str = "application/vnd.github+json") -> bytes:
    return _fetch(url, params, accept)


def get_json(url: str, params: dict | None = None):
    return _fetch(url, params, parse=lambda raw: json.loads(raw.decode("utf-8")))


# --------------------------------------------------------------------------
# 分类（逐字对应 BML 的三个 classify）
# --------------------------------------------------------------------------

def _time_str(published_at: str | None) -> str | None:
    """BML: published_at.replace("T", " ").replace("Z", "")"""
    if not published_at:
        return None
    return published_at.replace("T", " ").replace("Z", "")


def _assets_of(release: dict) -> dict:
    out = {}
    for a in release.get("assets", []) or []:
        name = a.get("name")
        url = a.get("browser_download_url")
        if name and url:
            out[name] = {"name": name, "linear": url}
    return out


def classify_origin(release: dict) -> dict:
    """Anuken/Mindustry：从 "v8 Build 160.8" 抽出 v8 / 160.8。"""
    name_raw = release.get("name") or ""
    assets_raw = release.get("assets", []) or []
    game_link = next(
        (a.get("browser_download_url")
         for a in assets_raw
         if any(k in a.get("name", "") for k in ("Mindustry", "desktop"))),
        None,
    )
    assets = _assets_of(release)
    if not assets:
        return {"class": None, "name": None}
    m = re.search(r"v?([\d.]+)\s+Build\s+([\d.]+)", name_raw)
    return {
        "class": "v" + str(int(float(m.group(1)))) if m else None,
        "name": re.sub(r"\.0+$", "", m.group(2)) if m else None,
        "title": name_raw or None,
        "intro": release.get("body"),
        "time": _time_str(release.get("published_at")),
        "releaseUrl": release.get("html_url"),
        "gameLinear": game_link,
        "assets": assets,
    }


def classify_mindustryx(release: dict) -> dict:
    """TinyLake/MindustryX：名称含 X → alpha，含 B → beta。"""
    name_raw = release.get("name") or ""
    assets_raw = release.get("assets", []) or []
    game_link = next(
        (a.get("browser_download_url")
         for a in assets_raw
         if "Desktop" in a.get("name", "")),
        None,
    )
    if "X" in name_raw:
        clss = "alpha"
    elif "B" in name_raw:
        clss = "beta"
    else:
        clss = None
    return {
        "class": clss,
        "name": name_raw,
        "title": name_raw or None,
        "intro": release.get("body"),
        "time": _time_str(release.get("published_at")),
        "releaseUrl": release.get("html_url"),
        "gameLinear": game_link,
        "assets": _assets_of(release),
    }


def classify_mindustryarc(release: dict) -> dict:
    """Jackson11500/Mindustry-CN-ARC-Builds：无分类（BML 用 "." 作占位分类）。"""
    assets_raw = release.get("assets", []) or []
    game_link = next(
        (a.get("browser_download_url")
         for a in assets_raw
         if "Desktop" in a.get("name", "")),
        None,
    )
    assets = _assets_of(release)
    if not assets:
        return {"class": None, "name": None}
    title = release.get("name") or release.get("tag_name") or ""
    return {
        "class": ".",
        "name": title,
        "title": title or None,
        "intro": release.get("body"),
        "time": _time_str(release.get("published_at")),
        "releaseUrl": release.get("html_url"),
        "gameLinear": game_link,
        "assets": assets,
    }


# --------------------------------------------------------------------------
# 分类键归一 / 排序（逐字对应 BML _normalize_class / _sort_versions）
# --------------------------------------------------------------------------

def normalize_class(category):
    if category is None:
        return None
    if isinstance(category, str):
        category = category.strip()
        if category.startswith("v") and len(category) > 1:
            return category
        try:
            return "v" + str(int(float(category)))
        except Exception:
            return category
    try:
        return "v" + str(int(float(category)))
    except Exception:
        return None


def time_of(item: dict) -> str:
    return (item.get("time") or "") if isinstance(item, dict) else ""


def sort_by_time(versions: dict) -> dict:
    """BML Template._sort_versions：分类按组内最新时间倒序，组内按时间倒序。"""
    out = {}
    for cls_key in sorted(
        versions.keys(),
        key=lambda k: max((time_of(v) for v in versions[k].values()), default=""),
        reverse=True,
    ):
        bucket = versions[cls_key]
        out[cls_key] = {
            name: bucket[name]
            for name in sorted(bucket.keys(), key=lambda n: time_of(bucket[n]), reverse=True)
        }
    return out


def sort_mindustryx(versions: dict) -> dict:
    """BML MindustryX._sort_versions：alpha 在 beta 前，组内按时间倒序。"""
    order = {"alpha": 0, "beta": 1}
    out = {}
    for cls_key in sorted(versions.keys(), key=lambda k: order.get(k, 99)):
        bucket = versions[cls_key]
        out[cls_key] = {
            name: bucket[name]
            for name in sorted(bucket.keys(), key=lambda n: time_of(bucket[n]), reverse=True)
        }
    return out


# --------------------------------------------------------------------------
# 抓取
# --------------------------------------------------------------------------

def fetch_releases(repo: str) -> tuple[list, bool]:
    """翻页抓取全部 release。返回 (releases, complete)。

    complete=False 表示翻到 MAX_PAGES 还没翻完（BML 同样只翻 10 页）。
    """
    releases: list = []
    for page in range(1, MAX_PAGES + 1):
        data = get_json(
            f"{API_BASE}/repos/{repo}/releases",
            {"page": page, "per_page": PER_PAGE},
        )
        if not isinstance(data, list):
            raise RuntimeError(f"{repo} 第 {page} 页返回的不是数组：{type(data).__name__}")
        releases.extend(data)
        if len(data) < PER_PAGE:
            return releases, True
    return releases, False


def fetch_intro(url: str) -> str | None:
    """抓 README 作为 intro；失败返回 None（保留旧值）。"""
    try:
        raw = _read_url(url, accept="text/plain; charset=utf-8")
    except Exception as exc:
        print(f"  ! intro 抓取失败：{url}：{exc}", file=sys.stderr, flush=True)
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", "replace")


def build_source(source: dict, previous: dict, out_dir: str, dry_run: bool = False) -> tuple[bool, str]:
    """抓一个源、写一个 JSON。返回 (是否成功, 说明)。"""
    key = source["key"]
    repo = source["repo"]
    path = os.path.join(out_dir, f"{key}.json")

    print(f"[{key}] 抓取 {repo} ...", flush=True)
    try:
        releases, complete = fetch_releases(repo)
    except Exception as exc:
        print(f"[{key}] 失败：{exc}", file=sys.stderr, flush=True)
        return False, f"releases 抓取失败：{exc}"

    if not complete:
        print(f"[{key}] 警告：已翻满 {MAX_PAGES} 页仍未到底，较早的 release 可能缺失",
              file=sys.stderr, flush=True)

    # 全量重建（而不是增量合并）：release 被编辑 / 撤回 / 重发都能如实反映。
    # API 顺序是新的在前，这里反过来遍历，重名时让较新的那个胜出。
    versions: dict = {}
    skipped = 0
    for release in reversed(releases):
        if release.get("draft"):
            continue
        try:
            item = source["classify"](release)
        except Exception as exc:
            print(f"[{key}] classify 异常（已跳过）：{exc}", file=sys.stderr, flush=True)
            skipped += 1
            continue
        category = normalize_class(item.get("class"))
        name = item.get("name")
        if category is None or name is None:
            skipped += 1
            continue
        versions.setdefault(category, {})[name] = item

    if not versions:
        # 一个都没解析出来：多半是上游改了命名，不要用空文件覆盖历史
        print(f"[{key}] 失败：没有解析出任何 release，保留旧文件", file=sys.stderr, flush=True)
        return False, "没有解析出任何 release"

    versions = source["sort"](versions)

    intro = previous.get("intro", "") if isinstance(previous, dict) else ""
    if source.get("intro_url"):
        fetched_intro = fetch_intro(source["intro_url"])
        if fetched_intro is not None:
            intro = fetched_intro

    total = sum(len(v) for v in versions.values())
    head = "dry-run " if dry_run else ""
    print(f"[{key}] {head}完成：{total} 个 release，分类 {list(versions.keys())}，跳过 {skipped} 个",
          flush=True)
    if dry_run:
        return True, f"{total} 个 release"

    payload = {"intro": intro, "versions": versions}
    os.makedirs(out_dir, exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return True, f"{total} 个 release"


SOURCES = [
    {
        "key": "origin",
        "repo": "Anuken/Mindustry",
        "intro_url": "https://raw.githubusercontent.com/Anuken/Mindustry/master/README.md",
        "classify": classify_origin,
        "sort": sort_by_time,
    },
    {
        "key": "mindustryx",
        "repo": "TinyLake/MindustryX",
        "intro_url": "https://raw.githubusercontent.com/TinyLake/MindustryX/refs/heads/main/README.md",
        "classify": classify_mindustryx,
        "sort": sort_mindustryx,
    },
    {
        "key": "mindustryarc",
        "repo": "Jackson11500/Mindustry-CN-ARC-Builds",
        "intro_url": "https://raw.githubusercontent.com/squi2rel/Mindustry-CN-ARC/refs/heads/master/README.md",
        "classify": classify_mindustryarc,
        "sort": sort_by_time,
    },
]


def load_previous(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="同步 BML 三个下载源的 releases 到 mdtCore/")
    ap.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="输出目录（默认仓库根目录 mdtCore/）")
    ap.add_argument("--source", action="append", choices=[s["key"] for s in SOURCES],
                    help="只同步指定源，可重复；默认全部")
    ap.add_argument("--dry-run", action="store_true", help="只抓取和解析，不写文件")
    args = ap.parse_args(argv)

    selected = [s for s in SOURCES if not args.source or s["key"] in args.source]
    if TOKEN:
        print("使用 GITHUB_TOKEN 认证", flush=True)
    else:
        print("未检测到 GITHUB_TOKEN，按匿名限流（60 次/小时）运行", flush=True)

    failed: list[tuple[str, str]] = []
    for source in selected:
        path = os.path.join(args.out_dir, f"{source['key']}.json")
        previous = load_previous(path)
        ok, detail = build_source(source, previous, args.out_dir, dry_run=args.dry_run)
        if not ok:
            failed.append((source["key"], detail))

    if failed:
        print("\n以下源同步失败（旧文件保持不变）：", file=sys.stderr, flush=True)
        for key, detail in failed:
            print(f"  - {key}: {detail}", file=sys.stderr, flush=True)
        return 2
    print("\n全部完成", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
