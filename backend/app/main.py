import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.api.backtest import router as backtest_router
from app.api.market_board import router as board_router
from app.api.ratings import router as ratings_router
from app.api.routes import router
from app.api.watchlists import router as watchlists_router
from app.core.config import PRODUCT_VERSION, ROOT, Settings, settings
from app.core.db import make_engine
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

logger = logging.getLogger("valuecompass")


def create_app(config: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.engine = make_engine(config or settings())
        try:
            yield
        finally:
            application.state.engine.dispose()

    app = FastAPI(title="ValueCompass API", version=PRODUCT_VERSION, lifespan=lifespan)
    app.include_router(router)
    app.include_router(ratings_router)
    app.include_router(watchlists_router)
    app.include_router(board_router)
    app.include_router(backtest_router)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return JSONResponse(
            {"error": {"code": f"http_{exc.status_code}", "message": exc.detail}}, status_code=exc.status_code
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        issues = [{"location": issue["loc"], "type": issue["type"]} for issue in exc.errors()]
        return JSONResponse(
            {"error": {"code": "validation_error", "message": "请求参数无效", "issues": issues}},
            status_code=422,
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_: Request, exc: SQLAlchemyError):
        logger.error("database_error type=%s", type(exc).__name__)
        return JSONResponse(
            {"error": {"code": "database_unavailable", "message": "数据库暂不可用，请检查迁移"}},
            status_code=503,
        )

    frontend = ROOT / "frontend" / "dist"
    if (frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app


app = create_app()


def serve() -> None:
    import uvicorn

    config = settings()
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":
    serve()
