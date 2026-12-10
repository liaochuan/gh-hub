import httpx
import respx

from ghhub.core.models import RepoInfo
from ghhub.github.client import GitHubClient
from ghhub.github.delete import delete_fork


def _repo() -> RepoInfo:
    return RepoInfo(
        full_name="me/project-a",
        default_branch="main",
        parent_full_name="original/project-a",
        parent_default_branch="main",
        html_url="https://github.com/me/project-a",
    )


@respx.mock
def test_delete_fork_success():
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(204)
    )
    with GitHubClient(token="ghp_test_token") as client:
        result = delete_fork(client, _repo())

    assert result.repo_full_name == "me/project-a"
    assert result.success is True
    assert result.message == "已删除"
    assert result.error_code is None


@respx.mock
def test_delete_fork_forbidden_mentions_scope():
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(
            403, json={"message": "Resource not accessible by personal access token"}
        )
    )
    with GitHubClient(token="ghp_test_token") as client:
        result = delete_fork(client, _repo())

    assert result.success is False
    assert result.error_code == "forbidden"
    assert "delete_repo" in result.message


@respx.mock
def test_delete_fork_rate_limited():
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0"},
            json={"message": "API rate limit exceeded"},
        )
    )
    with GitHubClient(token="ghp_test_token") as client:
        result = delete_fork(client, _repo())

    assert result.success is False
    assert result.error_code == "rate_limited"


@respx.mock
def test_delete_fork_not_found():
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(404, json={"message": "Not Found"})
    )
    with GitHubClient(token="ghp_test_token") as client:
        result = delete_fork(client, _repo())

    assert result.success is False
    assert result.error_code == "not_found"


@respx.mock
def test_delete_fork_network_error():
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        side_effect=httpx.ConnectError("boom")
    )
    with GitHubClient(token="ghp_test_token") as client:
        result = delete_fork(client, _repo())

    assert result.success is False
    assert result.error_code == "network_error"
