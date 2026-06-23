from sqlalchemy import Integer, String, Enum, Column, Boolean, ForeignKey
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base
from sqlalchemy import DateTime, Boolean as SA_Boolean
from datetime import datetime

class RoleEnum(str, enum.Enum):
    vendor = "vendor"
    customer = "customer"
    admin = "admin"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, nullable=False, index=True)
    name = Column(String)
    email = Column(String, unique=True, index=True)
    password = Column(String)
    role = Column(Enum(RoleEnum), default="customer")
    is_verified = Column(Boolean, default=False)
    bank_name = Column(String, nullable=True)
    bank_account_number = Column(String, nullable=True)
    bank_code = Column(String, nullable=True)
    recipient_code = Column(String, nullable=True)
    stores = relationship("Store", back_populates='user')
    orders = relationship("Order", back_populates="user")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token = Column(String, unique=True, nullable=False)
    revoked = Column(SA_Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

#ismailadebayo672@gmail.com