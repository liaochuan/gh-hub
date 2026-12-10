from collections.abc import AsyncIterator, Iterator

import httpx
from anyio import create_task_group, Semaphore

from ghhub.config import Settings
from ghhub.core.models import (
    DeleteResult,
    DiffResult,
    RenameResult,
    RepoInfo,
    SkippedRepo,
    SyncResult,
)
from ghhub.github.client import GitHubClient
from ghhub.github.compare import compare_fork
from ghhub.github.delete import delete_fork, delete_fork_by_name
from ghhub.github.manage import delete_repo, rename_repo as rename_repo_api
from ghhub.github.repos import list_fork_names, list_forks
from ghhub.github.stars import list_starred, unstar_repo
from ghhub.github.sync import sync_fork
from ghhub.github.user_repos import list_user_repos as list_user_repos_api


class GitHubService:
    def __init__(
        self,
        settings: Settings,
        max_concurrency: int = 5,
        token: str | None = None,
    ):
        self.settings = settings
        self.max_concurrency = max_concurrency
        effective_token = token or settings.github_token
        if not effective_token:
            raise ValueError("No GitHub token available")
        self.client = GitHubClient(
            token=effective_token, proxy=settings.proxy
        )
        self._login: str | None = None

    def current_login(self) -> str:
        """返回当前登录用户 login，实例内缓存。"""
        if self._login is None:
            self._login = self.client.get("/user")["login"]
        return self._login

    def list_user_repos(self):
        """返回当前账号可访问的全部仓库。"""
        return list_user_repos_api(self.client, self.current_login())

    def list_starred_repos(self):
        """返回当前账号 Star 的全部仓库。"""
        return list_starred(self.client)

    def rename_repo(self, full_name: str, new_name: str) -> RenameResult:
        """仅允许重命名自己拥有且具备 admin 权限的仓库。"""
        target = next(
            (r for r in self.list_user_repos() if r.full_name == full_name),
            None,
        )
        if target is None:
            return RenameResult(
                repo_full_name=full_name,
                success=False,
                message="仓库不存在或无权访问",
                error_code="not_found",
            )
        if not target.can_manage:
            return RenameResult(
                repo_full_name=full_name,
                success=False,
                message="只能操作自己拥有且具备 admin 权限的仓库",
                error_code="not_manageable",
            )
        owner, repo = full_name.split("/", 1)
        return rename_repo_api(self.client, owner, repo, new_name)

    def delete_repo_stream(
        self, names: list[str]
    ) -> Iterator[tuple[DeleteResult, int, int]]:
        """逐个删除可管理的仓库，并 yield (result, current, total)。"""
        total = len(names)
        try:
            allowed = {
                r.full_name for r in self.list_user_repos() if r.can_manage
            }
        except httpx.HTTPStatusError as e:
            message = f"无法校验仓库列表（HTTP {e.response.status_code}）"
            for i, name in enumerate(names, 1):
                yield DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message=message,
                    error_code="validation_failed",
                ), i, total
            return
        except httpx.HTTPError:
            for i, name in enumerate(names, 1):
                yield DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message="无法校验仓库列表：网络错误",
                    error_code="validation_failed",
                ), i, total
            return

        for i, name in enumerate(names, 1):
            if name not in allowed:
                result = DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message="只能操作自己拥有且具备 admin 权限的仓库",
                    error_code="not_manageable",
                )
            else:
                try:
                    result = delete_repo(self.client, name)
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 401:
                        result = DeleteResult(
                            repo_full_name=name,
                            success=False,
                            message="Token 已失效，请重新登录",
                            error_code="unauthorized",
                        )
                    else:
                        result = DeleteResult(
                            repo_full_name=name,
                            success=False,
                            message=(
                                "删除失败"
                                f"（HTTP {e.response.status_code}）"
                            ),
                            error_code=f"http_{e.response.status_code}",
                        )
                except httpx.HTTPError as e:
                    result = DeleteResult(
                        repo_full_name=name,
                        success=False,
                        message=f"网络错误：{e}",
                        error_code="network_error",
                    )
            yield result, i, total

    def list_forks_with_skipped(
        self,
    ) -> tuple[list[RepoInfo], list[SkippedRepo]]:
        """返回 (forks, skipped)，forks 已应用 include/exclude 过滤。"""
        all_forks, skipped = list_forks(self.client)
        forks = [
            f for f in all_forks if self.settings.should_process(f.full_name)
        ]
        return forks, skipped

    def list_forks(self) -> list[RepoInfo]:
        """仅返回过滤后的 forks 列表（兼容旧调用方）。"""
        forks, _ = self.list_forks_with_skipped()
        return forks

    def diff(self, repo: RepoInfo) -> DiffResult:
        return compare_fork(self.client, repo)

    def diff_all(self) -> list[DiffResult]:
        return [self.diff(repo) for repo in self.list_forks()]

    def diff_stream(self) -> Iterator[DiffResult]:
        """逐个 diff 并 yield，用于 SSE 流式推送。"""
        for repo in self.list_forks():
            yield self.diff(repo)

    async def diff_all_async(self) -> list[DiffResult]:
        """并发执行所有 fork 的 diff，按 list_forks 顺序返回结果。"""
        repos = self.list_forks()
        results: list[DiffResult | None] = [None] * len(repos)
        sem = Semaphore(self.max_concurrency)

        async def _diff_one(index: int, repo: RepoInfo) -> None:
            async with sem:
                results[index] = self.diff(repo)

        async with create_task_group() as tg:
            for i, repo in enumerate(repos):
                tg.start_soon(_diff_one, i, repo)

        return [r for r in results if r is not None]

    def sync(self, repo: RepoInfo) -> SyncResult:
        return sync_fork(self.client, repo)

    def delete(self, repo: RepoInfo) -> DeleteResult:
        return delete_fork(self.client, repo)

    def delete_stream(
        self, repos_to_delete: list[str]
    ) -> Iterator[tuple[DeleteResult, int, int]]:
        """逐个删除白名单内的 fork，并 yield (result, current, total)。

        白名单来自当前账号可访问的 fork 名称列表（应用 include/exclude）；
        其它名称直接返回失败，不会发出 DELETE 请求。列表校验失败时也以
        逐项失败结果返回，避免 SSE 建立后直接断开。
        """
        total = len(repos_to_delete)
        try:
            allowed_names = set(list_fork_names(self.client))
        except httpx.HTTPStatusError as e:
            message = f"无法校验 fork 列表（HTTP {e.response.status_code}）"
            for i, name in enumerate(repos_to_delete, 1):
                yield DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message=message,
                    error_code="validation_failed",
                ), i, total
            return
        except httpx.HTTPError:
            for i, name in enumerate(repos_to_delete, 1):
                yield DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message="无法校验 fork 列表：网络错误",
                    error_code="validation_failed",
                ), i, total
            return

        for i, name in enumerate(repos_to_delete, 1):
            if name not in allowed_names or not self.settings.should_process(name):
                result = DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message="不在当前 fork 白名单中，已跳过",
                    error_code="not_in_fork_list",
                )
            else:
                try:
                    result = delete_fork_by_name(self.client, name)
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 401:
                        result = DeleteResult(
                            repo_full_name=name,
                            success=False,
                            message="Token 已失效，请重新登录",
                            error_code="unauthorized",
                        )
                    else:
                        result = DeleteResult(
                            repo_full_name=name,
                            success=False,
                            message=(
                                "删除失败"
                                f"（HTTP {e.response.status_code}）"
                            ),
                            error_code=f"http_{e.response.status_code}",
                        )
                except httpx.HTTPError as e:
                    result = DeleteResult(
                        repo_full_name=name,
                        success=False,
                        message=f"网络错误：{e}",
                        error_code="network_error",
                    )
            yield result, i, total

    def unstar_stream(
        self, names: list[str], allowed: set[str] | None = None
    ) -> Iterator[tuple[DeleteResult, int, int]]:
        """逐个取消 Star，并 yield (result, current, total)。"""
        total = len(names)
        if allowed is None:
            allowed = {r.full_name for r in self.list_starred_repos()}
        for i, name in enumerate(names, 1):
            if name not in allowed:
                result = DeleteResult(
                    repo_full_name=name,
                    success=False,
                    message="不在当前 Star 列表中，已跳过",
                    error_code="not_starred",
                )
            else:
                try:
                    result = unstar_repo(self.client, name)
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 401:
                        result = DeleteResult(
                            repo_full_name=name,
                            success=False,
                            message="Token 已失效，请重新登录",
                            error_code="unauthorized",
                        )
                    else:
                        result = DeleteResult(
                            repo_full_name=name,
                            success=False,
                            message=(
                                "取消 Star 失败"
                                f"（HTTP {e.response.status_code}）"
                            ),
                            error_code=f"http_{e.response.status_code}",
                        )
                except httpx.HTTPError as e:
                    result = DeleteResult(
                        repo_full_name=name,
                        success=False,
                        message=f"网络错误：{e}",
                        error_code="network_error",
                    )
            yield result, i, total

    def sync_all(self) -> list[SyncResult]:
        results: list[SyncResult] = []
        for diff in self.diff_all():
            if diff.behind_by > 0:
                results.append(self.sync(diff.repo))
        return results

    def sync_stream(
        self, repos_to_sync: list[str] | None = None
    ) -> Iterator[tuple[SyncResult, int, int]]:
        """逐个同步并 yield (result, current, total)，用于 SSE 流式推送进度。

        仅同步 behind_by > 0 的 fork。若 repos_to_sync 非空，还需在白名单内。
        total 在开始时计算（需先 diff_all），current 从 1 开始。
        """
        diffs = self.diff_all()
        candidates = [
            d for d in diffs
            if d.behind_by > 0
            and (not repos_to_sync or d.repo.full_name in repos_to_sync)
        ]
        total = len(candidates)
        for i, diff in enumerate(candidates, 1):
            yield self.sync(diff.repo), i, total

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
