from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, config, days, emergency, report
from app.config import get_config
from app.services.errors import DomainError


async def _domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message, **exc.extra}},
        headers=exc.headers,
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="FocusLock API",
        version="0.1.0",
        description="Single source of truth for study days, verified minutes and phone lock state.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_config().cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_exception_handler(DomainError, _domain_error_handler)

    api = APIRouter(prefix="/api/v1")
    for module in (auth, days, emergency, config, report):
        api.include_router(module.router)
    app.include_router(api)

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
