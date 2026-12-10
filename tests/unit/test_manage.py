import json

import httpx
import pytest
import respx

from ghhub.github.client import GitHubClient
from ghhub.github.manage import delete_repo, rename_repo


@respx.mock
def test_rename_repo_success():
    respx.patch("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(200, json={"full_name": "me/new"})
    )
    result = rename_repo(GitHubClient("tok"), "me", "old", "new")
    assert result.success is True
    assert result.new_full_name == "me/new"


@respx.mock
def test_rename_repo_conflict_returns_message():
    respx.patch("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(422, json={"message": "name already exists"})
    )
    result = rename_repo(GitHubClient("tok"), "me", "old", "new")
    assert result.success is False
    assert result.error_code == "invalid_name"


@respx.mock
def test_delete_repo_success():
    respx.delete("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(204)
    )
    assert delete_repo(GitHubClient("tok"), "me/old").success is True


@respx.mock
def test_rename_repo_forbidden():
    respx.patch("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    result = rename_repo(GitHubClient("tok"), "me", "old", "new")
    assert result.success is False
    assert result.error_code == "forbidden"


@respx.mock
def test_rename_repo_not_found():
    respx.patch("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(404, json={"message": "Not Found"})
    )
    result = rename_repo(GitHubClient("tok"), "me", "old", "new")
    assert result.success is False
    assert result.error_code == "not_found"


@respx.mock
def test_rename_repo_network_error():
    respx.patch("https://api.github.com/repos/me/old").mock(
        side_effect=httpx.ConnectError("boom")
    )
    result = rename_repo(GitHubClient("tok"), "me", "old", "new")
    assert result.success is False
    assert result.error_code == "network_error"


@respx.mock
def test_rename_repo_401_raises_for_login_redirect():
    respx.patch("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    with pytest.raises(httpx.HTTPStatusError):
        rename_repo(GitHubClient("tok"), "me", "old", "new")


@respx.mock
def test_rename_repo_sends_name_body():
    respx.patch("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(200, json={"full_name": "me/new"})
    )
    rename_repo(GitHubClient("tok"), "me", "old", "new")
    assert json.loads(respx.calls.last.request.content) == {"name": "new"}


@respx.mock
def test_delete_repo_forbidden():
    respx.delete("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    result = delete_repo(GitHubClient("tok"), "me/old")
    assert result.success is False
    assert result.error_code == "forbidden"


@respx.mock
def test_delete_repo_not_found():
    respx.delete("https://api.github.com/repos/me/old").mock(
        return_value=httpx.Response(404, json={"message": "Not Found"})
    )
    result = delete_repo(GitHubClient("tok"), "me/old")
    assert result.success is False
    assert result.error_code == "not_found"


@respx.mock
def test_delete_repo_network_error():
    respx.delete("https://api.github.com/repos/me/old").mock(
        side_effect=httpx.ConnectError("boom")
    )
    result = delete_repo(GitHubClient("tok"), "me/old")
    assert result.success is False
    assert result.error_code == "network_error"
