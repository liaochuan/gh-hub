# AGENTS.md

## 项目定位

- Python >= 3.11，src-layout 包 `src/ghhub`；CLI 只有 `ghh` 一个命令，直接启动 FastAPI Web。
- GitHub 操作全部通过 REST API 完成，不操作本地 git。
- 前端是单文件 `src/ghhub/web/static/index.html`（原生 JS/CSS，无构建步骤）；必须通过 `ghh` 访问。
- 页面有三个独立入口：全部仓库（`#repos`）、Star 项目（`#stars`）、Fork 同步（`#forks`）。
- README、UI 文案以中文为主，新增文案保持中文。

## 常用命令

```powershell
pip install -e ".[dev]"          # 仅依赖变化时需要重装，源码改动即时生效
pytest -q                        # 全量测试，本机约 3 分钟
pytest tests/unit/test_config.py -q
pytest -q --ignore=tests/integration/test_web_server.py   # 跳过慢的 Windows 回归测试
ghh --config config.yaml
```

- 仓库没有配置 linter、formatter 或 typecheck（无 ruff、mypy 等），不要臆造命令。
- `tests/integration/test_web_server.py` 仅在 Windows 运行，会启动真实子进程并制造连接 RST，约 15 秒。
- 没有 CI 工作流；提交前在本地跑相关测试。
- CLI 只有 `web` 子命令；不要去恢复 `list` / `diff` / `sync` / `delete`。

## 架构要点

- 调用链：CLI/Web → `GitHubService`（`core/service.py`）→ `GitHubClient` + `github/*`。
- Web 每个请求新建一个 `GitHubService`，必须调用 `svc.close()` 释放 httpx 客户端。
- `GitHubClient` 是同步 httpx 客户端，支持 `get` / `get_all` / `post` / `patch` / `delete`。`async` 路由和 `diff_all_async` 内部仍调用同步 HTTP，不会真正并行；不要假设加 `async` 就获得并发。
- SSE 端点 `/api/repos/stream`、`/api/sync-stream`、`/api/delete-stream`、`/api/repos/delete-stream`、`/api/stars/unstar-stream` 使用同步生成器 + `StreamingResponse`；事件名为 `diff` / `progress` / `done`，改前端时保持协议一致。
- GitHub 401/403/5xx 在 `web/app.py` 统一映射为 HTTP 401/403/502；新增数据端点直接复用。
- `GET /health` 是无认证健康检查，不要把数据端点逻辑放进这里。
- Token 规则：Web 允许无 token 进入登录页；优先级为运行时登录 token > 环境变量 token，运行时 token 仅存内存。数据端点无 token 返回 401；登出不会清除环境变量 token。
- `web/server.py::run_server` 在 Windows 必须使用 `SelectorEventLoop`（规避 AcceptEx WinError 64 导致监听套接字关闭），有对应回归测试；不要简化成 `uvicorn.run` 或 `server.run`。默认 `access_log=False`，避免无关 404 探测刷日志；`--access-log` 可开启。
- 改名/删除只允许自己拥有且 `permissions.admin` 为真的仓库；`GitHubService.rename_repo` / `delete_repo_stream` 在服务端二次校验，不能只靠前端禁用按钮。
- `include` / `exclude` 只作用于 Fork 页；全部仓库和 Star 列表不过滤。

## 前端要点

- 状态：`activeTab`、`allRepos`、`starredRepos`、`starSelected`、`forksLoaded`、`forkDirty`。
- 全部仓库与 Star 的表格排序在前端本地完成（`allSortKey` / `starSortKey`），不要为排序重新请求 GitHub。
- `switchTab` / `activateTabFromHash` 负责 tab 与 hash；`showTab` 不写 hash，避免 hashchange 循环。
- 全部仓库页改名/删除成功后设置 `forkDirty = true`，下次进入 Fork 页重新拉取。
- Star 页的取消 Star 支持单个与批量，复用 `openSyncModal` / `consumeSseStream` 展示进度。
- 所有来自 GitHub 的仓库名、描述、错误信息必须经 `escapeHtml` / `escapeAttr` 后再插入 DOM。
- 改名和删除复用 `showDialog` 的 `input` 选项校验输入，不要另造弹窗体系。

## 配置陷阱

- `config.yaml` 不会自动发现：只有显式传 `--config <path>` 才读取。Docker CMD 已显式传 `/app/config.yaml`，路径不存在时会被忽略。
- `load_settings` 对未写或空列表的 `include` / `exclude` 返回 `None`，表示不过滤；修改这段逻辑时补 `tests/unit/test_config.py`。
- 代理优先级：`config.yaml` 的 `proxy` > `HTTPS_PROXY` > `HTTP_PROXY`。
- `.env` 由 python-dotenv 从 `ghhub/config.py` 所在目录向上查找；不要假设它一定读取当前工作目录的 `.env`。
- CLI 启动 Web 时 host 默认 `127.0.0.1`，可通过 `--host` 覆盖；Docker CMD 使用 `0.0.0.0` 以接受端口映射。

## 打包与部署

- `pyproject.toml` 通过 `[tool.setuptools.package-data]` 把 `web/static/*` 打进 wheel；改动后可用 `pip wheel . -w dist --no-deps` 检查。
- Dockerfile 执行 `pip install .`，CMD 为 `ghh --config /app/config.yaml --host 0.0.0.0 --port 8000`。
- `core/service.py` 直接 `import anyio`，但 `anyio` 不是显式依赖（经 httpx/starlette 传递）；不要因此删掉这项依赖。
- 本地开发使用 editable 安装即可，源码改动无需重新安装。

## 测试约定

- 单元/集成测试用 `respx` mock `https://api.github.com`；不要发真实 GitHub 请求。
- CLI 测试通过 `monkeypatch.setenv("GITHUB_TOKEN", ...)` 提供 token；Web 测试用 `create_app(Settings(...))` + `TestClient`。
- 新增 GitHub 模块时同步补 `tests/unit/test_repos.py`、`test_stars.py`、`test_manage.py`、`test_service.py` 与 `tests/integration/test_web.py`。
- 修改同步错误码、同步目标分支（上游默认分支同名）或 include/exclude 过滤时，同步更新 `tests/unit/test_sync.py`、`tests/unit/test_config.py` 和 `tests/integration/test_web.py`。

## Git

- 未经用户明确要求，不执行 commit / push / merge。
