# -*- coding: utf-8 -*-
"""fetch_releases.py 的离线单元测试（不访问网络）。"""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fetch_releases as fr  # noqa: E402


def make_release(name, published_at="2026-11-18T20:23:09Z", assets=None,
                 body="body", tag=None):
    return {
        "name": name,
        "tag_name": tag or name,
        "body": body,
        "published_at": published_at,
        "html_url": f"https://github.com/x/y/releases/tag/{tag or name}",
        "draft": False,
        "assets": assets if assets is not None else [
            {"name": "Mindustry.jar", "browser_download_url": "https://dl/Mindustry.jar"},
            {"name": "server-release.jar", "browser_download_url": "https://dl/server-release.jar"},
        ],
    }


class ClassifyOriginTest(unittest.TestCase):
    def test_basic(self):
        d = fr.classify_origin(make_release("v8 Build 160.8"))
        self.assertEqual(d["class"], "v8")
        self.assertEqual(d["name"], "160.8")
        self.assertEqual(d["time"], "2026-11-18 20:23:09")
        self.assertEqual(d["gameLinear"], "https://dl/Mindustry.jar")
        self.assertEqual(set(d["assets"]), {"Mindustry.jar", "server-release.jar"})

    def test_strip_trailing_zero(self):
        self.assertEqual(fr.classify_origin(make_release("v7 Build 146.0"))["name"], "146")

    def test_unmatched_name_is_skipped_later(self):
        d = fr.classify_origin(make_release("something else"))
        self.assertIsNone(d["class"])
        self.assertIsNone(d["name"])

    def test_no_assets(self):
        d = fr.classify_origin(make_release("v8 Build 160.8", assets=[]))
        self.assertEqual(d, {"class": None, "name": None})


class ClassifyMindustryXTest(unittest.TestCase):
    # 实际 release 名形如 2026.09.X37（alpha）/ 2026.09.B12（beta）
    def test_alpha(self):
        self.assertEqual(fr.classify_mindustryx(make_release("2026.09.X37"))["class"], "alpha")

    def test_beta(self):
        self.assertEqual(fr.classify_mindustryx(make_release("2026.09.B12"))["class"], "beta")

    def test_unclassified(self):
        self.assertIsNone(fr.classify_mindustryx(make_release("2026.09.37"))["class"])


class ClassifyMindustryARCTest(unittest.TestCase):
    def test_no_class(self):
        d = fr.classify_mindustryarc(make_release("16042"))
        self.assertEqual(d["class"], ".")
        self.assertEqual(d["name"], "16042")

    def test_falls_back_to_tag(self):
        r = make_release("", tag="v16042")
        self.assertEqual(fr.classify_mindustryarc(r)["name"], "v16042")

    def test_no_assets(self):
        d = fr.classify_mindustryarc(make_release("16042", assets=[]))
        self.assertEqual(d, {"class": None, "name": None})


class NormalizeAndSortTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(fr.normalize_class("v8"), "v8")
        self.assertEqual(fr.normalize_class("8"), "v8")
        self.assertEqual(fr.normalize_class(8), "v8")
        self.assertEqual(fr.normalize_class("."), ".")
        self.assertEqual(fr.normalize_class("alpha"), "alpha")
        self.assertIsNone(fr.normalize_class(None))

    def test_sort_by_time(self):
        versions = {
            "v6": {"126": {"time": "2021-01-01 00:00:00"}},
            "v8": {
                "160.7": {"time": "2026-10-08 00:20:39"},
                "160.8": {"time": "2026-11-18 20:23:09"},
            },
        }
        out = fr.sort_by_time(versions)
        self.assertEqual(list(out), ["v8", "v6"])
        self.assertEqual(list(out["v8"]), ["160.8", "160.7"])

    def test_sort_mindustryx(self):
        versions = {
            "beta": {"b1": {"time": "2026-01-02 00:00:00"}},
            "alpha": {"a1": {"time": "2026-01-01 00:00:00"}},
        }
        self.assertEqual(list(fr.sort_mindustryx(versions)), ["alpha", "beta"])


class BuildSourceTest(unittest.TestCase):
    SOURCE = {
        "key": "origin",
        "repo": "Anuken/Mindustry",
        "intro_url": "https://raw/README.md",
        "classify": fr.classify_origin,
        "sort": fr.sort_by_time,
    }

    def test_end_to_end(self):
        releases = [
            make_release("v8 Build 160.8", "2026-11-18T20:23:09Z"),
            make_release("v8 Build 160.7", "2026-10-08T00:20:39Z"),
            make_release("noise release", "2026-10-07T00:00:00Z"),
            make_release("v6 Build 126", "2021-01-01T00:00:00Z", assets=[]),
        ]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(fr, "fetch_releases", return_value=(releases, True)), \
                mock.patch.object(fr, "fetch_intro", return_value="# Mindustry"):
            ok, _ = fr.build_source(self.SOURCE, {}, tmp)
            self.assertTrue(ok)
            with open(os.path.join(tmp, "origin.json"), encoding="utf-8") as f:
                data = json.load(f)

        self.assertEqual(data["intro"], "# Mindustry")
        self.assertEqual(list(data["versions"]), ["v8"])
        self.assertEqual(list(data["versions"]["v8"]), ["160.8", "160.7"])

    def test_empty_parse_keeps_old_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "origin.json")
            old = {"intro": "old", "versions": {"v8": {"1": {"time": "2020-01-01 00:00:00"}}}}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(old, f)

            with mock.patch.object(fr, "fetch_releases", return_value=([], True)), \
                    mock.patch.object(fr, "fetch_intro", return_value=None):
                ok, _ = fr.build_source(self.SOURCE, fr.load_previous(path), tmp)
            self.assertFalse(ok)

            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), old)

    def test_fetch_failure_keeps_old_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "origin.json")
            old = {"intro": "old", "versions": {}}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(old, f)

            with mock.patch.object(fr, "fetch_releases", side_effect=RuntimeError("boom")):
                ok, detail = fr.build_source(self.SOURCE, fr.load_previous(path), tmp)
            self.assertFalse(ok)
            self.assertIn("boom", detail)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), old)

    def test_intro_failure_keeps_previous_intro(self):
        releases = [make_release("v8 Build 160.8")]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(fr, "fetch_releases", return_value=(releases, True)), \
                mock.patch.object(fr, "fetch_intro", return_value=None):
            ok, _ = fr.build_source(self.SOURCE, {"intro": "keep me"}, tmp)
            self.assertTrue(ok)
            with open(os.path.join(tmp, "origin.json"), encoding="utf-8") as f:
                data = json.load(f)
        self.assertEqual(data["intro"], "keep me")


class FetchPaginationTest(unittest.TestCase):
    """用本地 HTTP 服务验证翻页逻辑（不打真实 API）。"""

    def _serve(self, pages):
        """pages: {page_no: [releases]}，返回 (base_url, 请求页码列表, server)。"""
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                qs = parse_qs(urlparse(self.path).query)
                page = int(qs.get("page", ["1"])[0])
                seen.append(page)
                body = json.dumps(pages.get(page, [])).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}", seen, server

    def test_stops_on_short_page(self):
        full = [make_release(f"v8 Build {i}.0") for i in range(3)]
        short = [make_release("v8 Build 999.0")]
        base, seen, server = self._serve({1: full, 2: short})
        try:
            with mock.patch.object(fr, "API_BASE", base), \
                    mock.patch.object(fr, "PER_PAGE", 3):
                releases, complete = fr.fetch_releases("owner/repo")
        finally:
            server.shutdown()
            server.server_close()
        self.assertTrue(complete)
        self.assertEqual(len(releases), 4)
        self.assertEqual(seen, [1, 2])

    def test_page_cap_marks_incomplete(self):
        page = [make_release(f"v8 Build {i}.0") for i in range(2)]
        base, seen, server = self._serve({1: page, 2: page})
        try:
            with mock.patch.object(fr, "API_BASE", base), \
                    mock.patch.object(fr, "PER_PAGE", 2), \
                    mock.patch.object(fr, "MAX_PAGES", 2):
                releases, complete = fr.fetch_releases("owner/repo")
        finally:
            server.shutdown()
            server.server_close()
        self.assertFalse(complete)
        self.assertEqual(len(releases), 4)
        self.assertEqual(seen, [1, 2])


class HttpRetryTest(unittest.TestCase):
    def _serve(self, responder):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(self.path)
                status, body = responder(len(calls))
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}", calls, server

    def test_retries_truncated_body(self):
        base, calls, server = self._serve(
            lambda n: (200, b'{"a":1}' if n > 1 else b'{"a":'))
        try:
            with mock.patch.object(fr, "API_BASE", base):
                self.assertEqual(fr.get_json(base + "/x"), {"a": 1})
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(len(calls), 2)

    def test_404_is_not_retried(self):
        import urllib.error

        base, calls, server = self._serve(lambda n: (404, b'{"message":"Not Found"}'))
        try:
            with self.assertRaises(urllib.error.HTTPError):
                fr.get_json(base + "/x")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
