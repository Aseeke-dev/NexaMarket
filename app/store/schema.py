from pydantic import BaseModel, field_validator

class StoreCreate(BaseModel):
    business_name: str
    description: str

    @field_validator("business_name", "description")
    def validate_non_empty(cls, v, field):
        if not v.strip():
            raise ValueError(f"{field.name} must not be empty")
        return v

class ProductCreate(BaseModel):
    name: str
    description: str
    price: float
    quantity: int
    sku: str
    category: str
    store_id: int

    @field_validator("price")
    def validate_price(cls, v):
        if v <= 0:
            raise ValueError("Price must be greater than 0")
        return v

    @field_validator("quantity")
    def validate_stock(cls, v):
        if v < 0:
            raise ValueError("Stock cannot be negative")
        return v

    @field_validator("name", "description", "category")
    def validate_non_empty(cls, v, field):
        if not v.strip():
            raise ValueError(f"{field.name} must not be empty")
        return v

class StoreOut(StoreCreate):
    id: int
    vendor_id: int

class ProductOut(ProductCreate):
    id: int
    store_id: int