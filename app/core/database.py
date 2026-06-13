from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from .config import Settings
import redis

# Connects to your local Redis server instance
# decode_responses=True is crucial: it automatically converts Redis bytes back into Python strings
redis_client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)

setting = Settings()

engine = create_engine(setting.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()