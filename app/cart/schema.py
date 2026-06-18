from pydantic import BaseModel, ConfigDict
from app.store.schema import ProductOut

class CartAdd(BaseModel):
    product_id: int
    quantity: int

class CartOut(BaseModel):
    id: int
    product_id: int
    quantity: int

    model_config = ConfigDict(from_attributes=True)

class CartItemOut(BaseModel):
    id: int
    quantity: int
    product: ProductOut

    model_config = ConfigDict(from_attributes=True)