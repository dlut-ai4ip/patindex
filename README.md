# PatIndex · 专利实务图谱

GitHub Pages 从 `main` 分支根目录部署。`index.html` 负责展示，`articles.json` 存放公开的文章索引。文章分类与覆盖统计会随索引更新。

## 更新文章

需要 Python 3.9 或更新版本、Git，以及本仓库的写权限。使用自己的 Git 账号克隆仓库并配置提交身份。

```bash
git clone git@github.com:dlut-ai4ip/patindex.git
cd patindex
```

- **Windows** 双击 `open-editor.cmd`。
- **macOS** 双击 `open-editor.command`。也可在终端运行 `python3 tools/editor.py`。

浏览器打开后，选「新增文章」或选择已有文章。填文章标题、主栏目与二级任务、公众号公开链接及论文原文链接。公众号链接可留空。稿件标识自动生成，已有文章的专题标签和实务影响由工具保留。

编辑器启动时会检查本机 Git、提交身份、`origin` 和 `main` 分支。首次使用可先点「检查 GitHub 推送」，用 Git 的试跑模式核对登录和远端状态。试跑不上传提交，正式推送仍受分支保护规则约束。

点击「保存」将修改写入本地索引。点击「提交并推送已保存修改」提交到 `main`，GitHub Pages 随后部署。关闭启动工具的窗口即可退出编辑器。

### 命令行用法

```bash
git pull --ff-only
python3 tools/patindex.py list "新颖性"
python3 tools/patindex.py add
```

已有文章用 `python3 tools/patindex.py edit <稿件标识>` 修改。稿件标识可通过 `list` 查询。输入时按回车保留现有值，公众号链接可在发表后补填。工具使用已有的主栏目和二级任务。

```bash
python3 tools/patindex.py validate
git diff -- articles.json
python3 tools/patindex.py publish -m "补充本周文章"
```

`publish` 提交 `articles.json` 并推送到 `origin/main`。如果推送因远端已有新提交被拒绝，先用 `git pull --rebase` 合并更新，解决冲突后再校验并重试。若组织要求通过 Pull Request 更新 `main`，请在分支上提交 `articles.json` 再开 PR。

本地预览时，运行 `python3 -m http.server --bind 127.0.0.1 8000`，再访问 `http://127.0.0.1:8000/`。
