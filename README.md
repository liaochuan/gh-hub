# gh-hub

一个基于 GitHub REST API 的仓库管理面板：在浏览器里查看当前账号的全部仓库和 Star 项目，管理仓库改名与删除，并保留 fork 差异预览、同步与批量取消能力。

## 功能特性

- **全部仓库**：展示当前账号可访问的全部仓库，支持按仓库名/描述搜索、按更新时间排序、点击跳转 GitHub，并用徽章标记私有、归档与 fork。
- **仓库操作**：对自己拥有且具备 admin 权限的仓库可改名、删除；删除需要输入完整仓库名二次确认，不可恢复。
- **Star 项目**：查看当前账号 Star 的全部仓库，展示描述、语言、Star 数与更新时间；支持按 Stars / 更新时间排序，以及单个或批量取消 Star。
- **Fork 差异**：按上游默认分支同名分支对比，展示落后/超前的 commit 数量与提交详情。
- **安全同步**：通过 GitHub `merge-upstream` API 执行同步，无需本地 git 操作。
- **批量管理**：Fork 页支持单仓/批量同步、批量取消 fork，并展示逐条进度。
- **SSE 流式进度**：Fork 差异、同步、删除与取消 Star 通过 Server-Sent Events 逐条推送，避免长时间空白等待。
- **登录页**：未配置 Token 时可在页面输入；运行时 Token 仅保存在服务端内存。
- **网络代理**：支持 HTTP/HTTPS 代理（SOCKS5 需额外安装 `httpx[socks]`）。
- **Docker 部署**：提供 Dockerfile，仅以 Web 模式运行。

## 界面预览

**登录页**（未配置 Token 时显示）

![登录页](images/login.png)

**全部仓库**（搜索、排序、改名与删除）

![全部仓库](images/all.png)

**Star 项目**（本地排序、单个或批量取消 Star）

![Star 项目](images/star.png)

**Fork 同步**（统计卡片、状态筛选与差异预览）

![Fork 同步](images/fork.png)

## 界面入口

登录后有三个独立入口，使用 URL hash 记住当前视图：

- `#repos`：全部仓库
- `#stars`：Star 项目
- `#forks`：Fork 同步

全部仓库与 Star 项目不受 `config.yaml` 的 `include` / `exclude` 过滤影响；过滤只作用于 Fork 同步页。

## 安装

### 前置要求

- Python >= 3.11
- GitHub Personal Access Token（classic PAT 或 fine-grained PAT）
  - Web 模式可选：未设置时启动后显示登录页
  - 读取公开仓库至少需要 `public_repo`；私有仓库、同步 fork 需要 `repo`
  - 改名/删除自己拥有的仓库需要该仓库的 admin 权限；删除还需 `delete_repo`（classic PAT）或 `Administration: Read and write`（fine-grained PAT）
  - 同步包含 `.github/workflows/` 的仓库还需 `workflow` 权限

### 安装步骤

```powershell
git clone <repo-url>
cd gh-hub
pip install -e ".[dev]"
```

安装后 `ghh` 命令加入 PATH。

### 更新与卸载

```powershell
# 源码改动即时生效；依赖变化时重装
pip install -e ".[dev]"

# 卸载
pip uninstall gh-hub
```

## 快速开始

```powershell
# 使用环境变量中的 Token
$env:GITHUB_TOKEN = "ghp_your_token"
ghh

# 或不设置 Token，启动后在登录页输入
ghh --port 8000
```

浏览器会自动打开 `http://127.0.0.1:8000`。

CLI 直接启动 Web：

```bash
ghh [--host 127.0.0.1] [--port 8000] [--config config.yaml] [--access-log]
```

`--host` 默认 `127.0.0.1`；容器内使用 `0.0.0.0` 才能接受端口映射。默认不输出 uvicorn 请求访问日志（例如扫描器探测 `/v1/models` 的 404）；需要排查请求时加 `--access-log`。

原先的 `list` / `diff` / `sync` 命令已移除，全部操作在网页端完成。

## 配置

### GitHub Token

`GITHUB_TOKEN` 通过环境变量或 `.env` 提供：

```powershell
# PowerShell
$env:GITHUB_TOKEN = "ghp_your_token"

# Linux/macOS
export GITHUB_TOKEN=ghp_your_token
```

也可以启动后在登录页输入。登录页 Token 只保存在服务端内存，重启后需要重新登录。

### config.yaml

只有显式传入 `--config` 才会读取配置文件：

```yaml
# 仅处理列出的 fork（与 exclude 互斥，include 优先）
include:
  - my-user/project-a

# 排除列出的 fork
exclude:
  - my-user/old-project

# Web 端口，默认 8000
web_port: 8000

# 是否在 Fork 页展示被跳过的仓库，默认 true
show_skipped: true

# 代理（优先级高于环境变量）
proxy: http://127.0.0.1:7890
```

过滤规则：

- `include` 非空时只处理列表中的 fork
- 否则 `exclude` 非空时排除列表中的 fork
- 未配置或配置为空列表时不过滤
- 规则只作用于 Fork 同步页

### 网络代理

优先级：`config.yaml` 的 `proxy` > `HTTPS_PROXY` > `HTTP_PROXY`。

```yaml
proxy: http://127.0.0.1:7890
proxy: https://proxy.example.com
proxy: socks5://127.0.0.1:1080
```

`http://` 与 `https://` 代理开箱即用；使用 `socks5://` 前需额外安装 SOCKS 支持：`pip install "httpx[socks]"`。

### Docker

```bash
docker build -t gh-hub .

docker run -d \
  --name gh-hub \
  -p 8000:8000 \
  -e GITHUB_TOKEN=ghp_your_token \
  -e HTTPS_PROXY=http://host.docker.internal:7890 \
  -v $(pwd)/config.yaml:/app/config.yaml:ro \
  gh-hub
```

容器内默认以 `ghh --config /app/config.yaml --host 0.0.0.0 --port 8000` 启动；`--host 0.0.0.0` 让端口映射可用，未挂载配置文件时该路径不存在，程序会自动忽略。

## 使用说明

### 全部仓库

- 默认按更新时间倒序；点击“更新时间”表头可在升序/降序间切换，排序在浏览器本地完成，不会重新请求 GitHub。
- 搜索框匹配仓库全名和描述。
- 仓库名可点击跳转 GitHub，不额外提供“打开”按钮。
- 可见性、归档、fork 使用徽章标记。
- 只有自己拥有且具备 admin 权限的仓库，“改名”“删除”按钮才可用。
- 改名成功后列表就地更新；重名、权限不足、仓库不存在会显示 GitHub 返回的可读原因。
- 删除需要输入完整仓库名确认，成功后从列表移除。

### Star 项目

展示仓库、描述、语言、Star 数、更新时间，点击仓库名跳转；支持关键字搜索。

- 点击“Stars”或“更新时间”表头排序，再次点击切换升/降序，排序在本地完成。
- 勾选单个或多个仓库后点击“取消 Star”批量操作，行内也可单个取消。
- 批量确认弹窗列出数量与仓库名；确认后流式显示进度，成功的仓库从列表移除。
- 取消 Star 不会删除仓库，可随时在 GitHub 重新 Star。

### Fork 同步

- 实时读取当前账号的 fork 列表，按 `include` / `exclude` 过滤。
- 顶部统计卡片展示全部仓库/落后/分叉/超前/错误/已同步数量，点击卡片可按该状态筛选。
- 支持按仓库名或上游搜索，按状态筛选，以及按落后数、超前数、名称或状态排序。
- 展示落后/超前 commit 与同步状态，可展开查看提交详情。
- 支持查看差异、单仓同步、批量同步、批量取消 fork；同步与取消均逐条显示进度。
- 无法获取详情的 fork 会进入「已跳过」面板并显示原因；可通过 `show_skipped: false` 关闭。
- 取消 fork 会直接删除 GitHub 上的 fork 仓库，不可恢复。
- 在全部仓库页改名或删除 fork 后，切回 Fork 页会自动重新拉取列表。

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/` | Web 首页 |
| `GET` | `/health` | 健康检查，返回 `{"status": "ok"}`，无需认证 |
| `GET` | `/api/auth/check` | 检查认证状态 |
| `POST` | `/api/auth/login` | 验证并保存运行时 Token |
| `POST` | `/api/auth/logout` | 清除运行时 Token |
| `GET` | `/api/user` | 当前用户信息 |
| `GET` | `/api/repos/all` | 当前账号可访问的全部仓库 |
| `GET` | `/api/stars` | 当前账号 Star 的全部仓库 |
| `POST` | `/api/stars/unstar-stream` | SSE 流式取消 Star（body: `{"repos": [...]}`） |
| `POST` | `/api/repos/{owner}/{repo}/rename` | 重命名仓库（body: `{"new_name": "..."}`） |
| `POST` | `/api/repos/delete-stream` | SSE 流式删除自己拥有的仓库（全部仓库页） |
| `GET` | `/api/repos/basic` | fork 列表与跳过仓库（不含 diff） |
| `GET` | `/api/repos` | 全部 fork 及差异信息 |
| `GET` | `/api/repos/stream` | SSE 流式推送 diff |
| `GET` | `/api/repos/{owner}/{repo}/diff` | 指定 fork 的差异详情 |
| `POST` | `/api/repos/{owner}/{repo}/sync` | 同步指定 fork |
| `POST` | `/api/sync-all` | 批量同步 |
| `POST` | `/api/sync-stream` | SSE 流式推送同步进度 |
| `POST` | `/api/delete-stream` | SSE 流式删除 fork（Fork 同步页） |

数据端点需要认证：优先使用登录页输入的运行时 Token，其次使用环境变量 `GITHUB_TOKEN`；未认证返回 `401`。

SSE 端点会推送 `diff`（逐条差异）或 `progress`（逐条操作进度）事件，全部完成后推送一次 `done`。

## 错误处理

| 状态码 | 含义 | 建议 |
|--------|------|------|
| 401 | Token 无效或已过期 | 重新登录 |
| 403 | 权限不足或触发速率限制 | 检查 Token scope，稍后重试 |
| 404 | 仓库不存在、缺少同名分支或无共同祖先 | 检查仓库名与分支名 |
| 409 | 合并冲突 | fork 已分叉，需要本地解决 |
| 422 | 同名分支不存在、名称冲突或缺少 `workflow` scope | 按错误信息处理 |
| 502 | 无法连接 GitHub，或 GitHub 返回 5xx | 检查网络/代理，稍后重试 |

## 项目结构

```text
gh-hub/
├── src/ghhub/
│   ├── cli/app.py             # ghh 命令（仅启动 Web）
│   ├── web/
│   │   ├── app.py             # FastAPI 应用工厂与 GitHub 错误映射
│   │   ├── routes.py          # API 路由、SSE、TokenManager
│   │   ├── server.py          # Uvicorn 启动（Windows 事件循环适配）
│   │   └── static/
│   │       ├── index.html     # 单页前端（三个入口）
│   │       └── favicon.svg
│   ├── core/
│   │   ├── models.py          # Pydantic 模型
│   │   └── service.py         # GitHubService 业务编排
│   ├── github/
│   │   ├── client.py          # GitHub HTTP 客户端（分页、重试、代理）
│   │   ├── repos.py           # fork 发现与跳过收集
│   │   ├── user_repos.py      # 全部仓库
│   │   ├── stars.py           # Star 项目与取消 Star
│   │   ├── manage.py          # 仓库改名与删除
│   │   ├── delete.py          # fork 删除
│   │   ├── compare.py         # 差异对比
│   │   └── sync.py            # 同步执行
│   └── config.py              # 配置加载
├── tests/
├── images/                    # README 截图
├── Dockerfile
├── config.yaml
├── .env.example
└── pyproject.toml
```

## 开发

```powershell
pytest -q                                                # 全量测试，本机约 3 分钟
pytest -q --ignore=tests/integration/test_web_server.py  # 跳过 Windows 专用回归测试
pytest -q --cov=ghhub --cov-report=term-missing
```

`tests/integration/test_web_server.py` 会启动真实子进程，仅支持 Windows。

技术栈：httpx、Typer、FastAPI、Uvicorn、Pydantic v2、python-dotenv、PyYAML；测试使用 pytest + respx。

## 许可证

MIT
