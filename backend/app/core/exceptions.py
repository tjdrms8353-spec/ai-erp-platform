"""공통 예외 및 에러 응답 형식.

API_SPEC 공통 규칙: 오류 시 { "detail": "...", "code": "..." }.
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """애플리케이션 공통 예외."""

    def __init__(self, detail: str, code: str = "APP_ERROR", status_code: int = 400):
        self.detail = detail
        self.code = code
        self.status_code = status_code
        super().__init__(detail)


class NotFoundError(AppError):
    def __init__(self, detail: str = "리소스를 찾을 수 없습니다"):
        super().__init__(detail=detail, code="NOT_FOUND", status_code=404)


class ForbiddenError(AppError):
    def __init__(self, detail: str = "권한이 없습니다"):
        super().__init__(detail=detail, code="FORBIDDEN", status_code=403)


class ValidationAppError(AppError):
    def __init__(self, detail: str):
        super().__init__(detail=detail, code="VALIDATION_ERROR", status_code=422)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": exc.code},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": "서버 내부 오류가 발생했습니다", "code": "INTERNAL_ERROR"},
        )
