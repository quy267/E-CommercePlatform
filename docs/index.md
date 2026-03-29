# E-Commerce Platform Documentation Index

**Project Status:** Phase 1 Foundation Complete (2026-03-29)

Quick navigation to all project documentation.

## Core Documentation

### [Code Standards](./code-standards.md)
Development guidelines and best practices.
- Language & framework (Python 3.11+, FastAPI, async/await)
- Project structure (domain-driven design)
- Naming conventions
- Database patterns (SQLAlchemy 2.0, asyncpg, no lazy loading)
- Testing standards (pytest, 90%+ coverage, TDD)
- Code quality expectations

### [System Architecture](./system-architecture.md)
System design and infrastructure overview.
- Domain-driven clean architecture (8 domains + 2 shared layers)
- Async data flow (HTTP → FastAPI → AsyncSession → PostgreSQL)
- Docker Compose services (6 services with health checks)
- Authentication & authorization (JWT + OAuth2)
- Payment integration (Stripe)
- Database optimization & indexing

### [Project Changelog](./project-changelog.md)
Release notes and feature history.
- v0.1.0 (2026-03-29): Phase 1 Foundation
- What's implemented vs. planned
- Version roadmap (0.1.0 ✓, 0.2.0+ in progress)

## Quick Reference

### Project Root
- [README.md](../README.md) — Project overview, quick start, tech stack

### Technologies
| Component | Version | Purpose |
|-----------|---------|---------|
| Python | 3.11+ | Language |
| FastAPI | >=0.115 | Web framework |
| PostgreSQL | 16 | Primary database |
| SQLAlchemy | 2.0+ | ORM (async) |
| asyncpg | 0.30+ | PostgreSQL driver |
| Redis | 7 | Cache & queue |
| Celery | 5.4+ | Task queue |
| Alembic | 1.14+ | Migrations |
| pytest | 8.3+ | Testing |

### Getting Started
1. **Setup:** See [README.md Quick Start](../README.md#quick-start)
2. **Standards:** Follow [Code Standards](./code-standards.md)
3. **Architecture:** Understand [System Architecture](./system-architecture.md)
4. **Testing:** Run `pytest --cov=src`

### Development Phases

| Phase | Domain | Status | Expected |
|-------|--------|--------|----------|
| 1 | Foundation | ✓ Done | 2026-03-29 |
| 2 | Auth | Planned | 2026-04-XX |
| 3 | Products | Planned | 2026-04-XX |
| 4 | Cart | Planned | 2026-05-XX |
| 5 | Orders | Planned | 2026-05-XX |
| 6 | Payments | Planned | 2026-05-XX |
| 7 | Inventory | Planned | 2026-06-XX |
| 8 | Reviews | Planned | 2026-06-XX |
| 9 | Notifications | Planned | 2026-06-XX |

### Key Folders
```
src/
├── core/              # Shared: config, exceptions, logging, security
├── infra/             # Infrastructure: database, cache, celery
├── domains/           # Business logic (auth, products, etc.) — phases 2-9
└── main.py           # FastAPI entry point

tests/                # Test suite with fixtures

alembic/              # Database migrations

docker-compose.yml    # Container orchestration
```

### Common Tasks

**Run application:**
```bash
docker-compose up -d
```

**Run tests:**
```bash
pytest --cov=src --cov-report=html
```

**Create migration:**
```bash
alembic revision --autogenerate -m "add users table"
alembic upgrade head
```

**Launch Celery worker:**
```bash
celery -A src.infra.celery_app:celery_app worker -l info
```

---

**Last Updated:** 2026-03-29 | **Version:** 0.1.0 | **Next Phase:** Auth (Phase 2)
