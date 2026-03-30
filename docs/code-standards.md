# Code Standards

## Language & Framework
- **Python 3.11+** with type hints (100% coverage required)
- **FastAPI** for async HTTP routing
- **async/await** exclusively — no blocking calls in routes
- **Pydantic v2** for request/response validation
- **SQLAlchemy 2.0** with async driver (asyncpg)

## Project Structure

**Domain-driven clean architecture.** Each domain is self-contained:

```
src/{domain}/
├── router.py          # FastAPI router, rate-limited endpoints
├── schemas.py         # Pydantic request/response models (with Field constraints)
├── models.py          # SQLAlchemy ORM models
├── service.py         # Business logic, orchestration, ownership checks
├── repository.py      # Data access (queries with selectinload, mutations)
├── dependencies.py    # FastAPI Depends() factories (injected repos)
├── tasks.py           # (Optional) Celery background tasks
└── webhook_handlers.py # (Optional) Webhook processing logic
```

**Shared infrastructure:**
```
src/
├── core/              # config (fail-fast validators), exceptions, logging, security, rate_limit (220 LOC)
├── infra/
│   ├── database.py    # AsyncSession factory, expire_on_commit=False
│   ├── cache.py       # Redis pooling
│   ├── celery_app.py  # Celery config, task discovery
│   ├── model_events.py # SQLAlchemy before_flush hooks (auto updated_at)
│   └── middleware/
│       └── query_counter.py # Pure ASGI query logging
└── main.py            # FastAPI app, lifespan, security headers, middleware stack
```

## Naming Conventions

| Entity | Format | Example |
|--------|--------|---------|
| Files/modules | snake_case | `user_service.py`, `order_router.py` |
| Classes | PascalCase | `UserService`, `CreateOrderSchema` |
| Functions/methods | snake_case | `get_user_by_id()`, `process_payment()` |
| Constants | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT = 3`, `JWT_EXPIRE_MINUTES = 60` |
| Database tables | snake_case | `users`, `order_items`, `cart` |
| Enum values | UPPER_SNAKE_CASE | `UserRole.ADMIN`, `OrderStatus.PENDING` |

## Database Patterns

### SQLAlchemy 2.0 Async (asyncpg driver)
```python
# Always use AsyncSession (never blocking)
async def get_users(session: AsyncSession) -> list[User]:
    stmt = select(User)
    result = await session.execute(stmt)
    return result.scalars().all()
```

**Connection pool:** 20 connections, max_overflow=0, pre_ping=True, recycle=3600s

### Prevent Implicit I/O: expire_on_commit=False
```python
# Session factory configured with expire_on_commit=False
# User attributes remain accessible after session closes
async with get_session() as session:
    user = await repo.get_user(user_id)
    # User.email works even after session exits (no lazy load)
```

### No Lazy Loading: Always Use selectinload()
```python
from sqlalchemy.orm import selectinload
from sqlalchemy import select

# WRONG: Causes implicit I/O on lazy load
stmt = select(Product)
# product.category triggers implicit query after transaction closes

# CORRECT: Eager load relationships
stmt = select(Product).options(selectinload(Product.category))
result = await session.execute(stmt)
products = result.scalars().all()
# product.category is pre-loaded, no implicit I/O
```

### Before-Flush Hooks: Auto-Update Timestamps
```python
from datetime import datetime, timezone
from sqlalchemy import event
from sqlalchemy.orm import Session
from src.infra.database import Base

# Auto-update updated_at on any ORM mutation
@event.listens_for(Base, "before_flush")
def receive_before_flush(mapper, connection, target):
    """Automatically update updated_at timestamp before flush."""
    if hasattr(target, "updated_at"):
        target.updated_at = datetime.now(timezone.utc)
```

### Atomic Deduplication: Idempotency Keys
```python
# Prevent double-processing on webhook retry
class ProcessedEventRepository:
    async def mark_processed(self, event_key: str) -> bool:
        """Mark event as processed. Returns False if already processed."""
        try:
            processed_event = ProcessedEvent(event_key=event_key, processed_at=utcnow())
            self.session.add(processed_event)
            await self.session.flush()  # Atomic: unique constraint ensures one winner
            return True
        except IntegrityError:
            await self.session.rollback()
            return False  # Already processed
```

### Migrations (Alembic)
```bash
# Auto-generate migration
alembic revision --autogenerate -m "add users table"

# Migrate (runs in Docker migrate service)
alembic upgrade head
```
- Async engine configured in `alembic/env.py`
- Runs automatically on Docker startup
- 7 existing migrations (001-007)

## FastAPI & HTTP Patterns

### Route Handlers (Async + Rate Limited + IDOR Checks)
```python
from fastapi import Router, Depends, Request, status
from src.core.rate_limit import limiter
from src.infra.database import get_session
from src.auth.dependencies import get_current_active_user

router = Router(prefix="/products", tags=["products"])

@router.get("/{product_id}")
async def get_product(
    product_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_active_user),
) -> ProductSchema:
    """Get product detail (no auth required, but user context optional)."""
    repo = ProductRepository(session)
    product = await repo.get_by_id(product_id)
    if not product:
        raise NotFoundException(detail="Product not found")
    return ProductSchema.model_validate(product)

@router.post("/{order_id}/refund", status_code=200)
@limiter.limit("10/minute")  # Rate limit sensitive operations
async def refund_payment(
    request: Request,
    order_id: int,
    current_user: User = Depends(require_admin),  # Admin-only
    service: PaymentService = Depends(get_payment_service),
) -> RefundResponse:
    """Refund a payment (admin only, rate limited)."""
    return await service.refund(order_id)

@router.get("/payments/{order_id}")
async def get_payment(
    order_id: int,
    current_user: User = Depends(get_current_active_user),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentResponse:
    """Get payment status. IDOR check: owner or admin only."""
    is_admin = current_user.role == UserRole.ADMIN
    return await service.get_payment_status(order_id, current_user.id, is_admin=is_admin)
```

**Security patterns:**
- All sensitive endpoints use `get_current_active_user` (enforces authentication)
- Ownership checks: compare `current_user.id` with resource owner
- Admin-only endpoints use `require_admin` dependency
- Rate limiting on login/register endpoints (slowapi)
- No IDOR: service verifies user_id matches before returning resource

### Async Password Hashing (Bcrypt via Thread Pool)
```python
import asyncio
from src.core.security import hash_password, verify_password

# Hash (offloaded to thread pool, non-blocking)
hashed = await hash_password("MyPassword123")

# Verify (offloaded to thread pool, non-blocking)
is_valid = await verify_password("MyPassword123", hashed)

# Internal sync functions (called via asyncio.to_thread)
def _hash_password_sync(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def _verify_password_sync(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))

async def hash_password(plain: str) -> str:
    return await asyncio.to_thread(_hash_password_sync, plain)

async def verify_password(plain: str, hashed: str) -> bool:
    return await asyncio.to_thread(_verify_password_sync, plain, hashed)
```

**Why:** Bcrypt is CPU-intensive. Offloading to thread pool keeps event loop responsive.

### JWT Token Management (PyJWT)
```python
from jwt import encode, decode
from jwt.exceptions import PyJWTError
from src.core.config import settings

def create_access_token(data: dict) -> str:
    """Create 1-hour access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "type": "access"})
    return encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

def decode_token(token: str) -> dict:
    """Decode and validate JWT. Raises UnauthorizedException on failure."""
    try:
        payload = decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except PyJWTError:
        raise UnauthorizedException(detail="Invalid or expired token")
```

**Library choice:** PyJWT (industry standard) over python-jose (better maintenance, simpler API)

### Rate Limiting (slowapi)
```python
from fastapi import Request
from src.core.rate_limit import limiter

@router.post("/login")
@limiter.limit("5/minute")  # 5 requests per minute per IP
async def login(request: Request, credentials: LoginSchema):
    """Login endpoint with rate limiting."""
    # Prevent brute force attacks
    ...
```

### Dependency Injection Chain
```python
# Lowest-level dependencies
async def get_session() -> AsyncSession:
    # From infra.database

# Mid-level dependencies
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    # From auth.dependencies

# Route-level dependencies
@router.get("/me")
async def get_profile(
    current_user: User = Depends(get_current_user),
) -> UserSchema:
    return UserSchema.model_validate(current_user)
```

### Exception Handling
```python
from src.core.exceptions import (
    NotFoundException,          # 404
    UnauthorizedException,     # 401
    ForbiddenException,        # 403
    BadRequestException,       # 400
    ConflictException,         # 409
    AppException,              # Base class
)

# Raise subclasses (global handler converts to JSON)
if not user:
    raise NotFoundException(detail="User not found")

if user.is_banned:
    raise ForbiddenException(detail="Account disabled")

# Error response format
{"detail": "User not found"}
```

## Schemas (Pydantic v2 with Input Validation)

```python
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional

# Request schema with constraints
class CreateUserSchema(BaseModel):
    email: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)

# Order request with address constraints
class CreateOrderSchema(BaseModel):
    shipping_address: str = Field(..., min_length=1, max_length=255)
    billing_address: Optional[str] = Field(None, max_length=255)

# Review schema with length limits
class CreateReviewSchema(BaseModel):
    rating: int = Field(..., ge=1, le=5)  # 1-5 rating
    title: str = Field(..., min_length=1, max_length=500)
    comment: str = Field(..., min_length=1, max_length=5000)

# Cart item with quantity constraint
class AddCartItemSchema(BaseModel):
    product_id: int
    quantity: int = Field(..., ge=1, le=1000)  # At least 1, max 1000

# Response schema (from_attributes=True for ORM mapping)
class UserSchema(BaseModel):
    id: int
    email: str
    role: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

# Naming convention
# - Request: Create{Entity}Schema, Update{Entity}Schema
# - Response: {Entity}Schema (read-only)
# - Constraints: ge/le for numeric bounds, min_length/max_length for strings
```

**Validation principles:**
- All string inputs have max_length (prevent DoS)
- Numeric quantities use ge (greater-equal) bounds (prevent negative/zero)
- Email uses standard length limits (RFC 5321)
- Text fields (addresses, comments) have reasonable maximums
- Pydantic validates before endpoint logic (fail-fast)

## Testing Standards

### Framework Stack
- **pytest + pytest-asyncio** — Async test runner
- **httpx.AsyncClient** — Async HTTP client for routes
- **aiosqlite** — Test database (separate from production)
- **Fixtures** — Per-test database isolation, factories

### Test Organization
```
tests/
├── conftest.py                    # Global fixtures
├── fixtures/
│   ├── auth_fixtures.py           # create_user, create_tokens
│   ├── product_fixtures.py        # create_product, create_category
│   ├── order_fixtures.py          # create_order, create_cart
│   └── payment_fixtures.py        # mock Stripe responses
├── test_auth_unit.py              # Service logic (mocked repos)
├── test_auth_integration.py       # Route → DB → Response
├── test_products_unit.py
├── test_products_integration.py
└── test_e2e_user_flow.py          # Full workflows
```

### TDD Workflow
1. Write failing test
2. Implement feature (minimal code)
3. Verify test passes
4. Refactor if needed
5. Never disable tests
6. Target: 90%+ coverage per domain

### Async Test Example
```python
@pytest.mark.asyncio
async def test_create_user(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    # Arrange
    payload = {"email": "user@test.com", "password": "SecurePass123"}

    # Act
    response = await async_client.post("/auth/register", json=payload)

    # Assert
    assert response.status_code == 201
    user = await db_session.execute(
        select(User).filter(User.email == "user@test.com")
    )
    assert user.scalar_one_or_none() is not None
```

### Query Counter Middleware
```python
# Detects N+1 queries in integration tests
# QueryCounterMiddleware logs query count per request
# Assertion: assert X_QUERY_COUNT <= 5 in test

async def test_list_products(async_client: AsyncClient):
    response = await async_client.get("/products")
    query_count = int(response.headers.get("X-Query-Count", 0))
    assert query_count <= 3  # Expect max 3 queries
```

## Celery Background Tasks

### Configuration
- **Broker & backend:** Redis (same URL)
- **Serializer:** JSON (no pickle)
- **Acks late:** true (acknowledge after completion)
- **Max retries:** 3 with exponential backoff
- **Worker prefetch:** 1 (serial processing per worker)

### Task Definition
```python
# src/{domain}/tasks.py
from src.infra.celery_app import celery_app

@celery_app.task(bind=True, max_retries=3)
def send_welcome_email(self, user_id: int):
    try:
        # Sync code at worker boundary
        user = User.query.get(user_id)
        send_smtp(user.email, "Welcome!")
    except SMTPException as exc:
        # Retry with exponential backoff
        self.retry(exc=exc, countdown=60)

# Route triggers task asynchronously
send_welcome_email.delay(user_id=123)
```

## Search & Query Safety

### ILIKE Wildcard Escaping (SQL Injection Prevention)
```python
# WRONG: User input "50%off" would match "50 items off", not literal "50%off"
filters.append(Product.name.ilike(f"%{q}%"))

# CORRECT: Escape SQL LIKE metacharacters
escaped = q.replace("%", r"\%").replace("_", r"\_")
term = f"%{escaped}%"
filters.append(
    or_(
        Product.name.ilike(term, escape="\\"),      # Backslash as escape char
        Product.description.ilike(term, escape="\\"),
    )
)
```

**Why:** SQL LIKE has special chars (`%` = any chars, `_` = single char). Without escaping, user search "50%" matches "500", "501", etc. Escaping ensures literal matching.

### Email Template Safety (XSS Prevention)
```python
from html import escape

# WRONG: User name "John<script>alert('xss')</script>" would inject JS
body = f"<p>Welcome {user_name}!</p>"

# CORRECT: Escape HTML special characters
safe_name = escape(user_name)
body = f"<p>Welcome {safe_name}!</p>"
# Output: "<p>Welcome John&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;!</p>"
```

**Why:** Email clients render HTML. Unescaped user input could inject scripts. `html.escape()` converts `<` to `&lt;`, preventing injection.

## Code Quality

### Type Hints (100% coverage required)
```python
from typing import Optional
from datetime import datetime

# Functions
async def get_user(user_id: int) -> Optional[User]:
    pass

# Collections
users: list[User] = []
user_map: dict[int, User] = {}

# Return types always specified
async def process_order(order_id: int) -> OrderSchema:
    pass
```

### Logging (No print statements)
```python
from src.core.logging import get_logger

logger = get_logger(__name__)

# Structured logging with context
logger.info("User registered", extra={"user_id": 123, "email": email})
logger.warning("Payment retry #%d", attempt)
logger.error("Database error", exc_info=True)
```

### Error Handling
```python
# Try/catch for external services (HTTP, DB, payments)
try:
    session = stripe.checkout.Session.create(...)
except stripe.error.StripeError as e:
    logger.error("Stripe error: %s", e)
    raise BadRequestException(detail="Payment processing failed")

# Never swallow exceptions silently
# Always log before re-raising
```

## Linting & Formatting

### Ruff Configuration (pyproject.toml)
```toml
[tool.ruff]
select = ["E", "F", "I", "N", "W"]  # Errors, Warnings, Imports, Naming
ignore = ["E501"]                   # Line too long
target-version = "py311"
```

## Commit Messages

### Format
- **Type:** `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`
- **Scope:** `(domain)` e.g., `feat(products): add FTS search`
- **Message:** Imperative, present tense, lowercase
- **No AI references** in commit history

### Examples
```
feat(auth): implement JWT token refresh
fix(orders): prevent double-charge on webhook retry
test(payments): add Stripe webhook signature validation
docs(system-architecture): update async flow diagram
refactor(products): extract search logic to service
```

## Performance Rules

- **N+1 prevention:** selectinload() on all relationships
- **Pagination:** Cursor-based for large result sets (1000+)
- **Caching:** Redis for sessions, product data (5 min TTL)
- **Batch operations:** Bulk insert/update when possible
- **Query assertions:** Integration tests assert query count

---

**Last Updated:** 2026-03-29 | **Version:** 1.0.0 | **Status:** Complete
