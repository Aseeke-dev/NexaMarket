# NexaMarket API Documentation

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

### Data flow

1. Customer adds items to cart.
2. Customer checks out, creating a pending order.
3. Customer initiates payment via Paystack checkout.
4. Paystack webhook verifies the charge and updates the order status to `paid`.
5. Vendor payout records are created for each vendor involved in the order.
6. Admins can view orders and disburse vendor payouts.
7. Refresh tokens and CSRF tokens keep sessions secure.

---

## Security Model

### Authentication

- Users authenticate via `/auth/login` using OAuth2 password form data.
- Upon login, the app issues these cookies:
  - `access_token` (HttpOnly, JWT access token)
  - `refresh_token` (HttpOnly, JWT refresh token)
  - `csrf_token` (non-HttpOnly cookie for CSRF validation)
- Protected routes rely on the `access_token` cookie.
- Refresh tokens are persisted in database for revocation.

### CSRF protection

- Unsafe methods (`POST`, `PUT`, `PATCH`, `DELETE`) require the `x-csrf-token` header when an `access_token` cookie is present.
- The header value must match the `csrf_token` cookie value.

### Role-based authorization

- `customer` -- can manage cart, checkout, order history, refunds
- `vendor` -- can view vendor orders and payouts
- `admin` -- can manage all orders and approve vendor payouts

---

## HTTP Headers and Cookies

### Required headers

- `Content-Type: application/json` for JSON requests
- `x-csrf-token: <csrf_token>` for unsafe methods on authenticated endpoints
- `x-paystack-signature: <signature>` for Paystack webhooks

### Cookies

- `access_token` -- session JWT access token
- `refresh_token` -- JWT refresh token for renewing session
- `csrf_token` -- token used for CSRF verification

---

## API Endpoints

### `/auth`

#### `POST /auth/singup`

- Registers a new user and sends a verification OTP via email.
- Request body: `UserSignUp`
- Response: success message
- Public endpoint

#### `POST /auth/verify-account`

- Verifies OTP code emailed during signup.
- Request body: `VerifyAccountSubmit`
- Response: success message
- Public endpoint

#### `POST /auth/login`

- Logs in a user with `username` and `password`.
- Request Content-Type: `application/x-www-form-urlencoded`
- Form fields: `grant_type`, `username`, `password`, `scope`, `client_id`, `client_secret`
- Response sets cookies: `access_token`, `refresh_token`, `csrf_token`
- Response body: `{"message": "Login successful"}`

#### `GET /auth/profile`

- Returns the current authenticated user profile.
- Requires `access_token` cookie.
- Response: user info including `id`, `name`, `email`, `role`

#### `GET /auth/google/login`

- Redirects browser to Google OAuth consent flow.
- Public endpoint

#### `GET /auth/google/callback`

- Completes Google OAuth callback, issues `access_token` cookie.
- Query param: `code`

#### `POST /auth/logout`

- Revokes refresh token and clears cookies.
- Requires current session cookies.

#### `POST /auth/refresh`

- Refreshes the `access_token` cookie using valid `refresh_token`.
- Requires `refresh_token` cookie.

#### `POST /auth/forget_password`

- Sends password reset email with token.
- Request body: `ForgetPassword`

#### `POST /auth/reset-password`

- Resets password using a token query parameter.
- Request body fields: `new_password`, query `token`

---

### `/products`

#### `GET /products/`

- Lists marketplace products.
- Query params: `skip`, `limit`
- Public endpoint

#### `GET /products/search`

- Full-text search across product `name` and `description`.
- Required query param: `q`
- Optional pagination: `skip`, `limit`
- Public endpoint

#### `GET /products/category/{category_name}`

- Lists products filtered by category.
- Query params: `skip`, `limit`
- Public endpoint

---

### `/store`

#### `POST /store/`

- Creates a new vendor store.
- Requires authenticated vendor or admin
- Request body: `StoreOut` or equivalent store creation schema

#### `POST /store/product`

- Adds a new product to a vendor store.
- Requires authenticated vendor

#### `GET /store/products`

- Lists products belonging to the current store/vendor.

#### `PUT /store/product/{product_id}`

- Updates a product owned by the vendor.
- Requires authenticated vendor

#### `DELETE /store/product/{product_id}`

- Removes a vendor product.
- Requires authenticated vendor

---

### `/cart`

#### `POST /cart/add`

- Adds a product to the customer cart.
- Request body: `CartAdd`
- Requires authenticated customer

#### `GET /cart/`

- Returns current customer cart items.
- Requires authenticated customer

#### `PUT /cart/{product_id}`

- Updates quantity for a cart item.
- Request body: `CartAdd`
- Requires authenticated customer

#### `DELETE /cart/{product_id}`

- Removes a cart item.
- Requires authenticated customer

---

### `/checkout`

#### `POST /checkout/`

- Converts current cart into a pending order.
- Requires authenticated customer
- Response includes `order_id` and confirmation message

---

### `/order`

#### `GET /order/customer`

- Returns current customer order history.
- Requires authenticated customer

#### `GET /order/customer/{order_id}`

- Returns order details for a customer order.
- Requires authenticated customer

#### `POST /order/custome/{order_id}/cancel`

- Cancels a customer order and restocks inventory.
- Requires authenticated customer

#### `GET /order/vendor`

- Returns orders relevant to the authenticated vendor.
- Requires authenticated vendor

#### `GET /order/vendor/{order_id}`

- Returns vendor-specific order details.
- Requires authenticated vendor

---

### `/payment`

#### `POST /payment/checkout/{order_id}`

- Initiates Paystack checkout for a pending order.
- Requires authenticated customer
- Response contains `checkout_url` and payment `reference`

#### `GET /payment/vendor/payouts`

- Vendor can list their payouts.
- Requires authenticated vendor

#### `GET /payment/vendor/payouts/{payout_id}`

- Returns a single payout detail for the current vendor.
- Requires authenticated vendor

#### `POST /payment/paystack-webhook`

- Paystack asynchronous webhook endpoint.
- Validates `x-paystack-signature` and processes `charge.success` events.
- No authentication cookie required.

#### `POST /payment/refund`

- Requests a refund for a successfully paid order.
- Query params: `order_id`, `amount`, `reason` (optional)
- Requires authenticated customer

---

### `/admin`

#### `GET /admin/orders`

- Lists all marketplace orders.
- Requires authenticated admin

#### `GET /admin/orders/{order_id}`

- Gets a single order detail.
- Requires authenticated admin

#### `PATCH /admin/orders/{order_id}/status`

- Updates order status.
- Requires authenticated admin
- Query param: `new_status` with values: `pending`, `paid`, `cancelled`, `processing`, `shipped`, `delivered`
- Requires `x-csrf-token` header if using cookies for auth

#### `GET /admin/vendor-payouts`

- Lists all vendor payout requests.
- Requires authenticated admin

#### `POST /admin/vendor-payouts/{payout_id}/disburse`

- Disburses a vendor payout via Paystack transfer.
- Requires authenticated admin
- Requires `x-csrf-token` header

---

## Third-party integration details

### Paystack

- Checkout initialization happens in `/payment/checkout/{order_id}`.
- Webhook verification happens in `/payment/paystack-webhook`.
- Vendor disbursements use Paystack transfer APIs.
- Webhook authenticity is enforced by comparing `x-paystack-signature` with the computed HMAC-SHA256 signature.

### Email

- OTP verification email is sent during signup.
- Password reset email is sent through `/auth/forget_password`.
- Notification emails are queued with Celery tasks.

---

## Frontend integration notes

### Authentication flow

1. `POST /auth/login` with form data.
2. Read and store response cookies from `Set-Cookie` headers.
3. Use `access_token` cookie for authenticated requests.
4. For unsafe requests, include `x-csrf-token` header matching `csrf_token` cookie.
5. Use `POST /auth/refresh` when the access token expires.
6. Use `POST /auth/logout` to clear cookies.

### Swagger UI

- Open the app at `/docs` to explore OpenAPI documentation.
- Use the `x-csrf-token` header in Swagger for protected `POST`, `PATCH`, and `DELETE` admin routes.

### Common response patterns

- `200 OK` on success with JSON body.
- `201 Created` for resource creation.
- `400 Bad Request` for validation or business rule failures.
- `401 Unauthorized` when authentication fails.
- `403 Forbidden` when authorization or CSRF validation fails.
- `404 Not Found` when resources are missing.

---

## Local development tips

- Set `COOKIE_SECURE=False` in the `.env` file when testing on `http://localhost:8000`.
- Ensure Redis is available for rate limiting and OTP storage.
- Ensure Celery is running for background email and notification tasks.
- Use `alembic upgrade head` when schemas change.

---

## Useful endpoints

- Swagger UI: `GET /docs`
- ReDoc: `GET /redoc`
- Metrics: `GET /metrics`

---

## Notes

- The API uses cookie-based JWT session management rather than bearer authorization headers.
- CSRF protection is enforced only once a valid `access_token` cookie exists for unsafe operations.
- Admin-only endpoints are under `/admin` and require the current user role to be `admin`.
