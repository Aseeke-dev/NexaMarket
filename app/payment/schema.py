from pydantic import BaseModel
from typing import Optional

class VendorPayoutOut(BaseModel):
    id: int
    vendor_id: int
    order_id: int
    amount: float
    status: str
    transfer_code: Optional[str]
    reference: str
    payload: Optional[dict]
    created_at: Optional[str]

    model_config = {
        "from_attributes": True
    }
