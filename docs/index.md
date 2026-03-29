# E-Commerce Platform Documentation Index

**Project Status:** v1.0.0 Released (2026-03-29) | All 10 phases complete

Navigation hub for comprehensive documentation on E-Commerce Platform API architecture, standards, and deployment.

## Start Here

- **[README.md](../README.md)** — Project overview, quick start, tech stack, 36 endpoints
- **[Quick Start](#quick-start)** — Get running in 5 minutes (Docker)

## Core Documentation

### [Project Overview & PDR](./project-overview-pdr.md)
**Product Development Requirements** for entire platform.
- Vision, goals, target users
- Functional requirements by domain
- Non-functional requirements (async, 90%+ coverage, no N+1)
- API design principles
- Technical stack decisions

### [Code Standards](./code-standards.md)
**Development guidelines and best practices.**
- Language & framework (Python 3.11+, FastAPI, async/await)
- Project structure (domain-driven clean architecture)
- Naming conventions (files, classes, functions, constants)
- Database patterns (SQLAlchemy 2.0, asyncpg, selectinload())
- FastAPI route design and dependency injection
- Schema validation (Pydantic v2)
- Testing standards (pytest, 90%+ coverage, TDD)
- Celery background tasks
- Code quality, linting, logging, error handling

### [System Architecture](./system-architecture.md)
**System design, data flows, and infrastructure overview.**
- High-level architecture diagram (HTTP flow, async boundary, Celery)
- 8 business domains + 2 shared layers (core, infra)
- Shared layers: config, exceptions, logging, security, database, cache, celery
- Data flow: synchronous HTTP requests and async background tasks
- Docker Compose topology (6 services)
- Authentication & authorization (JWT + OAuth2, RBAC)
- Payment flow (Stripe Checkout + webhooks)
- Search implementation (PostgreSQL FTS)
- Database schema (11 tables, 8 indexes)
- Query optimization (no N+1, eager loading, pagination)
- Error handling and logging
- Testing architecture (234 tests, 88% coverage)

### [Codebase Summary](./codebase-summary.md)
**Quick reference guide for codebase structure.**
- Complete directory tree (68 files, ~3,848 LOC)
- Domain overview table (files, LOC, endpoints, features)
- Database models (11 entities)
- Key patterns (DI chain, no lazy loading, async sessions, error handling, Celery tasks)
- Testing patterns (isolation, query counter)
- Configuration overview
- Performance optimizations

### [Project Roadmap](./project-roadmap.md)
**Project phases, completion status, and future work.**
- Phases 1-10 (complete): Foundation through Testing & Release
- Known limitations & future enhancements (Phases 11-20)
- Current test coverage breakdown
- Quality metrics (coverage, endpoints, LOC)
- Performance baseline
- Release history and version notes

### [Deployment Guide](./deployment-guide.md)
**Setup instructions for local development and Docker deployment.**
- Prerequisites (Python, Docker, optional services)
- Quick start (Docker in 3 commands)
- Local development setup (virtual env, dependencies, migrations)
- Docker deployment (environment, services, health checks)
- Environment variables reference
- Database access and management
- Testing and logs
- Troubleshooting guide
- Production deployment checklist
- Performance tuning

### [Project Changelog](./project-changelog.md)
**Release notes and feature history.**
- v0.1.0: Phase 1 Foundation
- v0.2.0: Phase 2 Auth
- v0.3.0: Phase 3 Products & Search
- v0.4.0: Phase 4 Cart
- v0.5.0: Phase 5 Orders
- v0.6.0: Phase 6 Payments
- v0.7.0: Phase 7 Inventory
- v0.8.0: Phase 8 Reviews
- v0.9.0: Phase 9 Notifications
- v1.0.0: Phase 10 Testing & Release
- Final stats: 36+ endpoints, 234 tests, 88% coverage

## Quick Start

### Docker (Recommended)
```bash
git clone <repo> && cd E-CommercePlatform
cp .env.example .env
docker-compose up -d
curl http://localhost:8000/health
```

### Local Development
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
docker-compose up -d db redis          # Start infra only
alembic upgrade head                   # Run migrations
uvicorn src.main:app --reload          # Dev server (port 8000)
pytest --cov=src                       # Run tests
```

See [Deployment Guide](./deployment-guide.md) for details.

## Project Structure at a Glance

```
E-CommercePlatform/
├── src/                              # 3,848 LOC, 68 files
│   ├── core/                         # ~194 LOC: config, exceptions, logging, security
│   ├── infra/                        # ~183 LOC: database, cache, celery, middleware
│   ├── auth/        (5 endpoints)    # User registration, JWT, RBAC
│   ├── products/    (8 endpoints)    # CRUD, FTS search, categories
│   ├── cart/        (5 endpoints)    # Shopping cart operations
│   ├── orders/      (5 endpoints)    # Order lifecycle, status machine
│   ├── payments/    (4 endpoints)    # Stripe checkout, webhooks, refunds
│   ├── inventory/   (3 endpoints)    # Stock tracking, reservations
│   ├── reviews/     (6 endpoints)    # Ratings, moderation, verification
│   ├── notifications/ (4 Celery tasks) # Email notifications
│   └── main.py                       # FastAPI app, lifespan, routes
│
├── tests/                            # 234 tests, 88% coverage
├── alembic/                          # 7 database migrations
├── docker-compose.yml                # 6 services
├── Dockerfile                        # Multi-stage build
├── docs/                             # You are here
├── README.md                         # Project overview
└── requirements.txt                  # Python dependencies
```

## Technologies

| Component | Version | Purpose |
|-----------|---------|---------|
| Python | 3.11+ | Language |
| FastAPI | >=0.115 | Async web framework |
| PostgreSQL | 16 | Primary database |
| SQLAlchemy | 2.0+ | Async ORM |
| asyncpg | 0.30+ | PostgreSQL async driver |
| Redis | 7 | Cache & message broker |
| Celery | 5.4+ | Background task queue |
| Alembic | 1.14+ | Database migrations |
| Pydantic | v2 | Data validation |
| pytest | 8.3+ | Testing framework |
| Stripe API | Latest | Payment processing |
| Docker | Latest | Containerization |

## Key Features

| Feature | Status | Details |
|---------|--------|---------|
| Async HTTP | ✓ Done | FastAPI + asyncio, no blocking |
| Database | ✓ Done | PostgreSQL + SQLAlchemy 2.0 async |
| No N+1 queries | ✓ Done | selectinload() enforced, query counter middleware |
| Authentication | ✓ Done | JWT (1h access, 7d refresh), OAuth2 Bearer |
| RBAC | ✓ Done | admin, vendor, customer roles |
| Full-text search | ✓ Done | PostgreSQL FTS + GiST index |
| Payments | ✓ Done | Stripe Checkout + webhook signature validation |
| Inventory | ✓ Done | Stock tracking with reservations |
| Reviews | ✓ Done | Ratings, verified purchase, aggregates |
| Email | ✓ Done | Celery tasks, SMTP, exponential backoff |
| Testing | ✓ Done | 234 tests, 88% coverage |
| Docker | ✓ Done | Docker Compose, multi-stage build |

## Development Phases (All Complete)

| Phase | Domain | Endpoints | Status | Date |
|-------|--------|-----------|--------|------|
| 1 | Foundation | 1 | ✓ Complete | 2026-03-29 |
| 2 | Auth | 5 | ✓ Complete | 2026-03-29 |
| 3 | Products | 8 | ✓ Complete | 2026-03-29 |
| 4 | Cart | 5 | ✓ Complete | 2026-03-29 |
| 5 | Orders | 5 | ✓ Complete | 2026-03-29 |
| 6 | Payments | 4 | ✓ Complete | 2026-03-29 |
| 7 | Inventory | 3 | ✓ Complete | 2026-03-29 |
| 8 | Reviews | 6 | ✓ Complete | 2026-03-29 |
| 9 | Notifications | 4 tasks | ✓ Complete | 2026-03-29 |
| 10 | Testing | 234 tests | ✓ Complete | 2026-03-29 |

## Common Tasks

### Run Application
```bash
docker-compose up -d
```

### Run Tests
```bash
pytest                                  # All tests
pytest --cov=src --cov-report=html    # With coverage
pytest tests/test_auth_*.py -v        # Specific domain
```

### Create Database Migration
```bash
alembic revision --autogenerate -m "add column"
alembic upgrade head
```

### Launch Celery Worker
```bash
celery -A src.infra.celery_app:celery_app worker -l info
```

### View Logs
```bash
docker-compose logs -f web          # FastAPI
docker-compose logs -f db           # PostgreSQL
docker-compose logs -f redis        # Redis
```

## Documentation Statistics

- **Total docs:** 8 files
- **Total lines:** ~2,500 LOC
- **Codebase covered:** 100% (all 8 domains documented)
- **Examples included:** 50+
- **Diagrams:** Data flow, architecture, decision tree

## Contributing

See [Code Standards](./code-standards.md) for:
- Naming conventions
- Code organization
- Testing requirements
- Commit message format
- Pre-commit checks

## Support

- **Issues:** Check [Troubleshooting](./deployment-guide.md#troubleshooting) first
- **Questions:** Refer to [Code Standards](./code-standards.md) and [System Architecture](./system-architecture.md)
- **Setup Help:** See [Deployment Guide](./deployment-guide.md)

---

**Last Updated:** 2026-03-29 | **Version:** 1.0.0 | **Docs Version:** 1.0 | **Status:** Complete & Released
