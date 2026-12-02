"""Edit the PatIndex article index and publish it with Git."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlsplit


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "articles.json"
FIELDS = {"file", "title", "category", "sub", "tags", "impact", "paperUrl", "wechatUrl"}
IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*\.md")


def public_url(value):
    if not isinstance(value, str) or not value or any(ch.isspace() or ord(ch) < 32 for ch in value):
        return None
    url = urlsplit(value)
    if url.scheme in {"http", "https"} and url.hostname and not url.username and not url.password:
        return url
    return None


def validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("articles.json 应包含至少一条文章记录。")
    ids = set()
    wechat_urls = set()
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.keys() != FIELDS:
            raise ValueError(f"第 {number} 条记录字段有误。")
        name = row["file"]
        if not isinstance(name, str) or not IDENTIFIER.fullmatch(name) or name in ids:
            raise ValueError(f"第 {number} 条记录的标识无效或重复：{name!r}")
        ids.add(name)
        for field in ("title", "category", "sub"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError(f"{name} 缺少 {field}。")
        if not isinstance(row["impact"], str):
            raise ValueError(f"{name} 的实务影响须为文字，可留空。")
        tags = row["tags"]
        if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
            raise ValueError(f"{name} 的 tags 必须是字符串数组。")
        if len(tags) != len(set(tags)):
            raise ValueError(f"{name} 的 tags 有重复项。")
        if not public_url(row["paperUrl"]):
            raise ValueError(f"{name} 的论文原文链接无效。")
        link = row["wechatUrl"]
        if link is None:
            continue
        url = public_url(link)
        if not url or url.scheme != "https" or url.netloc != "mp.weixin.qq.com":
            raise ValueError(f"{name} 需要微信文章的公开分享链接。")
        params = parse_qs(url.query)
        short = re.fullmatch(r"/s/[A-Za-z0-9_-]+", url.path)
        long = url.path == "/s" and {"__biz", "mid", "idx", "sn"} <= params.keys()
        if not (short or long) or {"token", "pass_ticket", "key", "uin"} & {k.lower() for k in params}:
            raise ValueError(f"{name} 需要微信文章的公开分享链接。")
        if link in wechat_urls:
            raise ValueError(f"{name} 的微信文章链接已用于另一条记录。")
        wechat_urls.add(link)


def save(rows, original):
    validate(rows)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(rows, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.close()
            if DATA.read_bytes() != original:
                raise ValueError("编辑期间数据文件已变化。请重新打开工具再保存。")
            temporary.replace(DATA)
        finally:
            temporary.unlink(missing_ok=True)


def prompt(label, default=None):
    hint = f" [{default}]" if default else ""
    entered = input(f"{label}{hint}：").strip()
    return entered or default or ""


def select(label, choices, default=None):
    print(f"\n{label}")
    for index, item in enumerate(choices, 1):
        print(f"  {index}. {item}")
    default_index = str(choices.index(default) + 1) if default in choices else None
    while True:
        answer = prompt("输入序号", default_index)
        if answer.isdecimal() and 1 <= int(answer) <= len(choices):
            return choices[int(answer) - 1]
        print("请输入列表中的序号。")


def edit(rows, name=None):
    old = next((row for row in rows if row["file"] == name), None)
    if name is not None and old is None:
        raise ValueError(f"找不到 {name}。用 list 搜索稿件标识。")
    if old is None:
        name = prompt("稿件标识（例如 sample2026_prior_art.md）")
        if not IDENTIFIER.fullmatch(name) or any(row["file"] == name for row in rows):
            raise ValueError("稿件标识无效或已存在，请使用唯一的 .md 标识。")
    old_values = old or {}
    title = prompt("文章标题", old_values.get("title"))
    categories = list(dict.fromkeys(row["category"] for row in rows))
    category = select("主栏目", categories, old_values.get("category"))
    tasks = list(dict.fromkeys(row["sub"] for row in rows if row["category"] == category))
    task = select("二级任务", tasks, old_values.get("sub"))
    tags = prompt("专题标签（逗号分隔，输入 - 清除）", ", ".join(old_values.get("tags", [])))
    impact = prompt("实务影响（一句话）", old_values.get("impact"))
    paper = prompt("论文原文链接", old_values.get("paperUrl"))
    wechat = prompt("公众号分享链接（可空，输入 - 清除）", old_values.get("wechatUrl"))
    record = dict(
        file=name, title=title, category=category, sub=task,
        tags=[] if tags == "-" else [tag.strip() for tag in re.split("[,，]", tags) if tag.strip()],
        impact=impact, paperUrl=paper, wechatUrl=None if wechat in {"", "-"} else wechat,
    )
    if old is None:
        last_in_category = max(index for index, row in enumerate(rows) if row["category"] == category)
        rows.insert(last_in_category + 1, record)
    else:
        rows[rows.index(old)] = record


def git(*args, capture=False):
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args], check=True, text=True, capture_output=capture,
    )
    return result.stdout.strip() if capture else None


def require_publish_repo():
    try:
        root = git("rev-parse", "--show-toplevel", capture=True)
    except subprocess.CalledProcessError:
        raise ValueError("请先用 Git 克隆 PatIndex 仓库，再运行编辑器。") from None
    if Path(root).resolve() != ROOT:
        raise ValueError("请在独立克隆的 PatIndex 仓库中运行编辑器。")
    if git("branch", "--show-current", capture=True) != "main":
        raise ValueError("请切换到发布仓库的 main 分支。")
    try:
        git("remote", "get-url", "--push", "origin", capture=True)
    except subprocess.CalledProcessError:
        raise ValueError("仓库未配置 origin，请从 GitHub 克隆 PatIndex。") from None
    try:
        git("var", "GIT_AUTHOR_IDENT", capture=True)
        git("var", "GIT_COMMITTER_IDENT", capture=True)
    except subprocess.CalledProcessError:
        raise ValueError("请先在本仓库配置 Git 的 user.name 和 user.email。") from None


def publish(message):
    require_publish_repo()
    if git("status", "--porcelain", "--", DATA.name, capture=True):
        git("diff", "HEAD", "--stat", "--", DATA.name)
        git("commit", "--only", "-m", message, "--", DATA.name)
    git("push", "origin", "main")


def main():
    parser = argparse.ArgumentParser(description="PatIndex 文章索引维护工具")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="查找稿件标识")
    listing.add_argument("query", nargs="?", default="")
    commands.add_parser("add", help="交互式新增一篇文章")
    update = commands.add_parser("edit", help="按稿件标识修改文章")
    update.add_argument("name")
    commands.add_parser("validate", help="检查数据及链接格式")
    release = commands.add_parser("publish", help="提交文章数据并推送 origin/main")
    release.add_argument("-m", "--message", default="Update PatIndex articles")
    args = parser.parse_args()
    try:
        original = DATA.read_bytes()
        rows = json.loads(original)
        validate(rows)
        if args.command == "list":
            query = args.query.casefold()
            for row in rows:
                if query in " ".join((row["file"], row["title"], row["category"], row["sub"])).casefold():
                    print(f"{row['file']}  {row['title']}")
        elif args.command in {"add", "edit"}:
            edit(rows, getattr(args, "name", None))
            save(rows, original)
            print("已保存 articles.json。可用 git diff 检查，再运行 publish。")
        elif args.command == "publish":
            publish(args.message)
        else:
            print(f"校验通过，共 {len(rows)} 篇文章。")
    except (ValueError, OSError, EOFError, KeyboardInterrupt) as error:
        print(f"操作未完成。{error}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError:
        print("Git 操作未完成。请查看 Git 输出。本地编辑和已创建的提交仍保留。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
