from ghhub.core.models import UserRepo
from ghhub.github.client import GitHubClient


def list_user_repos(
    client: GitHubClient, current_login: str
) -> list[UserRepo]:
    """返回当前账号可访问的全部仓库，并标记能否管理。"""
    repos = client.get_all(
        "/user/repos",
        params={"per_page": 100, "type": "all", "sort": "updated"},
    )
    login = current_login.lower()
    result: list[UserRepo] = []
    for repo in repos:
        owner = (repo.get("owner") or {}).get("login", "")
        permissions = repo.get("permissions") or {}
        result.append(
            UserRepo(
                full_name=repo["full_name"],
                name=repo.get("name") or repo["full_name"].split("/")[-1],
                owner=owner,
                description=repo.get("description"),
                private=bool(repo.get("private")),
                fork=bool(repo.get("fork")),
                archived=bool(repo.get("archived")),
                disabled=bool(repo.get("disabled")),
                language=repo.get("language"),
                stargazers_count=repo.get("stargazers_count") or 0,
                default_branch=repo.get("default_branch") or "main",
                html_url=repo.get("html_url")
                or f"https://github.com/{repo['full_name']}",
                updated_at=repo.get("updated_at"),
                can_manage=owner.lower() == login
                and bool(permissions.get("admin")),
            )
        )
    return result
