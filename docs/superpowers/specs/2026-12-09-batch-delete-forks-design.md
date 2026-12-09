# 批量取消 fork 设计

## 目标

在 `gfs web` 的仓库列表中，允许手动勾选多个 fork，经二次确认后通过 GitHub API
逐个删除这些 fork 仓库，并在结束后汇总成功/失败清单。

## 非目标

- 不提供 CLI 批量删除命令。
- 不删除本地 git 配置或工作区，只删除 GitHub 上的仓库。
- 不自动判断「该不该删」，删除对象完全由用户勾选。
- 不并发删除；逐个执行，避免触发 GitHub 次级限流。

## 用户流程

1. 用户勾选任意 fork（不再限制「落后 > 0」）。
2. 点击工具栏「取消 fork (n)」。
3. 弹窗列出所有将删除的仓库名，并提示不可恢复；用户点「删除 n 个仓库」确认。
4. 进度弹窗逐条显示结果。
5. 结束后关闭进度弹窗，弹出汇总：成功清单 + 失败清单（含失败原因）。
6. 成功删除的仓库从当前列表移除；失败项保留。

## 服务端

### 客户端

`GitHubClient.delete(path: str) -> None`

- 调用 `DELETE`，GitHub 成功返回 `204 No Content`，因此不能调用 `.json()`。
- 复用现有 `_request` 的重试逻辑。

### 删除模块

新增 `src/gfs/github/delete.py`：

```python
def delete_fork(client: GitHubClient, repo: RepoInfo) -> DeleteResult
```

- 成功返回 `success=True`，消息「已删除」。
- `403` → 提示 token 缺少 `delete_repo` 权限。
- `404` → 提示仓库不存在或无权访问。
- 其它 HTTP 错误与网络错误转为失败结果，不抛出到路由层。

### 模型

新增 `DeleteResult`：

```python
class DeleteResult(BaseModel):
    repo_full_name: str
    success: bool
    message: str
    error_code: str | None = None
```

### 服务层

`ForkSyncService` 新增：

```python
def delete(self, repo: RepoInfo) -> DeleteResult
def delete_stream(self, repos_to_delete: list[str]) -> Iterator[tuple[DeleteResult, int, int]]
```

`delete_stream` 先调用 `list_fork_names()` 建立白名单：

- 只读取 `/user/repos` 列表端点，不逐个请求仓库详情，避免 N+1。
- 只有出现在当前 fork 列表（已应用 include/exclude）中的仓库才允许删除。
- 不在白名单内的名称直接返回失败结果，不发出任何 DELETE 请求。
- 列表校验本身失败时，也为每个请求项返回 `validation_failed` 失败结果，并正常发送 `done`，避免 SSE 建立后直接断开。
- 输出顺序与请求顺序一致，`total` 为请求数量，`current` 从 1 开始。

这一层是安全边界：即使调用方传入任意 `owner/repo`，也不会删除白名单之外的对象。

### 路由

新增 `POST /api/delete-stream`：

- 请求体：`{"repos": ["owner/repo", ...]}`。
- 空列表返回 400。
- SSE 事件沿用现有协议：`progress`（`result`、`current`、`total`）与 `done`。
- 每个请求独立创建 `ForkSyncService`，并在生成器 `finally` 中 `close()`。

## 前端

- 勾选框对所有 fork 开放；「同步选中」仍只同步其中真正落后的仓库，其他选中项忽略。
- 工具栏新增红色危险按钮 `取消 fork (n)`，与「同步选中」共享勾选状态。
- 确认弹窗用现有 `showDialog`，按钮使用 `danger` 样式，正文列出全部仓库名；若选中项包含不属于当前登录用户的仓库（组织/协作者仓库），额外显示提示。
- 进度弹窗复用现有同步进度弹窗，标题改为「删除进度」，日志逐条显示成功/失败。
- 结束后调用汇总弹窗：
  - 成功项列出仓库名。
  - 失败项列出仓库名与失败原因。
- 删除成功的仓库从 `repos` / `diffMap` 中移除并重绘；失败项保留。
- 401 时走现有 `handleUnauthorized`。
- 删除期间禁用相关按钮，避免重复提交。

## 安全与失败处理

- 删除不可逆，确认弹窗必须列出仓库名，且使用危险按钮文案「删除 n 个仓库」。
- 服务端白名单校验，不做「前端隐藏入口」式的假保护。
- 不持久化 token；沿用现有运行时 token 机制。
- 单个仓库失败不中止整批，继续删除剩余仓库并汇总。
- 网络中断时保留已完成的成功/失败结果，提示中断。

## 测试

- `tests/unit/test_client.py`：DELETE 成功（204）与 403 抛错。
- `tests/unit/test_delete.py`：成功、403、404、网络错误的消息映射。
- `tests/unit/test_service.py`：白名单内删除成功；白名单外返回失败且不调用 DELETE；`delete_stream` 的 current/total。
- `tests/integration/test_web.py`：`/api/delete-stream` 推送 progress/done；空列表 400；无 token 401。
