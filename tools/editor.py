"""Open the PatIndex editing form in the default browser."""

import hashlib
import json
import os
import secrets
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4

from patindex import DATA, ROOT, require_publish_repo, save, validate


def check_publish(remote=False):
    try:
        require_publish_repo()
    except FileNotFoundError:
        raise ValueError("找不到 Git。安装 Git 后，请重新打开编辑器。") from None
    missing_identity = any(
        subprocess.run(["git", "config", "--get", key], cwd=ROOT, capture_output=True).returncode
        for key in ("user.name", "user.email")
    )
    warning = "Git 正在使用自动生成的提交身份，可在仓库设置 user.name 和 user.email。" if missing_identity else ""
    if not remote:
        return {"message": "本机 Git 与仓库配置正常。可点「检查 GitHub 推送」核对登录和远端。", "warning": warning}

    try:
        result = subprocess.run(
            ["git", "push", "--dry-run", "--porcelain", "origin", "main"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"}, timeout=20,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub 检查超时。请确认网络及 Git 登录后重试。") from None
    if result.returncode:
        output = result.stderr + result.stdout
        if any(reason in output.lower() for reason in ("non-fast-forward", "fetch first", "[rejected]")):
            raise ValueError("远端 main 有需要先同步的更新。请拉取并合并后重试。")
        if "could not resolve" in output.lower() or "timed out" in output.lower():
            raise ValueError("无法连接 GitHub，请检查网络后重试。")
        raise ValueError("GitHub 推送试跑失败。请确认已登录 GitHub，并拥有此仓库的写权限。")
    return {
        "message": "GitHub 推送试跑通过。正式推送仍受仓库的分支保护规则约束。",
        "warning": warning,
    }


def digest(data):
    return hashlib.sha256(data).hexdigest()


def update(payload):
    original = DATA.read_bytes()
    if payload.get("revision") != digest(original):
        raise ValueError("文章数据已在别处修改，请刷新后重试。")
    rows = json.loads(original)
    name = payload["file"]
    old = next((row for row in rows if row["file"] == name), None)
    if name and old is None:
        raise ValueError("找不到要编辑的稿件。")
    category, task = payload["category"], payload["sub"]
    if not any(row["category"] == category and row["sub"] == task for row in rows):
        raise ValueError("请选择已有栏目和二级任务。")
    row = dict(old or {"file": f"patindex-{uuid4().hex}.md", "tags": [], "impact": ""})
    row.update(
        title=payload["title"].strip(), category=category, sub=task,
        wechatUrl=payload["wechatUrl"].strip() or None, paperUrl=payload["paperUrl"].strip(),
    )
    if old:
        rows[rows.index(old)] = row
    else:
        index = max(i for i, existing in enumerate(rows) if existing["category"] == category)
        rows.insert(index + 1, row)
    save(rows, original)
    return row["file"]


def publish():
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("patindex.py")), "publish"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "PYTHONUTF8": "1"}, timeout=90,
    )
    if result.returncode:
        raise ValueError("发布未完成。本地修改仍在，请检查 Git 登录或分支状态。\n" + result.stderr.strip())


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, data, content_type="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def as_json(self, status, data):
        self.respond(status, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        if self.headers.get("Host") != self.server.authority:
            self.send_error(403)
            return
        if self.path == "/":
            html = Path(__file__).with_name("editor.html").read_text(encoding="utf-8")
            self.respond(200, html.replace("__EDITOR_TOKEN__", self.server.token).encode("utf-8"),
                         "text/html; charset=utf-8")
        elif self.path == "/articles":
            try:
                raw = DATA.read_bytes()
                rows = json.loads(raw)
                validate(rows)
                self.as_json(200, {"rows": rows, "revision": digest(raw)})
            except (OSError, ValueError) as error:
                self.as_json(500, {"error": str(error)})
        elif self.path == "/check":
            try:
                self.as_json(200, check_publish())
            except (OSError, ValueError) as error:
                self.as_json(400, {"error": str(error)})
        else:
            self.send_error(404)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.authority
                or self.headers.get("Origin") != self.server.url.rstrip("/")
                or not secrets.compare_digest(self.headers.get("X-PatIndex-Token", ""), self.server.token)):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 32768:
                raise ValueError("请求数据大小无效。")
            payload = json.loads(self.rfile.read(length))
            if self.path == "/save":
                self.as_json(200, {"file": update(payload)})
            elif self.path == "/check":
                self.as_json(200, check_publish(remote=True))
            elif self.path == "/publish":
                publish()
                self.as_json(200, {"message": "已推送，GitHub Pages 将自动部署。"})
            else:
                self.send_error(404)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
            self.as_json(400, {"error": str(error)})

    def log_message(self, *_):
        pass


def main():
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.authority = f"127.0.0.1:{server.server_port}"
        server.url = f"http://{server.authority}/"
        server.token = secrets.token_urlsafe(32)
        print(f"PatIndex 编辑器：{server.url}\n关闭此窗口即可退出。", flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
