"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from starlette.requests import Request
from starlette.responses import Response

from src.core.config import settings
from src.core.exceptions import register_exception_handlers
from src.core.rate_limit import limiter
from src.core.logging import get_logger, setup_logging
from src.infra.cache import close_redis
from src.infra.database import close_connection
from src.infra.middleware.query_counter import QueryCounterMiddleware
import src.infra.model_events  # noqa: F401 — register event hooks

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan: startup and shutdown events."""
    logger.info("Application starting up")
    yield
    logger.info("Application shutting down")
    await close_connection()
    await close_redis()


app = FastAPI(
    title="E-Commerce Platform API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

# Security headers
@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if not settings.DEBUG:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# Query counter middleware — logs N+1 suspects
app.add_middleware(QueryCounterMiddleware)

# Rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Register global exception handlers
register_exception_handlers(app)

# Include domain routers
from src.auth.router import router as auth_router  # noqa: E402
from src.cart.router import router as cart_router  # noqa: E402
from src.inventory.router import router as inventory_router  # noqa: E402
from src.orders.router import router as orders_router  # noqa: E402
from src.payments.router import router as payments_router  # noqa: E402
from src.products.router import router as products_router  # noqa: E402
from src.reviews.router import router as reviews_router  # noqa: E402

app.include_router(auth_router)
app.include_router(products_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(inventory_router)
app.include_router(payments_router)
app.include_router(reviews_router)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}
