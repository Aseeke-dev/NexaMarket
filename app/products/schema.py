from pydantic import BaseModel
from decimal import Decimal
from typing import Optional

class ProductOut(BaseModel):
    id: int
    store_id: int
    name: str
    description: Optional[str] = None
    price: Decimal
    quantity: int
    image_url: Optional[str] = None

    class Config:
        from_attributes = True