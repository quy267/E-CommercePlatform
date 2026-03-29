# Codebase Summary

Quick reference for navigating the E-Commerce Platform codebase.

## Directory Structure

```
E-CommercePlatform/
├── src/
│   ├── core/                    # ~194 LOC: config, exceptions, logging, security
│   │   ├── config.py            # Pydantic Settings (DB, Redis, Stripe, SMTP, JWT)
│   │   ├── exceptions.py        # AppException + subclasses + global handlers
│   │   ├── logging.py           # Logger setup + JSON formatting
│   │   └── security.py          # JWT encode/decode, password hashing
│   │
│   ├── infra/                   # ~183 LOC: database, cache, celery, migrations
│   │   ├── database.py          # AsyncSession factory, Base model
│   │   ├── cache.py             # Redis client, connection pooling
│   │   ├── celery_app.py        # Celery config, task discovery
│   │   ├── middleware/
│   │   │   └── query_counter.py # N+1 detection via query logging
│   │   └── migrations/          # (Alembic) 7 async migrations
│   │
│   ├── auth/                    # ~311 LOC: registration, JWT, roles
│   │   ├── router.py            # 5 endpoints: register, login, refresh, me, logout
│   │   ├── service.py           # User creation, token validation
│   │   ├── repository.py        # User queries (by email, by ID)
│   │   ├── models.py            # User, UserRole (admin/vendor/customer)
│   │   ├── schemas.py           # Request/response Pydantic models
│   │   ├── dependencies.py      # get_current_user, OAuth2 scheme
│   │   └── tasks.py             # send_welcome_email (Celery)
│   │
│   ├── products/                # ~710 LOC: catalog, categories, search
│   │   ├── router.py            # 8 endpoints: CRUD, related, search
│   │   ├── service.py           # Product logic, search, aggregates
│   │   ├── repository.py        # FTS queries, pagination, relationships
│   │   ├── models.py            # Product, Category, TSVectorType
│   │   ├── schemas.py           # ProductCreate, ProductSchema, etc.
│   │   ├── dependencies.py      # get_product_or_404
│   │   └── tasks.py             # (None yet)
│   │
│   ├── cart/                    # ~370 LOC: shopping cart operations
│   │   ├── router.py            # 5 endpoints: get, add, update, remove, clear
│   │   ├── service.py           # Cart logic, item management
│   │   ├── repository.py        # Cart queries by user
│   │   ├── models.py            # Cart, CartItem
│   │   ├── schemas.py           # CartSchema, CartItemSchema
│   │   ├── dependencies.py      # get_cart_or_404
│   │   └── tasks.py             # (None yet)
│   │
│   ├── orders/                  # ~516 LOC: order lifecycle, status machine
│   │   ├── router.py            # 5 endpoints: create, list, detail, status, cancel
│   │   ├── service.py           # Order creation, status transitions
│   │   ├── repository.py        # Order queries, status filtering
│   │   ├── models.py            # Order, OrderItem, OrderStatus enum
│   │   ├── schemas.py           # OrderCreate, OrderSchema, StatusUpdate
│   │   ├── dependencies.py      # get_order_or_404, check_authorization
│   │   └── tasks.py             # send_order_confirmation (Celery)
│   │
│   ├── payments/                # ~515 LOC: Stripe, webhooks, refunds
│   │   ├── router.py            # 4 endpoints: checkout, webhook, status, refund
│   │   ├── service.py           # Stripe API calls, webhook handling
│   │   ├── repository.py        # Payment queries, idempotency check
│   │   ├── models.py            # Payment, ProcessedEvent, PaymentStatus
│   │   ├── schemas.py           # PaymentSchema, WebhookEvent
│   │   ├── dependencies.py      # get_payment_or_404
│   │   └── tasks.py             # send_payment_received (Celery)
│   │
│   ├── inventory/               # ~311 LOC: stock tracking, reservations
│   │   ├── router.py            # 3 endpoints: get stock, reserve, confirm
│   │   ├── service.py           # Stock logic, reservations
│   │   ├── repository.py        # Inventory queries, stock updates
│   │   ├── models.py            # Inventory (total, available, reserved)
│   │   ├── schemas.py           # InventorySchema, ReservationRequest
│   │   ├── dependencies.py      # (None yet)
│   │   └── tasks.py             # (None yet)
│   │
│   ├── reviews/                 # ~413 LOC: ratings, moderation
│   │   ├── router.py            # 6 endpoints: list, create, detail, update, delete, helpful
│   │   ├── service.py           # Review logic, aggregates, moderation
│   │   ├── repository.py        # Review queries, uniqueness checks
│   │   ├── models.py            # Review (user_id, product_id, rating, text)
│   │   ├── schemas.py           # ReviewCreate, ReviewSchema
│   │   ├── dependencies.py      # get_review_or_404, verify_purchase
│   │   └── tasks.py             # (None yet)
│   │
│   ├── notifications/           # ~253 LOC: Celery email tasks
│   │   ├── __init__.py
│   │   ├── tasks.py             # 4 tasks: welcome, order_confirmation, payment, shipment
│   │   ├── templates.py         # Email HTML generation
│   │   └── config.py            # SMTP settings
│   │
│   └── main.py                  # FastAPI app, lifespan, middleware, routes
│
├── tests/                       # 234 tests (88% coverage)
│   ├── conftest.py              # Fixtures: db_session, async_client, user_factory
│   ├── fixtures/
│   │   ├── auth_fixtures.py     # create_user, create_tokens
│   │   ├── product_fixtures.py  # create_product, create_category
│   │   ├── order_fixtures.py    # create_order, create_cart
│   │   └── payment_fixtures.py  # mock Stripe
│   ├── test_health.py           # Health endpoint
│   ├── test_auth_*.py           # Auth unit + integration
│   ├── test_products_*.py       # Products unit + integration
│   ├── test_cart_*.py           # Cart unit + integration
│   ├── test_orders_*.py         # Orders unit + integration
│   ├── test_payments_*.py       # Payments unit + integration
│   ├── test_inventory_*.py      # Inventory unit + integration
│   ├── test_reviews_*.py        # Reviews unit + integration
│   └── test_e2e_*.py            # End-to-end workflows
│
├── alembic/                     # Database migrations (7 total)
│   ├── versions/
│   │   ├── 001_*.py             # Users table
│   │   ├── 002_*.py             # Products & categories
│   │   ├── 003_*.py             # Cart & cart_items
│   │   ├── 004_*.py             # Orders & order_items
│   │   ├── 005_*.py             # Payments
│   │   ├── 006_*.py             # Inventory
│   │   ├── 007_*.py             # Reviews
│   │   └── env.py               # Async engine config
│   ├── alembic.ini              # Migration settings
│   └── script.py.mako           # Migration template
│
├── docker-compose.yml           # 6 services: web, db, redis, migrate, celery-worker, celery-beat
├── Dockerfile                   # Multi-stage build, non-root user
├── .env.example                 # Configuration template
├── requirements.txt             # Python dependencies
├── pyproject.toml               # Project config, Ruff, pytest
├── docs/
│   ├── index.md                 # Documentation index (navigation)
│   ├── code-standards.md        # Coding patterns, naming, testing
│   ├── system-architecture.md   # Architecture, domains, data flow
│   ├── project-overview-pdr.md  # Requirements, features, goals
│   ├── codebase-summary.md      # This file
│   ├── project-roadmap.md       # Status, phases, future work
│   ├── deployment-guide.md      # Setup, Docker, environment
│   └── project-changelog.md     # Release notes, versions
├── README.md                    # Project overview, quick start
└── .gitignore                   # Python, pytest, Docker, IDE ignores
```

## Domain Overview

| Domain | Files | LOC | Endpoints | Key Features |
|--------|-------|-----|-----------|--------------|
| **auth** | 7 | 311 | 5 | JWT, RBAC, password hashing, token refresh |
| **products** | 7 | 710 | 8 | CRUD, FTS search, categories, related products |
| **cart** | 7 | 370 | 5 | Add/remove items, price snapshot, clear |
| **orders** | 7 | 516 | 5 | Status machine, fulfillment, audit trail |
| **payments** | 8 | 515 | 4 | Stripe Checkout, webhooks, refunds, idempotency |
| **inventory** | 7 | 311 | 3 | Stock tracking, reservations, constraints |
| **reviews** | 7 | 413 | 6 | Ratings, aggregates, moderation, verification |
| **notifications** | 4 | 253 | 4 tasks | Email via Celery, templates, SMTP |
| **core** | 4 | 194 | — | Config, exceptions, logging, security |
| **infra** | 6 | 183 | — | Database, cache, celery, middleware |

**Total:** 68 files, ~3,848 LOC, 36 endpoints, 234 tests (88% coverage)

## Database Models (11 total)

```
User                    — user_id, email, password_hash, role, created_at
Category                — category_id, name, description
Product                 — product_id, title, description, price, stock, category, vendor_id, search_vector
Cart                    — cart_id, user_id, created_at
CartItem                — cart_item_id, cart_id, product_id, quantity, price_at_time
Order                   — order_id, user_id, status, total, created_at, confirmed_at
OrderItem               — order_item_id, order_id, product_id, quantity, price
Payment                 — payment_id, order_id, stripe_session_id, status, amount
ProcessedEvent          — event_id, event_key (idempotency), processed_at
Inventory               — inventory_id, product_id, total_stock, available_stock, reserved_stock
Review                  — review_id, product_id, user_id, rating, title, comment, verified_purchase
```

## Key Patterns

### Dependency Injection Chain
```python
# Per-request dependencies injected via FastAPI Depends()
async def get_session() -> AsyncSession       # From infra.database
async def get_current_user(token) -> User    # From auth.dependencies
async def get_cart(user, session) -> Cart    # From cart.dependencies

# Route handlers receive all dependencies
@router.get("/cart")
async def get_cart(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    repo = CartRepository(session)
    service = CartService(repo)
    return await service.get_user_cart(current_user.id)
```

### No Lazy Loading
```python
# Always use selectinload() for relationships
stmt = select(Product).options(selectinload(Product.category))
result = await session.execute(stmt)
product = result.scalar_one_or_none()
```

### Async Session Management
```python
# expire_on_commit=False prevents implicit I/O after commit
async with get_session() as session:
    stmt = select(User).filter(User.id == user_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    # User attributes available even after session closes
```

### Error Handling
```python
# Raise AppException subclasses
raise NotFoundException(detail="User not found")       # 404
raise UnauthorizedException(detail="Invalid token")   # 401
raise ForbiddenException(detail="Access denied")      # 403
raise BadRequestException(detail="Invalid input")     # 400
raise ConflictException(detail="Duplicate email")     # 409

# Global handler converts to JSON response
```

### Celery Tasks (Sync Boundary)
```python
# Route triggers async task
send_welcome_email.delay(user_id)

# Worker processes synchronously
@celery_app.task(max_retries=3)
def send_welcome_email(user_id: int):
    # Sync SQLAlchemy at worker boundary
    # Retries with exponential backoff on failure
```

## Testing Patterns

**Per-test isolation:**
- Fresh AsyncSession for each test
- Test database (SQLite with aiosqlite)
- Fixture factories (create_user, create_product)

**Query counter:** Middleware logs query count per test
**Async tests:** All tests use `@pytest.mark.asyncio` + `AsyncClient`

## Configuration

All settings from environment variables (Pydantic Settings):
- `DATABASE_URL` → PostgreSQL async connection
- `REDIS_URL` → Redis cache + broker
- `JWT_SECRET_KEY` → Token signing
- `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY` → Payment
- `SMTP_*` → Email delivery
- `CORS_ORIGINS` → Allowed origins

## Performance Optimizations

- **Connection pooling:** 20 connections, pre-ping, 3600s recycle
- **Query selectinload:** All relationships loaded eagerly
- **Indexes:** FK columns, email (unique), search_vector (GIN)
- **Pagination:** Cursor-based on large result sets
- **Caching:** Redis sessions, product data (5 min TTL)
- **Batch operations:** Multiple inserts in single query

---

**Last Updated:** 2026-03-29 | **Version:** 1.0.0
