from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request, Response
from starlette.responses import JSONResponse
from app.core.database import redis_client
from app.core.config import Settings
import jwt
from prometheus_client import Counter

settings = Settings()

# Simple Prometheus counters
REQUEST_COUNTER = Counter('http_requests_total', 'Total HTTP requests', ['method', 'endpoint', 'status'])


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Rate limiting
        identifier = None
        token = request.cookies.get('access_token')
        if token:
            try:
                payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
                identifier = payload.get('sub')
            except Exception:
                identifier = request.client.host
        else:
            identifier = request.client.host

        key = f"rate:{identifier}:{request.url.path}"
        try:
            current = redis_client.incr(key)
            if current == 1:
                redis_client.expire(key, 60)
            if current > 120:
                return JSONResponse(status_code=429, content={"detail": "Too many requests"})
        except Exception:
            pass

        # CSRF check for unsafe methods (skip for public auth endpoints)
        public_endpoints = {'/auth/login', '/auth/singup', '/auth/verify-account', '/auth/forget-password', '/auth/reset-password'}
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.url.path not in public_endpoints:
                access = request.cookies.get('access_token')
                if access:
                    header_token = request.headers.get('x-csrf-token')
                    cookie_token = request.cookies.get('csrf_token')
                    if not header_token or not cookie_token or header_token != cookie_token:
                    #if not cookie_token:
                        return JSONResponse(status_code=403, content={"detail": "Missing or invalid CSRF token"})

        response = await call_next(request)

        # Update metrics
        try:
            REQUEST_COUNTER.labels(method=request.method, endpoint=request.url.path, status=response.status_code).inc()
        except Exception:
            pass

        return response
