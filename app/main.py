from fastapi import FastAPI
from .core.database import engine, Base
from .auth.route import router as auth_router
from starlette.middleware.sessions import SessionMiddleware
from app.core.config import Settings

Base.metadata.create_all(bind=engine)

settings = Settings()

app = FastAPI()

app.add_middleware(
    SessionMiddleware, 
    secret_key=settings.SECRET_KEY, # Used to securely encrypt your backend cookies
    max_age=1800 # 30 minutes lifespan
)

app.include_router(auth_router)

