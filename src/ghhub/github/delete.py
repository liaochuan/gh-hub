import httpx

from ghhub.core.models import DeleteResult, RepoInfo
from ghhub.github.client import GitHubClient


def delete_fork(client: GitHubClient, repo: RepoInfo) -> DeleteResult:
    """删除 fork 仓库，失败时返回结构化结果而不是抛异常。"""
    return delete_fork_by_name(client, repo.full_name)


def delete_fork_by_name(client: GitHubClient, full_name: str) -> DeleteResult:
    """按 full_name 删除仓库，失败时返回结构化结果而不是抛异常。"""
    try:
        client.delete(f"/repos/{full_name}")
        return DeleteResult(
            repo_full_name=full_name,
            success=True,
            message="已删除",
        )
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 401:
            raise
        if code == 403:
            if e.response.headers.get("X-RateLimit-Remaining") == "0":
                return DeleteResult(
                    repo_full_name=full_name,
                    success=False,
                    message="触发 GitHub 速率限制，请稍后重试",
                    error_code="rate_limited",
                )
            return DeleteResult(
                repo_full_name=full_name,
                success=False,
                message=(
                    "权限不足：token 需要 delete_repo（classic PAT）或 "
                    "Administration: Read and write（fine-grained PAT）权限"
                ),
                error_code="forbidden",
            )
        if code == 404:
            return DeleteResult(
                repo_full_name=full_name,
                success=False,
                message="仓库不存在或无权访问",
                error_code="not_found",
            )
        return DeleteResult(
            repo_full_name=full_name,
            success=False,
            message=f"删除失败（HTTP {code}）",
            error_code=f"http_{code}",
        )
    except httpx.HTTPError as e:
        return DeleteResult(
            repo_full_name=full_name,
            success=False,
            message=f"网络错误：{e}",
            error_code="network_error",
        )
