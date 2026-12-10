import webbrowser

import typer

from ghhub.config import load_settings

app = typer.Typer(help="gh-hub - GitHub repository dashboard")


@app.command()
def main(
    port: int = typer.Option(None, "--port", help="Port (default from config)"),
    host: str = typer.Option(
        "127.0.0.1", "--host", help="Bind host (use 0.0.0.0 in containers)"
    ),
    config: str = typer.Option(None, "--config", help="Path to config.yaml"),
    access_log: bool = typer.Option(
        False, "--access-log", help="Show uvicorn request logs"
    ),
):
    """Start the gh-hub web interface."""
    settings = load_settings(config)

    port = port or settings.web_port
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{display_host}:{port}"
    if settings.github_token:
        typer.echo(f"Starting gh-hub at {url} (token loaded from env)")
    else:
        typer.echo(
            f"Starting gh-hub at {url} (no token, login page will be shown)"
        )
    webbrowser.open(url)

    from ghhub.web.app import create_app
    from ghhub.web.server import run_server

    web_app = create_app(settings)
    run_server(web_app, host, port, access_log=access_log)


if __name__ == "__main__":
    app()
