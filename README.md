# NexaMarket

## Overview

NexaMarket is a FastAPI-based multi-vendor e-commerce backend built for marketplace workflows. It supports customer checkout, vendor payouts, admin order management, seller storefronts, product search, and third-party payment gateway integration.

This documentation is intended for frontend developers and third-party integrators.

---

## Tech Stack

- **Framework:** FastAPI
- **Database:** PostgreSQL with SQLAlchemy ORM
- **Authentication:** JWT in secure cookies, refresh tokens, CSRF protection, role-based access control
- **Caching / Tokens:** Redis
- **Background jobs:** Celery
- **Payment integration:** Paystack
- **Logging:** Custom logger via `app.core.logger`
- **Metrics:** Prometheus-compatible metrics endpoint `/metrics`
- **API documentation:** FastAPI Swagger at `/docs` and ReDoc at `/redoc`

---

## Architecture

### Application layers

- `app/main.py` -- application entry point and middleware registration
- `app/auth/` -- user registration, login, session cookies, token refresh, password reset, verification, OAuth login
- `app/products/` -- public product listing and search endpoints
- `app/store/` -- vendor store and product management
- `app/cart/` -- shopping cart operations
- `app/orders/` -- order lifecycle for customers, vendors, and cancellation
- `app/payment/` -- checkout initiation, Paystack webhook handling, refunds, vendor payout endpoints
- `app/admin/` -- admin-only order and payout management
- `app/core/` -- database, configuration, middleware, rate limiting, CSRF, Redis client
- `app/payment/service.py` -- outbound Paystack API integration

# NexaMarket API Documentation

API documentation for frontend integration and third-party services is available in `API_DOCUMENTATION.md`.

- OpenAPI docs are available at `/docs` when the server is running.
- Read the application architecture, authentication model, and endpoint details in `API_DOCUMENTATION.md`.
