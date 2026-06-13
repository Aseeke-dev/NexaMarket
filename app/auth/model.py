from sqlalchemy import Integer, String, Enum, Column, Boolean
import enum
from app.core.database import Base

class RoleEnum(str, enum.Enum):
    vendor = "vendor"
    customer = "customer"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, nullable=False, index=True)
    name = Column(String)
    email = Column(String, unique=True, index=True)
    password = Column(String)
    role = Column(Enum(RoleEnum), default="customer")
    is_verified = Column(Boolean, default=False)