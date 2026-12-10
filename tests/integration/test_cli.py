from typer.testing import CliRunner

from ghhub.cli.app import app

runner = CliRunner()


def test_removed_commands_do_not_exist(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test_token")
    for cmd in ("list", "diff", "sync", "delete"):
        result = runner.invoke(app, [cmd])
        assert result.exit_code != 0


def test_starts_server_without_options(monkeypatch):
    calls = {}
    monkeypatch.setattr(
        "ghhub.web.server.run_server",
        lambda web_app, host, port, **kwargs: calls.update(host=host, port=port, access_log=kwargs.get("access_log")),
    )
    monkeypatch.setattr(
        "ghhub.web.app.create_app", lambda settings: object()
    )
    monkeypatch.setattr("webbrowser.open", lambda url: None)
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert calls == {"host": "127.0.0.1", "port": 8000, "access_log": False}


def test_starts_server_with_port(monkeypatch):
    calls = {}
    monkeypatch.setattr(
        "ghhub.web.server.run_server",
        lambda web_app, host, port, **kwargs: calls.update(host=host, port=port, access_log=kwargs.get("access_log")),
    )
    monkeypatch.setattr(
        "ghhub.web.app.create_app", lambda settings: object()
    )
    monkeypatch.setattr("webbrowser.open", lambda url: None)
    result = runner.invoke(app, ["--port", "8123"])
    assert result.exit_code == 0
    assert calls == {"host": "127.0.0.1", "port": 8123, "access_log": False}


def test_accepts_host(monkeypatch):
    calls = {}
    monkeypatch.setattr(
        "ghhub.web.server.run_server",
        lambda web_app, host, port, **kwargs: calls.update(host=host, port=port, access_log=kwargs.get("access_log")),
    )
    monkeypatch.setattr(
        "ghhub.web.app.create_app", lambda settings: object()
    )
    monkeypatch.setattr("webbrowser.open", lambda url: None)
    result = runner.invoke(app, ["--host", "0.0.0.0", "--port", "8123"])
    assert result.exit_code == 0
    assert calls == {"host": "0.0.0.0", "port": 8123, "access_log": False}


def test_help_lists_connection_options():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for option in ("--host", "--port", "--config", "--access-log"):
        assert option in result.stdout


def test_access_log_flag_enables_request_logs(monkeypatch):
    calls = {}
    monkeypatch.setattr(
        "ghhub.web.server.run_server",
        lambda web_app, host, port, **kwargs: calls.update(
            host=host, port=port, access_log=kwargs.get("access_log")
        ),
    )
    monkeypatch.setattr(
        "ghhub.web.app.create_app", lambda settings: object()
    )
    monkeypatch.setattr("webbrowser.open", lambda url: None)
    result = runner.invoke(app, ["--access-log"])
    assert result.exit_code == 0
    assert calls["access_log"] is True
