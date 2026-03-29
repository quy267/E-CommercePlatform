# E-Commerce Platform API

Production-ready REST API for a scalable e-commerce platform with 8 domains, async-first architecture, and 234 passing tests (88% coverage). Built with Python, FastAPI, PostgreSQL, and Redis.

**Status:** v1.0.0 Released (2026-03-29) | All 10 phases complete

## Tech Stack

| Component | Technology |
|-----------|------------|
| **Language** | Python 3.11+ |
| **Framework** | FastAPI (async) |
| **Database** | PostgreSQL 16 + SQLAlchemy 2.0 |
| **Async Driver** | asyncpg |
| **Cache & Queue** | Redis 7 |
| **Task Processing** | Celery 5.4 + Beat |
| **Migrations** | Alembic (async) |
| **Auth** | JWT HS256 + OAuth2 Bearer |
| **Payments** | Stripe Checkout + Webhooks |
| **Testing** | pytest + pytest-asyncio (234 tests) |
| **Container** | Docker Compose (6 services) |

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Python 3.11+ (local dev only)

### Run with Docker
```bash
git clone <repo>
cd E-CommercePlatform
cp .env.example .env
docker-compose up -d
curl http://localhost:8000/health
# {"status": "healthy"}
```

Services: API (port 8000), PostgreSQL (5432), Redis (6379)

### Local Development
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

pytest --cov=src --cov-report=html  # Run 234 tests
docker-compose up -d db redis       # Local services
uvicorn src.main:app --reload       # Dev server
```

## Project Structure

```
src/
├── core/               # config, exceptions, logging, security
├── infra/              # database, cache, celery, migrations
├── auth/               # User registration, JWT, roles (5 endpoints)
├── products/           # Catalog, categories, search FTS (8 endpoints)
├── cart/               # Shopping cart operations (5 endpoints)
├── orders/             # Order lifecycle, status machine (5 endpoints)
├── payments/           # Stripe checkout & webhooks (4 endpoints)
├── inventory/          # Stock tracking, reservations (3 endpoints)
├── reviews/            # Ratings, moderation (6 endpoints)
├── notifications/      # Celery email tasks (4 tasks)
└── main.py             # FastAPI app + lifespan

tests/                 # 234 tests (88% coverage)
alembic/              # 7 async migrations
docker-compose.yml    # 6 services: web, db, redis, migrate, workers
```

## API Endpoints (36 total)

**Auth (5):** register, login, refresh, profile (get/update)
**Products (8):** CRUD, related products, search
**Cart (5):** get, add/update/remove items, clear
**Orders (5):** create, list, detail, status, cancel
**Payments (4):** checkout, webhook, status, refund
**Inventory (3):** stock check, reserve, confirm
**Reviews (6):** list, create, update, delete, approve, helpful
**Health (1):** GET /health

## Key Features

**Architecture:**
- Pragmatic Domain-Driven Clean Architecture (8 domains + 2 shared layers)
- No N+1 queries: selectinload() enforced
- Async-first: All code uses async/await
- No implicit I/O: expire_on_commit=False

**Database:**
- PostgreSQL 16 + SQLAlchemy 2.0 async
- Alembic migrations auto-run on startup
- Full-text search (FTS) on products
- Indexes on FK, email, search_vector

**Security:**
- JWT authentication (1h access + 7d refresh)
- Role-based access control (admin, vendor, customer)
- Password hashing with bcrypt
- OAuth2 Bearer token scheme
- Stripe webhook signature validation

**Integrations:**
- Stripe Checkout sessions + webhooks
- SMTP email notifications (Celery tasks)
- Redis caching + session management
- Background job processing

**Testing:**
- 234 tests, 88% coverage
- pytest + pytest-asyncio + httpx
- Per-test database isolation
- Query counter middleware (N+1 detection)

## Documentation

- **[Code Standards](./docs/code-standards.md)** — Patterns, naming, async rules
- **[System Architecture](./docs/system-architecture.md)** — Domains, data flow, Docker setup
- **[Project Overview (PDR)](./docs/project-overview-pdr.md)** — Requirements, features, goals
- **[Codebase Summary](./docs/codebase-summary.md)** — Quick reference guide
- **[Project Roadmap](./docs/project-roadmap.md)** — Phases, status, future work
- **[Deployment Guide](./docs/deployment-guide.md)** — Local & Docker setup
- **[Changelog](./docs/project-changelog.md)** — Releases, versions, implemented features

## Development Phases

| Phase | Domain | Lines | Endpoints | Status |
|-------|--------|-------|-----------|--------|
| 1 | Foundation | ~200 | 1 (/health) | Done |
| 2 | Auth | ~311 | 5 | Done |
| 3 | Products | ~710 | 8 | Done |
| 4 | Cart | ~370 | 5 | Done |
| 5 | Orders | ~516 | 5 | Done |
| 6 | Payments | ~515 | 4 | Done |
| 7 | Inventory | ~311 | 3 | Done |
| 8 | Reviews | ~413 | 6 | Done |
| 9 | Notifications | ~253 | 4 tasks | Done |
| 10 | Testing | — | — | Done (88% coverage) |

**Total:** ~3,848 LOC, 36 endpoints, 234 tests

## Testing

```bash
pytest                                  # Run all 234 tests
pytest --cov=src --cov-report=html    # Coverage report
pytest tests/test_auth.py -v          # Specific domain
pytest --markers=integration          # Filter by mark
```

## Environment Variables

Key settings (see `.env.example` for complete reference):
- `DATABASE_URL` — PostgreSQL connection
- `REDIS_URL` — Redis broker
- `JWT_SECRET_KEY` — Token signing key
- `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY` — Payment processor
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` — Email
- `CORS_ORIGINS` — Allowed origins (comma-separated)

## Contributing

1. Read [Code Standards](./docs/code-standards.md)
2. Follow TDD: test → implement → refactor
3. Run `pytest --cov=src` before commit
4. Use conventional commits: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`
5. Aim for 90%+ test coverage per module

---

**Version:** 1.0.0 | **Release:** 2026-03-29 | **Python:** 3.11+ | **License:** MIT
