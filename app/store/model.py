from app.core.database import Base
from sqlalchemy import Column, String, ForeignKey, Integer, Text, Numeric, Index, func, text
from sqlalchemy.orm import relationship

class Store(Base):
    __tablename__ = 'stores'
    id = Column(Integer, primary_key=True, index=True)
    vendor_id = Column(Integer, ForeignKey("users.id"))
    business_name = Column(String, unique=True, index=True)
    description = Column(Text)
    user = relationship("User", back_populates="stores")
    products = relationship("Product", back_populates='stores')

class Product(Base):
    __tablename__ = 'products'

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id"))
    name = Column(String)
    description = Column(Text)
    price = Column(Numeric(10, 0))
    sku = Column(String, unique=True)
    quantity = Column(Integer, default=0)
    category = Column(String)
    image_url = Column(String)
    stores = relationship("Store", back_populates="products")

    cart = relationship("CartItem", back_populates='product')

    __table_args__ = (
        Index(
            'idx_product_search_vector',
            func.to_tsvector(text('english'), name + ' ' + func.coalesce(description, '')),
            postgresql_using='gin'
        ),
    )