"""FastAPI 入口：启动初始化 DB、装配 Mock 适配器与只读路由。"""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app.api.errors import AppError, ErrorCode, error_envelope
from app.api.factory import build_dashboard_service, data_mode
from app.api.routes import router
from app.config import load_settings
from app.infra.db import init_db
from app.infra.scheduler import start_scheduler, stop_scheduler
from app.logging_utils import configure_logging

WEB_INDEX = Path(__file__).resolve().parent / "web" / "index.html"
logger = logging.getLogger("lotmi.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.state.settings
    init_db(settings.db_path)
    app.state.dashboard_service = build_dashboard_service(settings)
    # 确认闸门签名密钥仅写操作 prepare 需要，启动期不构造闸门、不触达该密钥；
    # 由 app/api/routes.py 的 _confirmation_gate() 首次写操作时惰性构造。
    scheduler = start_scheduler(settings, app.state.dashboard_service)
    try:
        yield
    finally:
        stop_scheduler(scheduler)


def create_app() -> FastAPI:
    settings = load_settings()
    configure_logging(settings.log_level)
    # 只打印模式与 provider 名称，绝不打印任何凭据值。
    logger.info("启动模式 data_mode=%s provider=%s", data_mode(settings), settings.api_provider.value)
    app = FastAPI(
        title="Lotmi Auto (阶段 1-3)",
        description="只读 MVP 看板 + 确认闸门骨架；默认 Mock，写操作默认禁写。",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        # 只记录 method/path，不记录 headers/body/query 中的敏感字段
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(error_envelope(exc, rid), status_code=200)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        error = AppError(ErrorCode.E_VALIDATION, "请求参数校验失败", request_id=rid)
        return JSONResponse(error_envelope(error, rid), status_code=200)

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_INDEX)

    app.include_router(router)
    return app


app = create_app()
