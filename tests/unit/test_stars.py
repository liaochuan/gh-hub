import httpx
import pytest
import respx

from ghhub.github.client import GitHubClient
from ghhub.github.stars import list_starred, unstar_repo


def _repo_json(name="someone/cool"):
    return {
        "full_name": name,
        "owner": {"login": name.split("/")[0]},
        "description": "demo",
        "language": "Python",
        "stargazers_count": 3,
        "html_url": f"https://github.com/{name}",
        "updated_at": "2026-12-01T10:00:00Z",
    }


@respx.mock
def test_list_starred_maps_fields():
    respx.get("https://api.github.com/user/starred").mock(
        return_value=httpx.Response(200, json=[_repo_json()])
    )
    repos = list_starred(GitHubClient("tok"))
    assert repos[0].full_name == "someone/cool"
    assert repos[0].stargazers_count == 3


@respx.mock
def test_list_starred_empty():
    respx.get("https://api.github.com/user/starred").mock(
        return_value=httpx.Response(200, json=[])
    )
    assert list_starred(GitHubClient("tok")) == []


@respx.mock
def test_unstar_repo_success():
    respx.delete("https://api.github.com/user/starred/someone/cool").mock(
        return_value=httpx.Response(204)
    )
    result = unstar_repo(GitHubClient("tok"), "someone/cool")
    assert result.success is True


@respx.mock
def test_unstar_repo_not_found():
    respx.delete("https://api.github.com/user/starred/someone/cool").mock(
        return_value=httpx.Response(404, json={"message": "Not Found"})
    )
    result = unstar_repo(GitHubClient("tok"), "someone/cool")
    assert result.success is False
    assert result.error_code == "not_found"


@respx.mock
def test_unstar_repo_forbidden():
    respx.delete("https://api.github.com/user/starred/someone/cool").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    result = unstar_repo(GitHubClient("tok"), "someone/cool")
    assert result.success is False
    assert result.error_code == "forbidden"


@respx.mock
def test_unstar_repo_network_error():
    respx.delete("https://api.github.com/user/starred/someone/cool").mock(
        side_effect=httpx.ConnectError("boom")
    )
    result = unstar_repo(GitHubClient("tok"), "someone/cool")
    assert result.success is False
    assert result.error_code == "network_error"


@respx.mock
def test_unstar_repo_401_raises_for_login_redirect():
    respx.delete("https://api.github.com/user/starred/someone/cool").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    with pytest.raises(httpx.HTTPStatusError):
        unstar_repo(GitHubClient("tok"), "someone/cool")
