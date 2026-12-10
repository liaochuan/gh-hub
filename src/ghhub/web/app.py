from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ghhub.config import Settings
from ghhub.web.routes import TokenManager, create_router


def _github_status_response(exc: httpx.HTTPStatusError) -> JSONResponse:
    code = exc.response.status_code
    if code == 401:
        return JSONResponse({"detail": "GitHub Token 无效或已过期"}, 401)
    if code == 403:
        if exc.response.headers.get("X-RateLimit-Remaining") == "0":
            return JSONResponse(
                {"detail": "触发 GitHub 速率限制，请稍后重试"}, 403
            )
        return JSONResponse(
            {"detail": "GitHub 权限不足，请检查 Token 权限"}, 403
        )
    if code == 404:
        return JSONResponse({"detail": "仓库不存在或无权访问"}, 404)
    if code >= 500:
        return JSONResponse({"detail": "GitHub 服务暂时不可用"}, 502)
    return JSONResponse({"detail": f"GitHub API 错误（HTTP {code}）"}, code)


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = Settings.from_env()

    app = FastAPI(title="gh-hub")
    app.state.settings = settings
    app.state.token_manager = TokenManager()

    @app.exception_handler(httpx.HTTPStatusError)
    async def github_status_error(request, exc: httpx.HTTPStatusError):
        return _github_status_response(exc)

    @app.exception_handler(httpx.HTTPError)
    async def github_network_error(request, exc: httpx.HTTPError):
        return JSONResponse(
            {"detail": "连接 GitHub 失败，请检查网络或代理"}, 502
        )

    app.include_router(create_router(settings, app.state.token_manager))

    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return app
