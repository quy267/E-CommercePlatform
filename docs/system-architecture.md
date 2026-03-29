# System Architecture

## Overview

**Pragmatic Domain-Driven Clean Architecture** with async-first design. 8 business domains + 2 shared layers.

```
Request Flow:
HTTP Client → Uvicorn → FastAPI Router → Depends(get_session) → AsyncSession → asyncpg → PostgreSQL
            ↓ (notifications, emails)  Celery Worker (sync boundary) → PostgreSQL
```

## Domains (8 phases)

| Phase | Domain | Responsibility |
|-------|--------|-----------------|
| 2 | **auth** | User registration, JWT/OAuth2, token refresh |
| 3 | **products** | Product catalog, search (PostgreSQL FTS) |
| 4 | **cart** | Shopping cart operations |
| 5 | **orders** | Order creation, fulfillment workflows |
| 6 | **payments** | Stripe integration, payment processing |
| 7 | **inventory** | Stock levels, reservations, low-stock alerts |
| 8 | **reviews** | User reviews and ratings |
| 9 | **notifications** | Email, SMS, push notifications (Celery tasks) |

## Shared Layers

### core/
```
src/core/
├── config.py       # Settings from .env (Pydantic Settings)
├── exceptions.py   # AppException + subclasses + global handlers
├── logging.py      # Logger setup
└── security.py     # JWT encoding/decoding, password hashing
```

- **Config:** DatabaseURL, Redis, Stripe keys, SMTP, secret keys, CORS origins
- **Exceptions:** NotFoundException (404), UnauthorizedException (401), ForbiddenException (403), BadRequestException (400), ConflictException (409)
- **Security:** `hash_password()`, `verify_password()`, `create_access_token()`, `decode_token()`

### infra/
```
src/infra/
├── database.py     # AsyncSession factory, Base model, get_session
├── cache.py        # Redis client, get_redis
├── celery_app.py   # Celery configuration + task discovery
└── migrations/     # Alembic migrations
```

- **Database:** Async SQLAlchemy 2.0, asyncpg driver, expire_on_commit=False
- **Cache:** Redis for sessions, rate limiting, job queue
- **Celery:** Redis broker/backend, JSON serialization, acks_late=True

## Data Flow (Async)

### HTTP Request → Response
1. Client sends HTTP request to Uvicorn worker
2. FastAPI router receives request
3. Route handler calls `Depends(get_session)` → yields AsyncSession
4. Handler executes async queries: `await session.execute(stmt)`
5. sqlalchemy-asyncio defers to asyncpg driver
6. **asyncpg** sends query to PostgreSQL over TCP
7. PostgreSQL executes, returns result
8. asyncpg unpacks result → SQLAlchemy ORM → Pydantic schema → JSON response
9. Session auto-commits on success, rolls back on exception

**No implicit I/O:** expire_on_commit=False prevents lazy-loading in route handlers.

### Background Tasks (Celery)
1. Route handler publishes task: `send_notification.delay(user_id)`
2. Task enqueued in Redis
3. Celery worker picks up task
4. **Task uses sync SQLAlchemy** (blocking boundary)
5. Worker commits to PostgreSQL
6. Result stored in Redis (if needed)

## Docker Compose Services

| Service | Role | Dependency |
|---------|------|------------|
| **web** | Uvicorn + FastAPI | db, redis, migrate |
| **db** | PostgreSQL 16 | — |
| **redis** | Cache + task queue | — |
| **migrate** | Alembic migrations | db (healthy) |
| **celery-worker** | Task processing | db, redis |
| **celery-beat** | Scheduled tasks | redis |

**Health checks:** web, db, redis, celery-worker report readiness before dependent services start.

**Volumes:** `postgres_data` persists schema + data.

## Authentication & Authorization

- **Method:** JWT + OAuth2 (Bearer token)
- **Token type:** Access token (30 min) + Refresh token (7 days)
- **Scope:** Claim-based (roles: user, admin)
- **Storage:** Client-side (localStorage for SPA)
- **Refresh:** POST /auth/refresh sends refresh_token → new access_token

## Payments (Stripe)

- **Integration:** Stripe Checkout session creation
- **Webhook:** /webhooks/stripe listens for payment.intent.succeeded
- **Async:** Route triggers Celery task to update order status
- **PCI-DSS:** No card storage — delegated to Stripe

## Search

- **Implementation:** PostgreSQL Full-Text Search (FTS)
- **Indexes:** GIN on `products.search_vector`
- **Query:** `SELECT * FROM products WHERE search_vector @@ plainto_tsquery('...')`
- **No Elasticsearch:** Not in Phase 1 scope

## Rate Limiting

- **Method:** Redis key-value store + Sliding window
- **Endpoint:** `/auth/login` (5 attempts / 15 min)
- **Response:** 429 Too Many Requests if exceeded

## Caching

- **Session tokens:** Redis (expire matching JWT)
- **Product data:** Redis with TTL (5 min cache, 1 hour staleness)
- **Invalidation:** Explicit on product update (DELETE redis key)

## Database Optimization

### Indexes
- `users(email)` — unique, for login lookup
- `orders(user_id, created_at)` — range + FK
- `products(search_vector)` — GIN, FTS
- `order_items(order_id, product_id)` — FK relationships
- `cart_items(user_id)` — session lookups

### Query Patterns
- **N+1 Prevention:** Always use `selectinload()` for relationships
- **Pagination:** Cursor-based (better than offset for large sets)
- **Filtering:** Index on frequently filtered columns (status, created_at)

## Logging

- **Format:** JSON to stdout (Docker-friendly)
- **Levels:** DEBUG (dev), INFO (prod)
- **Correlation ID:** Optional X-Request-ID header for tracing
- **ELK Stack:** Out of Phase 1 scope

## Error Handling

### HTTP Error Responses
```json
{
  "detail": "User not found"
}
```

### Async Exception Flow
1. Route handler raises `AppException` subclass
2. Global exception handler catches it
3. Returns JSON response with status code
4. Session auto-rolls back (no explicit rollback needed in handler)

## Testing Strategy

- **Unit:** Service layer logic in isolation (mocked repos)
- **Integration:** Route → DB → Response with test fixtures
- **E2E:** Full HTTP flow with real AsyncClient
- **Coverage:** 90%+ target

## Deployment

### Docker
- Multi-stage: builder image (dependencies) → runtime image
- Non-root user for security
- Health checks on all services
- No hardcoded secrets (env vars only)

### CI/CD (Future)
- GitHub Actions: lint, test, coverage check
- Pre-push hooks prevent commits without passing tests
- Semantic versioning for releases

---

**Last Updated:** 2026-03-29 | **Status:** Phase 1 Foundation
