from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.auth.utils import require_vendor
from app.core.database import SessionLocal
from .model import Store
from .schema import StoreCreate, StoreOut
from app.core.logger import logger

router = APIRouter(prefix='/store', tags=["Store"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/", status_code=status.HTTP_201_CREATED, response_model=StoreOut)
async def create_store(store: StoreCreate, db: Session = Depends(get_db), current_user = Depends(require_vendor)):

    existing_store = db.query(Store).filter(Store.business_name == store.business_name).first()

    if existing_store:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Business name already exist"
        )

    new_store = Store(vendor_id = current_user.id, **store.model_dump())
    db.add(new_store)
    db.commit()
    db.refresh(new_store)

    logger.info(f"New store created: {new_store.business_name}")

    return new_store