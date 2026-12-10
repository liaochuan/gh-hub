import httpx

from ghhub.core.models import DeleteResult, StarredRepo
from ghhub.github.client import GitHubClient


def list_starred(client: GitHubClient) -> list[StarredRepo]:
    """返回当前账号 Star 的全部仓库。"""
    repos = client.get_all(
        "/user/starred",
        params={"per_page": 100, "sort": "updated", "direction": "desc"},
    )
    result: list[StarredRepo] = []
    for repo in repos:
        full_name = repo["full_name"]
        owner = (repo.get("owner") or {}).get("login", "")
        result.append(
            StarredRepo(
                full_name=full_name,
                owner=owner,
                description=repo.get("description"),
                language=repo.get("language"),
                stargazers_count=repo.get("stargazers_count") or 0,
                html_url=repo.get("html_url")
                or f"https://github.com/{full_name}",
                updated_at=repo.get("updated_at"),
            )
        )
    return result


def unstar_repo(client: GitHubClient, full_name: str) -> DeleteResult:
    """取消 Star，失败时返回结构化结果而不是抛异常。"""
    try:
        client.delete(f"/user/starred/{full_name}")
        return DeleteResult(
            repo_full_name=full_name,
            success=True,
            message="已取消 Star",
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
                message="权限不足：无法取消该仓库的 Star",
                error_code="forbidden",
            )
        if code == 404:
            return DeleteResult(
                repo_full_name=full_name,
                success=False,
                message="仓库不存在或未 Star",
                error_code="not_found",
            )
        return DeleteResult(
            repo_full_name=full_name,
            success=False,
            message=f"取消 Star 失败（HTTP {code}）",
            error_code=f"http_{code}",
        )
    except httpx.HTTPError as e:
        return DeleteResult(
            repo_full_name=full_name,
            success=False,
            message=f"网络错误：{e}",
            error_code="network_error",
        )
