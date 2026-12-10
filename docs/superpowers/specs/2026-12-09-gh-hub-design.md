# gh-hub 设计文档

日期：2026-12-09
状态：待用户确认

## 1. 背景

现有项目 `github-fork-sync`（命令 `gfs`）只关注 fork：CLI/Web 都围绕 fork 列表、差异对比、同步和批量删除。用户希望把它扩展为一个更通用的 GitHub 仓库管理面板：

- 打开网页即可直接看到当前账号的全部仓库，不需要在 GitHub 网页里多次跳转。
- 能看到当前账号 Star 的全部项目。
- 对全部仓库提供改名、删除和点击跳转 GitHub。
- 保留原有 fork 差异预览、同步、批量删除等能力。
- 移除 fork 专用 CLI 操作，只保留网页端；项目更名为 **gh-hub**，命令 **ghh**。

## 2. 目标

1. 项目、包、命令、页面标题、文档统一更名为 gh-hub / ghh。
2. Web 首页提供三个独立入口：全部仓库、Star 项目、Fork 同步。
3. 全部仓库页展示当前账号可访问的仓库及关键元数据，支持搜索、按更新时间排序。
4. 全部仓库页对“自己拥有的仓库”提供改名和删除；所有仓库都可点击跳转 GitHub。
5. Star 项目页只读展示当前账号 Star 的仓库，可点击跳转。
6. Fork 同步页完整保留现有行为（列表、筛选、diff、单仓/批量同步、批量删除、跳过面板、SSE）。
7. CLI 只保留 `ghh web`，删除 `list` / `diff` / `sync` / `delete` 等命令。
8. 现有测试全部迁移到新包名并通过；新增仓库列表、Star、改名、删除的单元与集成测试。

## 3. 非目标

- 不新增新建仓库、归档、修改可见性、转移仓库、star/unstar、fork 创建等操作。
- Star 页不做批量操作，也不做“取消 star”。
- 不引入前端构建工具或新框架，继续使用单文件原生 JS/CSS。
- 不改变 fork 同步的语义（仍按上游默认分支同名分支对比与 `merge-upstream`）。
- 不做配置自动迁移：`config.yaml` 的 include/exclude 仍按仓库全名匹配，用户自行决定是否更新改名后的条目。
- 不做多用户、多 Token 会话；保持现有单运行时 Token 模型。

## 4. 用户已确认的决策

- 新项目名 `gh-hub`，命令 `ghh`。
- 全部仓库与 Fork 同步是两个独立入口，不合并成一个列表。
- 全部仓库的操作范围是：改名、删除、点击跳转。
- Star 项目本期只需查看。

## 5. 由实现者决定的事项

这些是合理默认值，用户可在评审时推翻：

- Python 导入包目录由 `src/gfs` 改为 `src/ghhub`；发行包名为 `gh-hub`。
- 服务类 `ForkSyncService` 更名为 `GitHubService`，fork 相关方法保留原名。
- 全部仓库页默认按更新时间倒序，并提供关键字搜索（匹配全名和描述）；不额外做语言/可见性筛选。
- 删除采用逐行操作 + 二次确认，要求用户输入仓库全名确认；不做全仓库批量删除。Fork 页原有的批量取消 fork 保持不变。
- 改名和删除只允许作用于“当前登录用户自己拥有（`owner.login == 当前用户`）且具备 admin 权限”的仓库；协作者仓库仍会展示，但操作按钮禁用并提示原因。
- 改名成功后前端就地更新该行与全名，不自动刷新整个列表。
- 页面使用 hash 路由（`#repos` / `#stars` / `#forks`），刷新后停留在当前入口。
- 移除 `rich` 直接依赖，CLI 只保留 Typer。
- 一并修复打包：在 `pyproject.toml` 增加 package-data，把 `web/static/*` 打进 wheel；新增一条安装后可读取 `index.html` 的测试。
- Dockerfile 的 `CMD` 改为 `["ghh", "web", "--config", "/app/config.yaml", "--port", "8000"]`；`load_settings` 对不存在的路径不报错，未挂载配置时行为不变。
- 一并修复 `load_settings` 的空列表 bug：未写 `include` / `exclude` 或写成空列表时视为不过滤，而不是“排除全部”，并补 `test_config.py`。
- 全仓库页改名/删除成功后，把 Fork 页标记为待刷新；下次切到 Fork 页时重新拉取列表，避免旧 `full_name` 继续触发 diff/sync 404。

## 6. 命名与迁移

| 项目 | 旧 | 新 |
|---|---|---|
| 项目名 | github-fork-sync | gh-hub |
| 发行包 | github-fork-sync | gh-hub |
| 导入包 | gfs | ghhub |
| 命令 | gfs | ghh |
| 服务类 | ForkSyncService | GitHubService |
| Web 标题 | GitHub Fork Sync | gh-hub |
| Docker 镜像标签 | github-fork-sync | gh-hub |

迁移要求：

- `pyproject.toml` 的 `name`、`description`、`[project.scripts]` 更新；`[project.scripts]` 为 `ghh = "ghhub.cli.app:app"`。
- 所有 `from gfs...` / `import gfs...` 改为 `ghhub`，包括源码与测试。
- `src/gfs` 目录整体移动为 `src/ghhub`；旧的 `src/github_fork_sync.egg-info` 为未跟踪构建产物，删除后重新安装即可。
- Dockerfile 的标签、说明与 `CMD` 改为 `["ghh", "web", "--port", "8000"]`。
- README 重写标题、功能列表、安装/卸载命令、使用说明；CLI 部分只保留 `ghh web`。
- AGENTS.md 更新项目定位、命令、调用链和架构说明中的旧名称。
- `config.yaml` 键名、`.env` 变量 `GITHUB_TOKEN`、Docker 环境变量保持不变。

## 7. 信息架构与界面

### 7.1 顶部导航

登录后显示应用标题 `gh-hub` 和三个 tab：

- 全部仓库
- Star 项目
- Fork 同步

右上角保留当前用户头像、用户名链接和登出按钮。tab 状态写入 URL hash，刷新后恢复。

### 7.2 全部仓库（`#repos`）

数据来源：`GET /api/repos/all`。

表格列：

- 仓库：名称链接到 GitHub；附带 `私有`、`归档`、`Fork` 徽章。
- 描述：截断显示，悬停看全文。
- 语言：无语言显示 `—`。
- 更新时间：显示为本地日期。
- 操作：`改名`、`删除`；协作者仓库禁用并提示“只能操作自己拥有的仓库”。

交互：

- 顶部搜索框按全名/描述即时过滤。
- 默认按更新时间倒序。
- 空态、加载态、错误态各自独立展示；加载失败可重试。
- 点击仓库名或“打开”在新标签页打开 GitHub。
- 改名：弹窗预填当前名称，校验 `^[A-Za-z0-9._-]{1,100}$` 且不是 `.` / `..`；提交后调用改名接口。成功后更新行、名称和链接，并提示新全名；失败展示 GitHub 返回的可读原因（重名 422、权限 403、不存在 404、网络错误）。
- 删除：弹窗展示仓库全名和不可恢复警告，要求输入仓库全名后才能确认；成功后从列表移除该行；失败保留该行并显示错误。

### 7.3 Star 项目（`#stars`）

数据来源：`GET /api/stars`。

表格列：仓库（链接）、描述、语言、Stars、更新时间、打开。

只读，无操作按钮；支持关键字搜索；空态文案为“还没有 Star 任何项目”。

### 7.4 Fork 同步（`#forks`）

完整复用现有页面能力：统计卡片、状态筛选、搜索、排序、选择、diff 展开、单仓/批量同步、批量取消 fork、跳过仓库面板、SSE 流式 diff 与同步进度。

实现方式：把现有主内容区整体移入 Fork tab 容器；首次切到该 tab 时才发起列表请求和 SSE，切走不中断已建立的流，但刷新按钮只刷新当前 tab。现有 DOM id 与事件绑定尽量保留，减少回归。

## 8. 后端设计

### 8.1 数据模型（`core/models.py`）

新增：

```python
class UserRepo(BaseModel):
    full_name: str
    name: str
    owner: str
    description: str | None = None
    private: bool = False
    fork: bool = False
    archived: bool = False
    disabled: bool = False
    language: str | None = None
    stargazers_count: int = 0
    default_branch: str = "main"
    html_url: str
    updated_at: str | None = None
    can_manage: bool = False

class StarredRepo(BaseModel):
    full_name: str
    owner: str
    description: str | None = None
    language: str | None = None
    stargazers_count: int = 0
    html_url: str
    updated_at: str | None = None

class RenameResult(BaseModel):
    repo_full_name: str
    new_full_name: str | None = None
    success: bool
    message: str
    error_code: str | None = None
```

`can_manage` 由后端计算：`owner.login == 当前登录用户` 且 `permissions.admin` 为真。`DeleteResult` 复用。

### 8.2 GitHub 访问层

新增模块：

- `github/user_repos.py`
  - `list_user_repos(client) -> list[UserRepo]`
  - 调 `GET /user/repos?per_page=100&type=all&sort=updated`，通过现有 `client.get_all` 分页。
  - 只映射展示需要的字段，不额外请求详情，避免 N+1。
- `github/stars.py`
  - `list_starred(client) -> list[StarredRepo]`
  - 调 `GET /user/starred?per_page=100&sort=updated&direction=desc`。
- `github/manage.py`
  - `rename_repo(client, owner, repo, new_name) -> RenameResult`
    - 调 `PATCH /repos/{owner}/{repo}`，body `{"name": new_name}`。
    - 成功从响应读取新的 `full_name`。
    - 映射 403/404/422/429 为结构化错误。
  - `delete_repo(client, full_name) -> DeleteResult`
    - 调 `DELETE /repos/{full_name}`，错误映射与现有 `delete_fork_by_name` 一致。
    - 复用现有实现，避免两套删除逻辑。

### 8.3 服务层（`core/service.py`）

`GitHubService` 新增：

- `list_user_repos() -> list[UserRepo]`
- `list_starred_repos() -> list[StarredRepo]`
- `rename_repo(full_name: str, new_name: str) -> RenameResult`
  - 先拉取一次全部仓库，确认目标存在、属于当前用户且 `can_manage`；否则返回失败结果，不发出 PATCH。
- `delete_repo_stream(names: list[str]) -> Iterator[tuple[DeleteResult, int, int]]`
  - 先拉取一次全部仓库，建立“可管理仓库”白名单；不在白名单的名称返回失败，不发出 DELETE。
  - 与现有 `delete_stream`（fork 白名单）并存，互不影响。

需要登录用户信息：`GitHubService` 懒加载当前登录用户 `login`（`GET /user`），用于 `can_manage` 计算；结果缓存在实例内（每个请求一个实例，生命周期短）。

include/exclude 过滤只作用于 fork 列表，不作用于全部仓库和 Star 列表。

### 8.4 Web API

新增：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/repos/all` | 返回 `{repos: UserRepo[]}` |
| GET | `/api/stars` | 返回 `{repos: StarredRepo[]}` |
| POST | `/api/repos/{owner}/{repo}/rename` | body `{new_name}`，返回 `RenameResult` |
| POST | `/api/repos/delete-stream` | body `{repos: string[]}`，SSE 逐个返回删除进度 |

保留：

- `GET /api/repos/basic`、`/api/repos`、`/api/repos/stream`
- `GET /api/repos/{owner}/{repo}/diff`
- `POST /api/repos/{owner}/{repo}/sync`
- `POST /api/sync-all`、`POST /api/sync-stream`
- `POST /api/delete-stream`（fork 批量删除）
- 所有认证端点

约定：

- 新增数据端点同样走 `_resolve_token()`，无 Token 返回 401。
- 每个请求新建服务并 `close()`。
- `GitHub` 401 统一映射为 HTTP 401，前端回到登录页；403 返回 HTTP 403，detail 为可读原因（速率限制单独提示）；其它 HTTP 错误映射为对应状态码，网络错误映射为 502。该映射覆盖新旧数据端点，并补集成测试。
- `/api/repos/all`、`/api/stars` 直接返回列表，不分页给前端；GitHub 侧已通过 `get_all` 取全量。
- 改名失败用 200 + `success=false`，避免前端需要处理两套错误结构；参数缺失/格式非法返回 400。
- 删除 SSE 事件名沿用 `progress` / `done`，数据结构与现有删除流一致。

## 9. 错误处理

| 场景 | 处理 |
|---|---|
| Token 缺失/失效 | 缺失 401；GitHub 返回 401 时统一映射为 401，前端回到登录页 |
| Token 权限不足 | 列表请求 403，前端错误态提示检查 Token 权限 |
| 改名重名（422） | “名称已被占用或不符合 GitHub 规则” |
| 改名权限不足（403） | “需要该仓库的 admin 权限” |
| 仓库已不存在（404） | “仓库不存在或无权访问” |
| 速率限制（403 + `X-RateLimit-Remaining: 0`） | “触发 GitHub 速率限制，请稍后重试” |
| 网络错误 | 结构化失败，保留当前列表并允许重试 |
| 非自己拥有的仓库 | 后端拒绝改名/删除；前端按钮禁用 |

## 10. 安全评估

新增的改名和删除是破坏性操作，影响面比原 fork 删除更大。主要风险：

1. **越权/误删**：接口若直接使用前端传入的 `owner/repo`，可能删除或改名当前 Token 可访问但不应操作的仓库（例如协作者仓库）。
   - 缓解：服务端每次先拉取 `/user/repos`，校验目标属于当前登录用户且 `permissions.admin`；不满足直接失败，不发出写请求。
2. **CSRF/XSS 放大**：页面一旦被注入脚本，可以借用户的 Token 改名或删除仓库。
   - 缓解：继续只监听 `127.0.0.1`；所有来自 GitHub 的文本在插入 DOM 前经过现有 `escapeHtml` / `escapeAttr`；删除要求输入仓库全名；不把 Token 写入 localStorage 或页面。
   - 残余风险：本地浏览器被恶意扩展或本机其他进程控制时无法防御；符合本地单用户工具的定位。
3. **路径注入**：`owner` / `repo` 来自路由参数，用于拼接 GitHub API 路径。
   - 缓解：改名/删除前先在全量仓库列表中精确匹配 `full_name`，未命中不拼接写请求；新名称用正则校验。
4. **敏感信息**：不新增日志输出 Token；错误信息只保留 GitHub 状态码与可读原因。

风险等级：中。以上缓解后再进入实现；用户知悉并同意后继续。

## 11. 测试计划

| 文件 | 内容 |
|---|---|
| `tests/unit/test_repos.py` | 全仓库列表字段映射、分页、私有/归档/fork、`can_manage` |
| `tests/unit/test_stars.py` | Star 列表字段映射、分页、空列表 |
| `tests/unit/test_manage.py` | 改名成功/422/403/404/网络错误；删除成功/失败映射 |
| `tests/unit/test_service.py` | 新服务方法；非自己仓库拒绝改名；删除白名单 |
| `tests/integration/test_web.py` | `/api/repos/all`、`/api/stars`、改名、删除流的认证与结果；静态页面可读取；GitHub 401 映射为 401 |
| `tests/integration/test_cli.py` | 只保留 `web` 命令；旧命令不存在；启动路径 |
| `tests/unit/test_config.py` | 未写/空 include、exclude 视为不过滤；显式名单仍生效 |
| 全量既有测试 | 导入路径从 `gfs` 改为 `ghhub`，断言保持 |

约定：

- 继续使用 `respx` mock `https://api.github.com`。
- 不新增真实网络请求。
- 修改同步/过滤语义时同步更新相关既有测试。

## 12. 文档与交付

- README：重命名为 gh-hub，更新功能列表、安装/卸载、`ghh web` 用法、三个 tab 说明、改名/删除权限说明、Docker 命令。
- AGENTS.md：更新项目定位、命令、包路径、服务类名、测试约定。
- Dockerfile：标签、说明、CMD；`pyproject.toml` 增加 package-data，确保静态页面进入 wheel。
- 工作流产物：本设计文档与后续计划文件，随变更一起回流，是否保留由用户决定。

## 13. 验收标准

1. `ghh web --config config.yaml` 可启动，页面标题为 gh-hub。
2. 登录后默认看到全部仓库列表，不经过额外跳转；搜索和跳转可用。
3. 自己拥有的仓库可改名、可删除；协作者仓库操作禁用；失败有可读提示。
4. Star 项目页展示当前账号全部 Star 项目，可跳转。
5. Fork 同步页功能与改造前一致，既有测试通过。
6. `ghh list` / `ghh diff` / `ghh sync` / `ghh delete` 不再存在。
7. `pytest -q --ignore=tests/integration/test_web_server.py` 通过；Windows 回归测试单独通过。
8. `pip install .` 后的 wheel 含 `web/static/index.html`，`create_app()` 不会因静态目录缺失报错；Docker 镜像可启动并加载页面。
9. `ghh web --config config.yaml` 在配置未写 include/exclude 时，Fork 页展示全部 fork。
