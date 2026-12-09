# 批量取消 fork 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 Web 仓库列表中勾选多个 fork，确认后逐个删除 GitHub 仓库并汇总成功/失败结果。

**Architecture:** 前端复用现有勾选与 SSE 进度弹窗；后端新增 `DELETE` 客户端方法、删除模块、服务层白名单校验和 `POST /api/delete-stream` SSE 端点。

**Tech Stack:** Python 3.11+、FastAPI、httpx、pydantic、respx、pytest；前端为原生 JS 单文件。

**Spec:** `docs/superpowers/specs/2026-12-09-batch-delete-forks-design.md`

## Global Constraints

- 不修改同步语义：同步仍只处理 `behind_by > 0` 的 fork。
- 只有出现在 `ForkSyncService.list_forks()` 结果中的仓库才允许删除。
- 单个失败不中止整批。
- 文案保持中文。
- 运行测试使用 worktree 内的显式路径。

## Review Focus

- 白名单外名称：必须返回失败且绝不发出 DELETE 请求。
- 空选择 / 空请求：前端提示，后端 400，不进入 SSE。
- 部分失败：继续删除后续仓库，汇总同时显示成功与失败。
- token 缺 `delete_repo`：403 转为可读失败消息，不抛 500。
- 删除成功后列表更新：成功项消失，失败项保留。

---

### Task 1: GitHub 客户端 DELETE 支持

**Files:**
- Modify: `src/gfs/github/client.py`
- Test: `tests/unit/test_client.py`

**Interfaces:**
- Produces: `GitHubClient.delete(path: str) -> None`

- [ ] **Step 1: 写失败测试**

在 `tests/unit/test_client.py` 增加：

```python
@respx.mock
def test_delete_204(client):
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(204)
    )
    assert client.delete("/repos/me/project-a") is None


@respx.mock
def test_delete_403(client):
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    with pytest.raises(httpx.HTTPStatusError):
        client.delete("/repos/me/project-a")
```

- [ ] **Step 2: 运行并确认失败**

Run: `pytest tests/unit/test_client.py -q`
Expected: FAIL，`GitHubClient` 没有 `delete`。

- [ ] **Step 3: 实现**

在 `GitHubClient.post` 后增加：

```python
def delete(self, path: str) -> None:
    self._request("DELETE", path)
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/unit/test_client.py -q`
Expected: PASS

---

### Task 2: 删除结果模型与删除模块

**Files:**
- Modify: `src/gfs/core/models.py`
- Create: `src/gfs/github/delete.py`
- Test: `tests/unit/test_delete.py`

**Interfaces:**
- Consumes: `GitHubClient.delete(path)`、`RepoInfo`、`httpx`
- Produces: `DeleteResult(repo_full_name, success, message, error_code)`、`delete_fork(client, repo) -> DeleteResult`

- [ ] **Step 1: 写失败测试**

新建 `tests/unit/test_delete.py`，使用 `RepoInfo(full_name="me/project-a", ...)`，覆盖：

- DELETE 204 → `success=True`、`message="已删除"`。
- DELETE 403 → `success=False`、`error_code="forbidden"`、消息包含 `delete_repo`。
- DELETE 404 → `success=False`、`error_code="not_found"`。
- `httpx.ConnectError` → `success=False`、`error_code="network_error"`。

- [ ] **Step 2: 运行并确认失败**

Run: `pytest tests/unit/test_delete.py -q`
Expected: FAIL，模块/模型不存在。

- [ ] **Step 3: 实现模型**

在 `src/gfs/core/models.py` 增加：

```python
class DeleteResult(BaseModel):
    repo_full_name: str
    success: bool
    message: str
    error_code: str | None = None
```

- [ ] **Step 4: 实现删除模块**

`src/gfs/github/delete.py`：

```python
def delete_fork(client: GitHubClient, repo: RepoInfo) -> DeleteResult
```

捕获 `httpx.HTTPStatusError` 与 `httpx.HTTPError`，按设计文档映射消息，不向外抛异常。

- [ ] **Step 5: 运行测试**

Run: `pytest tests/unit/test_delete.py -q`
Expected: PASS

---

### Task 3: 服务层白名单与流式删除

**Files:**
- Modify: `src/gfs/core/service.py`
- Test: `tests/unit/test_service.py`

**Interfaces:**
- Consumes: `delete_fork`、`DeleteResult`、`list_forks()`
- Produces: `ForkSyncService.delete(repo) -> DeleteResult`、`ForkSyncService.delete_stream(repos_to_delete) -> Iterator[tuple[DeleteResult, int, int]]`

- [ ] **Step 1: 写失败测试**

在 `tests/unit/test_service.py` 增加：

- `delete_stream(["me/project-a"])` 删除成功，返回 `current=1,total=1`。
- `delete_stream(["attacker/repo"])` 返回失败，且 respx 没有收到 DELETE 请求。
- 混合列表保持请求顺序，失败项不阻止后续成功项。

- [ ] **Step 2: 运行并确认失败**

Run: `pytest tests/unit/test_service.py -q`
Expected: FAIL，方法不存在。

- [ ] **Step 3: 实现**

```python
def delete(self, repo: RepoInfo) -> DeleteResult:
    return delete_fork(self.client, repo)


def delete_stream(
    self, repos_to_delete: list[str]
) -> Iterator[tuple[DeleteResult, int, int]]:
    allowed = {repo.full_name: repo for repo in self.list_forks()}
    total = len(repos_to_delete)
    for i, name in enumerate(repos_to_delete, 1):
        repo = allowed.get(name)
        if repo is None:
            result = DeleteResult(
                repo_full_name=name,
                success=False,
                message="不在当前 fork 列表中，已跳过",
                error_code="not_in_fork_list",
            )
        else:
            result = self.delete(repo)
        yield result, i, total
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/unit/test_service.py -q`
Expected: PASS

---

### Task 4: SSE 删除端点

**Files:**
- Modify: `src/gfs/web/routes.py`
- Test: `tests/integration/test_web.py`

**Interfaces:**
- Consumes: `ForkSyncService.delete_stream`
- Produces: `POST /api/delete-stream`

- [ ] **Step 1: 写失败测试**

在 `tests/integration/test_web.py` 增加：

- 成功删除：mock `/user/repos` 与 `DELETE /repos/me/project-a`，断言 SSE 含 `progress`、`done`。
- 空 `repos`：返回 400。
- 无 token 客户端请求：返回 401。

- [ ] **Step 2: 运行并确认失败**

Run: `pytest tests/integration/test_web.py -q`
Expected: FAIL，404。

- [ ] **Step 3: 实现路由**

```python
@router.post("/api/delete-stream")
async def delete_stream(body: dict | None = None):
    names = (body or {}).get("repos", [])
    if not isinstance(names, list) or not names:
        raise HTTPException(400, "No repositories selected")

    def generate():
        svc = _service()
        try:
            for result, current, total in svc.delete_stream(
                [str(name) for name in names]
            ):
                yield _sse_event("progress", {
                    "result": result.model_dump(),
                    "current": current,
                    "total": total,
                })
            yield _sse_event("done", {})
        finally:
            svc.close()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/integration/test_web.py -q`
Expected: PASS

---

### Task 5: 前端勾选、确认、进度与汇总

**Files:**
- Modify: `src/gfs/web/static/index.html`

**Interfaces:**
- Consumes: `POST /api/delete-stream`、`showDialog`、`openSyncModal`、`addSyncLogEntry`、`updateSyncProgress`
- Produces: `deleteSelected()`

- [ ] **Step 1: 放开勾选并增加按钮**

- 行勾选框不再因 `behind === 0` 禁用。
- `updateRow` 不再按 `behind` 禁用勾选框。
- 工具栏增加 `btn-delete`，文案 `取消 fork`，带数量。
- `updateSelectionUi` 同时更新同步/删除按钮；同步按钮仅在选择中存在落后仓库时可用。

- [ ] **Step 2: 同步选择过滤**

`syncSelected` 只把 `behind > 0` 的选中项发给后端；没有可同步项时提示。

- [ ] **Step 3: 删除确认**

新增 `deleteSelected`：

- 未选择时提示。
- `showDialog` 列出全部仓库名，按钮 `danger`，文案 `删除 n 个仓库`。
- 取消则返回。

- [ ] **Step 4: 调用删除流**

- 打开进度弹窗，标题「删除进度」。
- 解析 `/api/delete-stream` 的 SSE `progress`/`done`。
- 每条结果调用 `addSyncLogEntry` 与 `updateSyncProgress`。
- 401 走 `handleUnauthorized`。

- [ ] **Step 5: 汇总并更新列表**

- 结束后关闭进度弹窗。
- 汇总弹窗列出成功清单和失败清单（含原因）。
- 成功项从 `repos`、`diffMap` 移除并重绘。
- 失败项保留。

- [ ] **Step 6: 手工检查**

- 无选择点删除 → 提示。
- 勾选已同步/超前仓库 → 可删除。
- 混合成功/失败 → 汇总正确、列表只剩失败项。
- 缺 `delete_repo` → 弹窗显示权限提示，不中断整批。

---

### Task 6: 全量验证

- [ ] **Step 1: 运行后端测试**

Run: `pytest tests/unit tests/integration/test_web.py -q`
Expected: PASS

- [ ] **Step 2: 运行完整测试（跳过慢速 Windows 回归测试）**

Run: `pytest -q --ignore=tests/integration/test_web_server.py`
Expected: PASS

- [ ] **Step 3: 检查 diff**

Run: `git diff --stat`
Expected: 只包含本功能相关文件。
