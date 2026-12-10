import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from ghhub.config import Settings
from ghhub.web.app import create_app


def _fork_json(name="me/project-a", parent="original/project-a"):
    return {
        "id": 1,
        "full_name": name,
        "fork": True,
        "default_branch": "main",
        "html_url": f"https://github.com/{name}",
        "parent": {"full_name": parent, "default_branch": "main"},
    }


def _repo_json(name="me/a", owner="me", admin=True):
    return {
        "full_name": name,
        "name": name.split("/")[1],
        "owner": {"login": owner},
        "description": "demo",
        "private": False,
        "fork": False,
        "archived": False,
        "disabled": False,
        "language": "Python",
        "stargazers_count": 3,
        "default_branch": "main",
        "html_url": f"https://github.com/{name}",
        "updated_at": "2026-12-01T10:00:00Z",
        "permissions": {"admin": admin, "push": True, "pull": True},
    }


def _user_json(login="testuser"):
    return {
        "login": login,
        "name": "Test User",
        "avatar_url": "https://avatars.githubusercontent.com/u/1",
        "html_url": f"https://github.com/{login}",
        "public_repos": 10,
        "followers": 5,
    }


@pytest.fixture
def client():
    settings = Settings(github_token="ghp_test_token")
    app = create_app(settings)
    return TestClient(app)


@pytest.fixture
def no_token_client():
    """无 token 的客户端，用于测试登录流程。"""
    settings = Settings(github_token=None)
    app = create_app(settings)
    return TestClient(app)


@respx.mock
def test_auth_check_with_token(client):
    """settings 中有 token 时，auth/check 返回 authenticated=True, token_source='env'。"""
    resp = client.get("/api/auth/check")
    assert resp.status_code == 200
    data = resp.json()
    assert data["authenticated"] is True
    assert data["token_source"] == "env"


@respx.mock
def test_auth_check_without_token(no_token_client):
    """无 token 时，auth/check 返回 authenticated=False, token_source=None。"""
    resp = no_token_client.get("/api/auth/check")
    assert resp.status_code == 200
    data = resp.json()
    assert data["authenticated"] is False
    assert data["token_source"] is None


@respx.mock
def test_auth_check_token_source_runtime(no_token_client):
    """登录后 token_source 变为 'runtime'。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    no_token_client.post("/api/auth/login", json={"token": "ghp_new_token"})
    resp = no_token_client.get("/api/auth/check")
    assert resp.status_code == 200
    data = resp.json()
    assert data["authenticated"] is True
    assert data["token_source"] == "runtime"


@respx.mock
def test_auth_login_success(no_token_client):
    """登录成功后 token 保存到内存，后续请求可用。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    resp = no_token_client.post(
        "/api/auth/login", json={"token": "ghp_new_token"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authenticated"] is True
    assert data["user"]["login"] == "testuser"
    assert data["user"]["avatar_url"] == "https://avatars.githubusercontent.com/u/1"
    assert data["user"]["token_source"] == "runtime"


@respx.mock
def test_auth_login_invalid_token(no_token_client):
    """无效 token 登录返回 401。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    resp = no_token_client.post(
        "/api/auth/login", json={"token": "invalid_token"}
    )
    assert resp.status_code == 401


@respx.mock
def test_auth_login_empty_token(no_token_client):
    """空 token 登录返回 400。"""
    resp = no_token_client.post("/api/auth/login", json={"token": ""})
    assert resp.status_code == 400


@respx.mock
def test_auth_logout(no_token_client):
    """登出后清除运行时 token。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    no_token_client.post("/api/auth/login", json={"token": "ghp_new_token"})
    resp = no_token_client.post("/api/auth/logout")
    assert resp.status_code == 200
    assert resp.json()["authenticated"] is False


@respx.mock
def test_api_user(client):
    """获取当前用户信息，token_source='env'。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    resp = client.get("/api/user")
    assert resp.status_code == 200
    data = resp.json()
    assert data["login"] == "testuser"
    assert data["avatar_url"] == "https://avatars.githubusercontent.com/u/1"
    assert data["token_source"] == "env"


@respx.mock
def test_data_endpoint_without_token_returns_401(no_token_client):
    """无 token 时访问数据端点返回 401。"""
    resp = no_token_client.get("/api/repos/basic")
    assert resp.status_code == 401


@respx.mock
def test_get_index(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]


@respx.mock
def test_api_repos_basic(client):
    """basic 端点返回 { forks, skipped }，不调用 compare。"""
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    resp = client.get("/api/repos/basic")
    assert resp.status_code == 200
    data = resp.json()
    assert "forks" in data
    assert "skipped" in data
    assert len(data["forks"]) == 1
    assert data["forks"][0]["full_name"] == "me/project-a"
    assert data["forks"][0]["parent_full_name"] == "original/project-a"
    assert "status" not in data["forks"][0]
    assert "behind_by" not in data["forks"][0]
    assert data["skipped"] == []
    assert data["show_skipped"] is True


@respx.mock
def test_api_repos_stream(client):
    """SSE stream 端点应推送 list、diff、done 事件。"""
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/original:main...main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "behind", "behind_by": 1, "ahead_by": 0, "commits": []},
        )
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/main...original:main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "ahead", "behind_by": 0, "ahead_by": 1, "commits": []},
        )
    )
    with client.stream("GET", "/api/repos/stream") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        events = []
        for line in resp.iter_lines():
            if line.startswith("event: "):
                events.append(line[7:])
        assert "diff" in events
        assert "done" in events
        assert "list" not in events


@respx.mock
def test_api_sync_stream(client):
    """SSE sync-stream 端点应推送 progress 和 done 事件。"""
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/original:main...main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "behind", "behind_by": 1, "ahead_by": 0, "commits": []},
        )
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/main...original:main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "ahead", "behind_by": 0, "ahead_by": 1, "commits": []},
        )
    )
    respx.post(
        "https://api.github.com/repos/me/project-a/merge-upstream"
    ).mock(
        return_value=httpx.Response(
            200, json={"merge_type": "merge", "commit_message": "ok"}
        )
    )
    with client.stream("POST", "/api/sync-stream", json={"repos": ["me/project-a"]}) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        events = []
        for line in resp.iter_lines():
            if line.startswith("event: "):
                events.append(line[7:])
        assert "progress" in events
        assert "done" in events


@respx.mock
def test_api_repos(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/original:main...main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "behind", "behind_by": 1, "ahead_by": 0, "commits": []},
        )
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/main...original:main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "ahead", "behind_by": 0, "ahead_by": 1, "commits": []},
        )
    )
    resp = client.get("/api/repos")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["repo"]["full_name"] == "me/project-a"
    assert data[0]["behind_by"] == 1


@respx.mock
def test_api_diff(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/original:main...main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "identical", "behind_by": 0, "ahead_by": 0, "commits": []},
        )
    )
    resp = client.get("/api/repos/me/project-a/diff")
    assert resp.status_code == 200
    assert resp.json()["status"] == "identical"


@respx.mock
def test_api_sync(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/original:main...main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "behind", "behind_by": 1, "ahead_by": 0, "commits": []},
        )
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/main...original:main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "ahead", "behind_by": 0, "ahead_by": 1, "commits": []},
        )
    )
    respx.post(
        "https://api.github.com/repos/me/project-a/merge-upstream"
    ).mock(
        return_value=httpx.Response(
            200, json={"merge_type": "merge", "commit_message": "ok"}
        )
    )
    resp = client.post("/api/repos/me/project-a/sync")
    assert resp.status_code == 200
    assert resp.json()["success"] is True


@respx.mock
def test_api_sync_all(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/original:main...main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "behind", "behind_by": 1, "ahead_by": 0, "commits": []},
        )
    )
    respx.get(
        "https://api.github.com/repos/me/project-a/compare/main...original:main"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"status": "ahead", "behind_by": 0, "ahead_by": 1, "commits": []},
        )
    )
    respx.post(
        "https://api.github.com/repos/me/project-a/merge-upstream"
    ).mock(
        return_value=httpx.Response(
            200, json={"merge_type": "merge", "commit_message": "ok"}
        )
    )
    resp = client.post("/api/sync-all", json={"repos": ["me/project-a"]})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["success"] is True


@respx.mock
def test_api_delete_stream(client):
    """SSE delete-stream 端点应推送 progress 和 done 事件。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_fork_json()])
    )
    respx.delete("https://api.github.com/repos/me/project-a").mock(
        return_value=httpx.Response(204)
    )
    with client.stream(
        "POST", "/api/delete-stream", json={"repos": ["me/project-a"]}
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        events = []
        progress_payloads = []
        event_type = ""
        for line in resp.iter_lines():
            if line.startswith("event: "):
                event_type = line[7:]
                events.append(event_type)
            elif line.startswith("data: ") and event_type == "progress":
                progress_payloads.append(json.loads(line[6:]))
        assert "progress" in events
        assert "done" in events
        assert progress_payloads[0]["result"]["success"] is True
        assert progress_payloads[0]["current"] == 1
        assert progress_payloads[0]["total"] == 1


@respx.mock
def test_api_delete_stream_rejects_empty_selection(client):
    """空 repos 列表返回 400。"""
    resp = client.post("/api/delete-stream", json={"repos": []})
    assert resp.status_code == 400


@respx.mock
def test_api_delete_stream_without_token_returns_401(no_token_client):
    """无 token 时删除端点返回 401。"""
    resp = no_token_client.post(
        "/api/delete-stream", json={"repos": ["me/project-a"]}
    )
    assert resp.status_code == 401


def _read_sse(resp):
    """读取 SSE 响应，返回 (事件名列表, 按事件名分组的 data)。"""
    events = []
    payloads = {}
    event_type = ""
    for line in resp.iter_lines():
        if line.startswith("event: "):
            event_type = line[7:]
            events.append(event_type)
        elif line.startswith("data: ") and event_type:
            payloads.setdefault(event_type, []).append(json.loads(line[6:]))
            event_type = ""
    return events, payloads


@respx.mock
def test_api_delete_stream_continues_after_failure(client):
    """流式删除中单个失败应继续处理后续仓库。"""
    forks = [
        _fork_json("me/proj-a", "orig/proj-a"),
        _fork_json("me/proj-b", "orig/proj-b"),
    ]
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=forks)
    )
    respx.delete("https://api.github.com/repos/me/proj-b").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    respx.delete("https://api.github.com/repos/me/proj-a").mock(
        return_value=httpx.Response(204)
    )
    with client.stream(
        "POST",
        "/api/delete-stream",
        json={"repos": ["me/proj-b", "me/proj-a"]},
    ) as resp:
        events, payloads = _read_sse(resp)
    assert events == ["progress", "progress", "done"]
    progress = payloads["progress"]
    assert [p["result"]["success"] for p in progress] == [False, True]
    assert [p["current"] for p in progress] == [1, 2]
    assert all(p["total"] == 2 for p in progress)


@respx.mock
def test_api_delete_stream_reports_validation_failure(client):
    """列表校验失败时仍通过 SSE 返回逐项失败和 done。"""
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json=_user_json())
    )
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    with client.stream(
        "POST",
        "/api/delete-stream",
        json={"repos": ["me/project-a"]},
    ) as resp:
        assert resp.status_code == 200
        events, payloads = _read_sse(resp)
    assert events == ["progress", "done"]
    result = payloads["progress"][0]["result"]
    assert result["success"] is False
    assert result["error_code"] == "validation_failed"


@respx.mock
def test_index_contains_batch_delete_controls(client):
    """首页应包含批量取消 fork 的入口和 SSE 端点引用。"""
    resp = client.get("/")
    assert resp.status_code == 200
    assert 'id="btn-delete"' in resp.text
    assert "deleteSelected()" in resp.text
    assert "/api/delete-stream" in resp.text


@respx.mock
def test_github_401_maps_to_401(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    resp = client.get("/api/repos/basic")
    assert resp.status_code == 401


@respx.mock
def test_github_403_maps_to_403(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    resp = client.get("/api/repos/basic")
    assert resp.status_code == 403
    assert "权限" in resp.json()["detail"]


@respx.mock
def test_github_500_maps_to_502(client):
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(500, json={"message": "boom"})
    )
    resp = client.get("/api/repos/basic")
    assert resp.status_code == 502


@respx.mock
def test_all_repos_endpoint(client):
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json={"login": "me"})
    )
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_repo_json("me/a")])
    )
    resp = client.get("/api/repos/all")
    assert resp.status_code == 200
    assert resp.json()["repos"][0]["full_name"] == "me/a"
    assert resp.json()["repos"][0]["can_manage"] is True


@respx.mock
def test_stars_endpoint(client):
    respx.get("https://api.github.com/user/starred").mock(
        return_value=httpx.Response(200, json=[_repo_json("someone/cool")])
    )
    resp = client.get("/api/stars")
    assert resp.status_code == 200
    assert resp.json()["repos"][0]["full_name"] == "someone/cool"


@respx.mock
def test_rename_endpoint_rejects_invalid_name(client):
    resp = client.post("/api/repos/me/a/rename", json={"new_name": ".."})
    assert resp.status_code == 400


@respx.mock
def test_rename_endpoint_success(client):
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(200, json={"login": "me"})
    )
    respx.get("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(200, json=[_repo_json("me/a")])
    )
    respx.patch("https://api.github.com/repos/me/a").mock(
        return_value=httpx.Response(200, json={"full_name": "me/b"})
    )
    resp = client.post("/api/repos/me/a/rename", json={"new_name": "b"})
    assert resp.status_code == 200
    assert resp.json()["new_full_name"] == "me/b"


@respx.mock
def test_delete_repo_stream_requires_auth(no_token_client):
    resp = no_token_client.post(
        "/api/repos/delete-stream", json={"repos": ["me/a"]}
    )
    assert resp.status_code == 401


def test_index_contains_gh_hub_tabs(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text
    assert "gh-hub" in html
    assert "全部仓库" in html
    assert "Star 项目" in html
    assert "Fork 同步" in html


def test_index_contains_star_table_markers(client):
    html = client.get("/").text
    assert "stars-content" in html
    assert "还没有 Star 任何项目" in html


@respx.mock
def test_delete_repo_stream_expired_token_returns_401(client):
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    resp = client.post("/api/repos/delete-stream", json={"repos": ["me/a"]})
    assert resp.status_code == 401


@respx.mock
def test_delete_fork_stream_expired_token_returns_401(client):
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    resp = client.post("/api/delete-stream", json={"repos": ["me/a"]})
    assert resp.status_code == 401


@respx.mock
def test_rename_endpoint_expired_token_returns_401(client):
    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    resp = client.post("/api/repos/me/a/rename", json={"new_name": "b"})
    assert resp.status_code == 401


def test_rename_endpoint_requires_token_before_name_validation(no_token_client):
    resp = no_token_client.post(
        "/api/repos/me/a/rename", json={"new_name": ".."}
    )
    assert resp.status_code == 401


def test_fork_reload_is_deferred_while_streaming(client):
    html = client.get("/").text
    assert "forkReloadPending" in html
    assert "if (isStreaming) { forkReloadPending = true; return; }" in html


@respx.mock
def test_unstar_stream_endpoint_requires_auth(no_token_client):
    resp = no_token_client.post(
        "/api/stars/unstar-stream", json={"repos": ["someone/cool"]}
    )
    assert resp.status_code == 401


@respx.mock
def test_unstar_stream_endpoint_success(client):
    respx.get("https://api.github.com/user/starred").mock(
        return_value=httpx.Response(200, json=[_repo_json("someone/cool")])
    )
    respx.delete("https://api.github.com/user/starred/someone/cool").mock(
        return_value=httpx.Response(204)
    )
    with client.stream(
        "POST",
        "/api/stars/unstar-stream",
        json={"repos": ["someone/cool"]},
    ) as resp:
        assert resp.status_code == 200
        events, payloads = _read_sse(resp)
    assert events == ["progress", "done"]
    assert payloads["progress"][0]["result"]["success"] is True
    assert payloads["progress"][0]["total"] == 1


@respx.mock
def test_unstar_stream_endpoint_skips_non_starred(client):
    respx.get("https://api.github.com/user/starred").mock(
        return_value=httpx.Response(200, json=[])
    )
    with client.stream(
        "POST",
        "/api/stars/unstar-stream",
        json={"repos": ["someone/cool"]},
    ) as resp:
        assert resp.status_code == 200
        events, payloads = _read_sse(resp)
    assert events == ["progress", "done"]
    assert payloads["progress"][0]["result"]["error_code"] == "not_starred"


def test_index_contains_star_batch_controls(client):
    html = client.get("/").text
    assert 'id="btn-unstar"' in html
    assert "unstarSelected()" in html
    assert "/api/stars/unstar-stream" in html
    assert "打开" not in html


@respx.mock
def test_unstar_stream_endpoint_expired_token_returns_401(client):
    respx.get("https://api.github.com/user/starred").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )
    resp = client.post(
        "/api/stars/unstar-stream", json={"repos": ["someone/cool"]}
    )
    assert resp.status_code == 401


@respx.mock
def test_unstar_stream_endpoint_rejects_empty_selection(client):
    resp = client.post("/api/stars/unstar-stream", json={"repos": []})
    assert resp.status_code == 400


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_index_contains_sort_and_favicon(client):
    html = client.get("/").text
    assert 'rel="icon"' in html
    assert "favicon.svg" in html
    assert 'data-sort="updated_at"' in html
    assert 'data-sort="stars"' in html
    icon = client.get("/static/favicon.svg")
    assert icon.status_code == 200
    assert "svg" in icon.text
