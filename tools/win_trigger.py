#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 计划任务用的触发器：每 10 分钟调一次 GitHub workflow_dispatch。

给没有 Cloudflare / cron-job.org 账号的情况用：
  1. 先跑一次 `python tools\\win_trigger.py --set-token` 录入 token（DPAPI 加密存本机）
  2. 双击 `tools\\install_win_task.ps1` 注册计划任务
之后只要这台电脑开着，就会每 10 分钟触发一次 mdtCore 同步；mods 每 24 小时触发一次。

token 只存在本机 %LOCALAPPDATA%\\BML-MdtResourceLibrary\\token.bin，不进仓库。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
import urllib.error
import urllib.request

OWNER = "ch-TinyBook"
REPO = "BML-MdtResourceLibrary"
BRANCH = "main"

STORE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                         "BML-MdtResourceLibrary")
TOKEN_FILE = os.path.join(STORE_DIR, "token.bin")
MODS_STATE = os.path.join(STORE_DIR, "mods_last_dispatch.json")
LOG_FILE = os.path.join(STORE_DIR, "trigger.log")

MODS_INTERVAL = 24 * 3600


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def protect(data: bytes) -> bytes:
    src, _keep = _blob(data)
    out = _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def unprotect(data: bytes) -> bytes:
    src, _keep = _blob(data)
    out = _BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def load_token() -> str:
    with open(TOKEN_FILE, "rb") as f:
        return unprotect(f.read()).decode("utf-8")


def log(msg: str) -> None:
    os.makedirs(STORE_DIR, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n"
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line)


def dispatch(token: str, workflow: str) -> int:
    url = f"https://api.github.com/repos/{OWNER}/{REPO}/actions/workflows/{workflow}/dispatches"
    req = urllib.request.Request(
        url,
        data=json.dumps({"ref": BRANCH}).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "bml-mdt-win-trigger",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code


def set_token() -> int:
    """弹窗录入 token（复用 token_dialog 的逻辑太重，这里用简化输入框）。"""
    import tkinter as tk
    from tkinter import messagebox

    state = {"token": None}
    root = tk.Tk()
    root.title("BML-MdtResourceLibrary — GitHub Token")
    root.attributes("-topmost", True)
    tk.Label(root, text="输入 fine-grained PAT（只给本仓库 Actions: Read and write）",
             font=("Microsoft YaHei UI", 10)).pack(pady=(14, 6), padx=16)
    entry = tk.Entry(root, show="*", width=60, font=("Consolas", 10))
    entry.pack(padx=16)
    entry.focus_set()

    def submit():
        value = entry.get().strip()
        if not value:
            messagebox.showwarning("提示", "Token 不能为空", parent=root)
            return
        state["token"] = value
        root.destroy()

    tk.Button(root, text="保存", width=12, command=submit).pack(pady=12)
    root.bind("<Return>", lambda e: submit())
    root.update_idletasks()
    x = (root.winfo_screenwidth() - 460) // 2
    y = (root.winfo_screenheight() - 180) // 2
    root.geometry(f"460x180+{x}+{y}")
    root.mainloop()

    if not state["token"]:
        print("CANCELLED")
        return 1
    os.makedirs(STORE_DIR, exist_ok=True)
    with open(TOKEN_FILE, "wb") as f:
        f.write(protect(state["token"].encode("utf-8")))
    print(f"已保存到 {TOKEN_FILE}")
    return 0


def main(argv: list[str]) -> int:
    if os.name != "nt":
        print("这个脚本只用于 Windows", file=sys.stderr)
        return 1

    if "--set-token" in argv:
        return set_token()

    if not os.path.exists(TOKEN_FILE):
        log("token.bin 不存在，先运行 --set-token")
        return 1

    token = load_token()

    status = dispatch(token, "update-mdtcore.yml")
    log(f"update-mdtcore.yml -> {status}")

    try:
        with open(MODS_STATE, "r", encoding="utf-8") as f:
            last = float(json.load(f).get("ts", 0))
    except (OSError, ValueError):
        last = 0
    if time.time() - last > MODS_INTERVAL:
        status = dispatch(token, "update-mods.yml")
        log(f"update-mods.yml -> {status}")
        if status == 204:
            with open(MODS_STATE, "w", encoding="utf-8") as f:
                json.dump({"ts": time.time()}, f)

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
