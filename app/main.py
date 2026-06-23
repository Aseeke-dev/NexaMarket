from fastapi import FastAPI
from .core.database import engine, Base
from .auth.route import router as auth_router
from starlette.middleware.sessions import SessionMiddleware
from app.core.config import Settings
from app.store.store_route import router as store_router
from app.store.route import router as product_management_router
from .cart.route import router as cart_router
from app.orders.checkout_route import router as checkout_router
from app.orders.order_route import router as order_router
from app.products.route import router as product_router
from app.orders.track_order_route import router as track_order_route
from app.payment.route import router as payment_router
from app.admin.route import router as admin_router
from app.core.middleware import CSRFMiddleware
from fastapi import Response

Base.metadata.create_all(bind=engine)

settings = Settings()

app = FastAPI()

app.add_middleware(
    SessionMiddleware, 
    secret_key=settings.SECRET_KEY, # Used to securely encrypt your backend cookies
    max_age=1800 # 30 minutes lifespan
)

# CSRF, rate limiting and basic metrics middleware
app.add_middleware(CSRFMiddleware)


@app.get('/metrics')
def metrics():
    import importlib
    try:
        pc = importlib.import_module('prometheus_client')
        data = pc.generate_latest()
        media = getattr(pc, 'CONTENT_TYPE_LATEST', 'text/plain')
    except Exception:
        data = b""
        media = "text/plain"
    return Response(content=data, media_type=media)

app.include_router(auth_router)
app.include_router(store_router)
app.include_router(product_management_router)
app.include_router(cart_router)
app.include_router(checkout_router)
app.include_router(order_router)
app.include_router(product_router)
app.include_router(track_order_route)
app.include_router(payment_router)
app.include_router(admin_router)
