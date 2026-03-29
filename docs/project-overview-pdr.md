# Project Overview & Product Development Requirements

## Vision

Build a production-ready, async-first e-commerce REST API that demonstrates enterprise patterns (clean architecture, domain-driven design, comprehensive testing) while providing a fully functional marketplace platform.

## Target Users

**Primary:** Merchants and customers using a web or mobile storefront
**Secondary:** System administrators, developers extending the platform

## Business Goals

- Serve thousands of concurrent users without blocking
- Enable seamless product discovery, purchasing, and payment processing
- Provide real-time inventory management and order fulfillment tracking
- Deliver reliable, measurable quality (90%+ test coverage)

## Functional Requirements

### Authentication & Authorization (Phase 2)
- User registration with email + password
- JWT token-based authentication (1h access, 7d refresh)
- Role-based access control: admin, vendor, customer
- Logout endpoint (token blacklist)
- Secure password hashing (bcrypt)

### Products & Catalog (Phase 3)
- CRUD operations for products (create, read, update, delete)
- Product categories and associations
- Full-text search on title, description, categories (PostgreSQL FTS)
- Related products by category
- Vendor ownership and visibility rules

### Shopping Cart (Phase 4)
- Add/remove products from cart
- Update item quantities
- Price snapshot (capture price at cart time)
- Clear cart
- Per-user cart isolation

### Orders & Fulfillment (Phase 5)
- Create order from cart
- Order status machine: pending → confirmed → shipped → delivered
- Order listing and detail views
- Cancel order (if not shipped)
- Audit trail (created_at, confirmed_at, updated_at)

### Payments (Phase 6)
- Stripe Checkout session creation
- Webhook receiver (payment.intent.succeeded, charge.refunded)
- Payment status tracking
- Refund processing
- Idempotency key for retry safety

### Inventory Management (Phase 7)
- Real-time stock level tracking
- Reserve stock on checkout
- Confirm reservation on payment
- Release reserved stock on cancellation
- Low-stock alerts
- Stock constraints (available >= 0)

### Reviews & Ratings (Phase 8)
- User reviews on products (1-5 star rating)
- One review per user per product (uniqueness constraint)
- Verified purchase requirement
- Admin moderation flag
- Aggregate ratings (avg_rating, review_count cached on product)
- Helpful upvote tracking

### Notifications (Phase 9)
- Welcome email on registration
- Order confirmation email
- Payment received notification
- Shipment notification
- SMTP-based delivery via Celery task queue
- Exponential backoff retry logic

## Non-Functional Requirements

### Performance & Scalability
- **Async-first:** All HTTP handlers use async/await (FastAPI + asyncio)
- **Connection pooling:** SQLAlchemy pool (20 connections, no overflow)
- **No N+1 queries:** selectinload() enforced in all repository methods
- **Query counting:** Middleware detects suspicious patterns in tests
- **Pagination:** Cursor-based ordering on large result sets
- **Caching:** Redis for sessions, product data (5 min TTL)

### Reliability
- **Database:** PostgreSQL 16 with async driver (asyncpg)
- **Migrations:** Alembic auto-run on startup (zero-downtime compatible)
- **Health checks:** HTTP probes on all Docker services
- **Error recovery:** Celery task retry with exponential backoff
- **Idempotency:** Webhook handlers implement duplicate detection

### Security
- **Authentication:** JWT HS256 signature, token expiry enforced
- **Authorization:** Role-based (admin, vendor, customer)
- **Password:** bcrypt hashing with salt
- **PCI-DSS:** No card storage (delegated to Stripe)
- **Webhook validation:** HMAC-SHA256 signature check
- **CORS:** Configurable allowed origins
- **No secrets in code:** All keys from environment variables

### Testing & Quality
- **Coverage target:** 90%+ (achieved 88%)
- **Test suite:** 234 tests (unit + integration + E2E)
- **Framework:** pytest + pytest-asyncio + httpx
- **CI-ready:** Linting (Ruff), type hints (100%), docstrings

### Maintainability
- **Clean architecture:** Router → Service → Repository pattern
- **Domain-driven:** Each domain self-contained (router, service, repo, models, schemas)
- **Type safety:** Full type hints (Pydantic v2)
- **Logging:** Structured JSON format
- **Documentation:** README, architecture guide, code standards, changelog

## API Design Principles

1. **RESTful:** Standard HTTP methods (GET, POST, PATCH, DELETE) + status codes
2. **JSON payloads:** Request/response bodies in JSON with Pydantic validation
3. **Bearer tokens:** Authorization header: `Authorization: Bearer <token>`
4. **Error responses:** Consistent format: `{"detail": "error message"}`
5. **Pagination:** Query params (limit, offset) or cursor-based
6. **Filtering:** Query params for status, category, date range
7. **Sorting:** Query param (sort_by=field, order=asc/desc)

## Technical Stack Decisions

**Why async/await?** Thousands of concurrent requests without thread overhead.
**Why PostgreSQL?** ACID compliance, FTS, JSON operators, proven at scale.
**Why Celery + Redis?** Decouple long-running tasks (email, webhooks) from HTTP.
**Why clean architecture?** Isolate business logic from framework details.
**Why DDD?** Scale codebase as domains grow (each domain = isolated module).
**Why 90%+ coverage?** Catch regressions early, confidence in refactoring.

## Success Metrics

- All 36 API endpoints functional
- 234 tests passing, 88% code coverage
- 0 N+1 query issues (query counter validation)
- Sub-100ms response times for 95th percentile
- 99.9% uptime (Docker health checks)
- Zero unhandled exceptions in production logs

## Known Limitations (Future Enhancements)

- **No rate limiting** on endpoints (Phase 11)
- **No file uploads** (product images)
- **No Elasticsearch** (PostgreSQL FTS sufficient for Phase 1)
- **No monitoring** (ELK stack, Prometheus)
- **No admin UI** (dashboard is out of scope)
- **No subscription billing** (Stripe recurring)

## Dependencies

- **Python 3.11+** — Language runtime
- **PostgreSQL 16** — Primary datastore
- **Redis 7** — Cache + message broker
- **Stripe API** — Payment processing
- **SMTP server** — Email delivery
- **Docker** — Container runtime

---

**Status:** Phase 1-10 Complete | **Version:** 1.0.0 | **Date:** 2026-03-29
