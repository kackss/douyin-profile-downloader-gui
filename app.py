"""Small local UI for the upstream douyin-downloader CLI."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from urllib.parse import parse_qs, urlparse

import yaml


HERE = Path(__file__).resolve().parent
REPO = HERE / "douyin-downloader"
PYTHON = REPO / ".venv" / "Scripts" / "python.exe"
OUTPUT = Path(r"D:\DouyinVideos") if Path("D:/").exists() else Path.home() / "Videos" / "DouyinVideos"
CONFIG = HERE / "config.yml"
DB = OUTPUT / "dy_downloader.db"
COOKIE_FILE = REPO / "config" / "cookies.json"


def profile_id(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.hostname not in {"www.douyin.com", "douyin.com"}:
        raise ValueError("请输入 https://www.douyin.com/user/开头的博主主页链接。")
    match = re.fullmatch(r"/user/([A-Za-z0-9_-]+)/*", parsed.path)
    if not match:
        raise ValueError("主页链接缺少博主 ID，或不是完整的 /user/博主ID 格式。")
    return match.group(1)


def classify_link(text: str) -> tuple[str, str]:
    match = re.search(r"https?://[^\s，,]+", text.strip())
    url = (match.group(0) if match else text.strip()).rstrip("。）；)>\"'.,，")
    if url.startswith(("v.douyin.com/", "v.iesdouyin.com/")):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("请粘贴抖音视频或博主主页的完整链接。")
    if parsed.scheme == "http":
        url = parsed._replace(scheme="https").geturl()
        parsed = urlparse(url)
    if parsed.hostname in {"v.douyin.com", "v.iesdouyin.com", "iesdouyin.com"}:
        return "video", url
    if parsed.hostname not in {"www.douyin.com", "douyin.com"}:
        raise ValueError("请输入 douyin.com 的视频或博主主页链接。")
    if re.fullmatch(r"/video/\d+/*", parsed.path) or any(v.isdigit() for v in parse_qs(parsed.query).get("modal_id", [])):
        return "video", url
    if re.fullmatch(r"/user/[A-Za-z0-9_-]+/*", parsed.path):
        return "profile", url
    raise ValueError("链接不是可识别的抖音视频或博主主页地址。")


def make_config(url: str, count: int) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    data = yaml.safe_load((REPO / "config.example.yml").read_text(encoding="utf-8"))
    data.update(
        link=[url] if url else [],
        path=str(OUTPUT),
        mode=["post"],
        number={"post": count},
        increase={"post": True},
        retry_times=3,
        redownload_missing_files=True,
        folderstyle=False,
        group_by_mode=False,
        author_dir="nickname",
        filename_template="{date}_{title}_{id}",
        database=True,
        database_path=str(DB),
        auto_cookie=True,
        author_url=True,
        video=True,
        music=False,
        cover=False,
        avatar=False,
        json=False,
    )
    data.pop("cookies", None)  # Never preserve example placeholder tokens.
    CONFIG.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def verify_video(path: Path) -> tuple[bool, str]:
    if not path.is_file() or path.stat().st_size < 1024:
        return False, "文件不存在或过小"
    if not shutil.which("ffprobe"):
        return False, "FFprobe 未安装或不在 PATH 中"
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if probe.returncode or not probe.stdout.strip():
        return False, "FFprobe 无法识别视频流"
    return True, ""


def write_records(url: str, count: int, started: int, exit_code: int, failed_from_cli: int | None) -> tuple[int, int | None, str]:
    uid = profile_id(url)
    rows = []
    if DB.exists():
        with sqlite3.connect(DB) as conn:
            rows = conn.execute(
                "SELECT aweme_id,title,author_name,create_time,file_path FROM aweme "
                "WHERE author_sec_uid=? AND aweme_type='video' AND file_path IS NOT NULL AND file_path!='' "
                "ORDER BY create_time DESC LIMIT ?", (uid, count)
            ).fetchall()
    grouped: dict[Path, list[tuple[str, str, str, str]]] = {}
    errors = []
    hashes: set[str] = set()
    for aweme_id, title, author, created, raw_path in rows:
        folder = Path(raw_path)
        if not folder.is_absolute():
            folder = REPO / folder
        folder = folder.resolve()
        try:
            folder.relative_to(OUTPUT.resolve())
        except ValueError:
            continue
        matches = sorted(folder.glob(f"*_{aweme_id}.mp4")) if folder.is_dir() else []
        if not matches:
            errors.append(f"{aweme_id}: 数据库有记录但视频文件缺失")
            continue
        path = matches[0]
        ok, reason = verify_video(path)
        if not ok:
            errors.append(f"{path.name}: {reason}")
            continue
        checksum = hashlib.sha256()
        with path.open("rb") as media:
            for chunk in iter(lambda: media.read(1024 * 1024), b""):
                checksum.update(chunk)
        digest = checksum.hexdigest()
        if digest in hashes:
            errors.append(f"{path.name}: 内容重复")
            continue
        hashes.add(digest)
        published = dt.datetime.fromtimestamp(created).astimezone().isoformat(timespec="seconds") if created else ""
        grouped.setdefault(path.parent, []).append((title or "", f"https://www.douyin.com/video/{aweme_id}", published, path.name))
    for folder, items in grouped.items():
        with (folder / "video_list.csv").open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["视频标题", "视频链接", "发布时间", "本地文件名"])
            writer.writerows(items)
    found = sum(len(items) for items in grouped.values())
    failed = failed_from_cli
    report = [
        "# 下载报告", "", f"- 主页：{url}", f"- 请求数量：{count}",
        f"- 运行时间：{dt.datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"- 下载器退出码：{exit_code}",
        f"- 当前可验证视频数：{found}",
        f"- 本次失败数：{failed if failed is not None else '无法从下载记录确定'}",
        "- 下载记录：dy_downloader.db", "",
    ]
    if errors:
        report += ["## 文件校验问题", ""] + [f"- {error}" for error in errors]
    folder = next(iter(grouped), OUTPUT)
    (folder / "download_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    return found, failed, str(folder)


class App:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("抖音博主批量视频下载器")
        self.root.geometry("780x560")
        saved_input = HERE / "last_input.txt"
        self.url = tk.StringVar(value=saved_input.read_text(encoding="utf-8").strip() if saved_input.exists() else "")
        self.count = tk.StringVar(value="30")
        self.status = tk.StringVar(value="就绪。粘贴该博主的一条视频链接即可。")
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.running = False
        self.login_process: subprocess.Popen | None = None
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="博主的一条视频链接或主页链接").pack(anchor="w")
        ttk.Entry(frame, textvariable=self.url).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="下载数量（最新发布优先）").pack(anchor="w")
        ttk.Entry(frame, textvariable=self.count, width=8).pack(anchor="w", pady=(4, 12))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(0, 12))
        self.start_button = ttk.Button(buttons, text="开始下载", command=self.start)
        self.start_button.pack(side="left")
        self.login_button = ttk.Button(buttons, text="登录抖音", command=self.login)
        self.login_button.pack(side="left", padx=8)
        ttk.Button(buttons, text="打开下载目录", command=self.open_output).pack(side="left")
        ttk.Label(frame, text=f"保存位置：{OUTPUT}\\博主名称\\  |  登录时请在打开的官方网页中完成操作。", wraplength=740).pack(anchor="w", pady=(0, 8))
        ttk.Label(frame, textvariable=self.status, wraplength=740).pack(anchor="w", pady=(0, 8))
        self.log = scrolledtext.ScrolledText(frame, height=18, state="disabled")
        self.log.pack(fill="both", expand=True)
        self.root.after(150, self.poll)

    def append(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def open_output(self) -> None:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        os.startfile(OUTPUT)

    def login(self) -> None:
        if not PYTHON.is_file():
            messagebox.showerror("安装缺失", f"找不到 {PYTHON}")
            return
        if self.login_process and self.login_process.poll() is None:
            try:
                self.login_process.stdin.write("\n")
                self.login_process.stdin.flush()
                self.login_button.configure(state="disabled")
                self.status.set("正在保存本机登录状态……")
            except OSError as exc:
                self.status.set(f"保存登录状态失败：{exc}")
            return
        self.login_button.configure(text="登录完成，保存")
        self.status.set("正在打开抖音官方登录页。完成登录后点击“登录完成，保存”。")
        threading.Thread(target=self.login_worker, daemon=True).start()

    def login_worker(self) -> None:
        try:
            child_env = os.environ.copy()
            child_env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
            self.login_process = subprocess.Popen(
                [str(PYTHON), "-m", "tools.cookie_fetcher", "--output", str(COOKIE_FILE)],
                cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW, env=child_env,
            )
            with self.login_process.stdout:
                for line in self.login_process.stdout:
                    self.events.put(("log", line.strip()))
            self.events.put(("login_done", self.login_process.wait()))
        except Exception as exc:
            self.events.put(("login_error", str(exc)))

    def start(self) -> None:
        try:
            kind, url = classify_link(self.url.get())
            count = int(self.count.get())
            if not 1 <= count <= 1000:
                raise ValueError("下载数量请输入 1 到 1000。")
            if self.running:
                return
            (HERE / "last_input.txt").write_text(url, encoding="utf-8")
        except (ValueError, OSError) as exc:
            messagebox.showerror("输入有误", str(exc))
            return
        self.running = True
        self.start_button.configure(state="disabled")
        self.status.set("正在查询作者并下载。若需要登录，请使用“登录抖音”按钮。")
        self.append(f"开始：{url}，最多 {count} 条")
        threading.Thread(target=self.worker, args=(kind, url, count), daemon=True).start()

    def worker(self, kind: str, url: str, count: int) -> None:
        started = int(dt.datetime.now().timestamp()) - 2
        try:
            child_env = os.environ.copy()
            child_env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
            if kind == "video":
                self.events.put(("log", "正在从作品信息查找博主主页……"))
                lookup = subprocess.run(
                    [str(PYTHON), str(HERE / "resolve_video_author.py"), url],
                    cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=180, creationflags=subprocess.CREATE_NO_WINDOW, env=child_env,
                )
                lines = lookup.stdout.strip().splitlines()
                if not lines:
                    raise RuntimeError(f"作者查询工具未返回结果：{lookup.stderr.strip()[-500:]}")
                answer = json.loads(lines[-1])
                if not answer.get("ok"):
                    raise ValueError(answer.get("error") or "无法识别作品作者。")
                url = answer["profile_url"]
                self.events.put(("log", f"找到博主：{answer.get('nickname') or '未知昵称'}；主页：{url}"))
            make_config(url, count)
            failed_from_cli = None
            process = subprocess.Popen(
                [str(PYTHON), "run.py", "-c", str(CONFIG)],
                cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW, env=child_env,
            )
            with process.stdout:
                for line in process.stdout:
                    cleaned = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip()
                    if cleaned:
                        self.events.put(("log", cleaned))
                        metric = re.search(r"\bFailed\s*[│|]?\s*(\d+)\b", cleaned)
                        if metric:
                            failed_from_cli = int(metric.group(1))
            code = process.wait()
            found, failed, folder = write_records(url, count, started, code, failed_from_cli)
            self.events.put(("done", (code, found, failed, folder)))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def poll(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self.append(str(value))
                elif kind == "login_done":
                    self.login_process = None
                    self.login_button.configure(text="登录抖音", state="normal")
                    self.status.set("登录状态已保存在本机。" if value == 0 and COOKIE_FILE.exists() else "登录未完成；请查看下方日志。")
                elif kind == "login_error":
                    self.login_process = None
                    self.login_button.configure(text="登录抖音", state="normal")
                    self.status.set(f"打开登录页失败：{value}")
                elif kind == "done":
                    code, found, failed, folder = value
                    self.running = False
                    self.start_button.configure(state="normal")
                    self.status.set(f"完成：可验证视频 {found} 条；本次失败 {failed if failed is not None else '未知'} 条；退出码 {code}。")
                    if found:
                        os.startfile(folder)
                    elif code == 3:
                        messagebox.showinfo("需要登录", "请点击“登录抖音”，在官方网页完成登录后重试。")
                elif kind == "error":
                    self.running = False
                    self.start_button.configure(state="normal")
                    self.status.set(f"执行出错：{value}")
                    self.append(str(value))
        except queue.Empty:
            pass
        self.root.after(150, self.poll)


if __name__ == "__main__":
    App().root.mainloop()
