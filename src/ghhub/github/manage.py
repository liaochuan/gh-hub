import httpx

from ghhub.core.models import DeleteResult, RenameResult
from ghhub.github.client import GitHubClient
from ghhub.github.delete import delete_fork_by_name


def rename_repo(
    client: GitHubClient, owner: str, repo: str, new_name: str
) -> RenameResult:
    """重命名仓库，失败时返回结构化结果而不是抛异常。"""
    full_name = f"{owner}/{repo}"
    try:
        data = client.patch(f"/repos/{full_name}", json={"name": new_name})
        return RenameResult(
            repo_full_name=full_name,
            new_full_name=data.get("full_name"),
            success=True,
            message="已重命名",
        )
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 401:
            raise
        if code == 403:
            if e.response.headers.get("X-RateLimit-Remaining") == "0":
                return RenameResult(
                    repo_full_name=full_name,
                    success=False,
                    message="触发 GitHub 速率限制，请稍后重试",
                    error_code="rate_limited",
                )
            return RenameResult(
                repo_full_name=full_name,
                success=False,
                message="权限不足：需要该仓库的 admin 权限",
                error_code="forbidden",
            )
        if code == 404:
            return RenameResult(
                repo_full_name=full_name,
                success=False,
                message="仓库不存在或无权访问",
                error_code="not_found",
            )
        if code == 422:
            return RenameResult(
                repo_full_name=full_name,
                success=False,
                message="名称已被占用或不符合 GitHub 规则",
                error_code="invalid_name",
            )
        return RenameResult(
            repo_full_name=full_name,
            success=False,
            message=f"改名失败（HTTP {code}）",
            error_code=f"http_{code}",
        )
    except httpx.HTTPError as e:
        return RenameResult(
            repo_full_name=full_name,
            success=False,
            message=f"网络错误：{e}",
            error_code="network_error",
        )


def delete_repo(client: GitHubClient, full_name: str) -> DeleteResult:
    """删除仓库，复用现有删除错误映射。"""
    return delete_fork_by_name(client, full_name)
