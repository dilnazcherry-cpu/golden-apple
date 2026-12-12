import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.cache import rate_limit_exceeded
from app.config import settings
from app.routers import auth, cart, orders, payments, products

logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("golden.api")

app = FastAPI(title="Золотое Яблоко - API интернет-магазина", version="1.0.0",
              description="Реализация API из части 1 (СРС). Базовый адрес: /api/v1")


@app.middleware("http")
async def request_middleware(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex  # аналог Trace-ID
    start = time.time()
    ip = request.client.host if request.client else "unknown"
    if rate_limit_exceeded(ip):
        log.warning("rid=%s 429 %s %s", rid, request.method, request.url.path)
        return JSONResponse(status_code=429, content={"detail": "Too many requests"},
                            headers={"X-Request-ID": rid})
    try:
        response = await call_next(request)
    except Exception:
        log.exception("rid=%s unhandled error %s %s", rid, request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"},
                            headers={"X-Request-ID": rid})
    response.headers["X-Request-ID"] = rid
    log.info("rid=%s %s %s -> %s (%.0f ms)", rid, request.method, request.url.path,
             response.status_code, (time.time() - start) * 1000)
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # по части 1 некорректный запрос -> 400 Bad Request
    errors = [{"field": ".".join(str(x) for x in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=400, content={"detail": "Bad request", "errors": errors})


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


for r in (auth.router, products.router, cart.router, orders.router, payments.router):
    app.include_router(r, prefix="/api/v1")
