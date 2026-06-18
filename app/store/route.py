from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Response
import os
import uuid
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from app.core.database import SessionLocal
from app.core.logger import logger
from sqlalchemy.orm import Session
from app.core.config import Settings
from app.auth.utils import require_vendor
from .model import Product, Store
from .schema import ProductOut

router = APIRouter(prefix='/catalogue', tags=['Catalogue'])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


settings = Settings()

UPLOAD_DIR = "upload/product_image"
os.makedirs(UPLOAD_DIR, exist_ok=True)

router.mount('/upload', StaticFiles(directory='upload'), 'upload')
ALLOWED_EXTENSIONS = {'image/png', 'image/jpeg', 'image/jpg'}


@router.post('/product', response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(name: str = Form(...), description: str = Form(...), price: float = Form(...), quantity: int = Form(...), sku: str = Form(...), store_name: str = Form(...), category: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db), current_user = Depends(require_vendor)):
    store = db.query(Store).filter(Store.business_name == store_name, Store.vendor_id==current_user.id).first()
    if not store:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Store name does not exist. Kindly create store and and add product'
        )
    
    product = db.query(Product).filter(Product.sku == sku).first()
    
    if product and product.sku == sku and product.name == name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Product already exists. Try updating it'
        )
    
    if file.content_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File type not allowed. Kindly upload another image"
        )
    
    file_extension = file.filename.split('.')[-1]
    unique_filename = f"{uuid.uuid4()}.{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)

    try:
        content = await file.read()
        with open(file_path, 'wb') as f:
            f.write(content)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fail to save picture"
            )
    finally:
        await file.close()

    image_url = f"/upload/product_image/{unique_filename}"

    new_product = Product(store_id = store.id, name=name, description=description, price=price, sku=sku, quantity=quantity, category=category, image_url=image_url)

    db.add(new_product)
    db.commit()
    db.refresh(new_product)

    logger.info(f"New store created: {new_product.name}")
    
    return new_product


@router.get('/products', response_model=List[ProductOut])
async def get_my_products(db: Session = Depends(get_db), current_user = Depends(require_vendor)):
    """Return all products belonging to stores owned by the current vendor."""
    products = db.query(Product).join(Store).filter(Store.vendor_id == current_user.id).all()
    return products


@router.put('/product/{product_id}', response_model=ProductOut)
async def update_product(product_id: int, name: Optional[str] = Form(None), description: Optional[str] = Form(None), price: Optional[float] = Form(None), quantity: Optional[int] = Form(None), sku: Optional[str] = Form(None), category: Optional[str] = Form(None), file: Optional[UploadFile] = File(None), db: Session = Depends(get_db), current_user = Depends(require_vendor)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Product not found')

    # Ensure the vendor owns the store for this product
    store = db.query(Store).filter(Store.id == product.store_id, Store.vendor_id == current_user.id).first()
    if not store:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Not authorized to update this product')

    # Update fields if provided
    if name is not None:
        product.name = name
    if description is not None:
        product.description = description
    if price is not None:
        product.price = price
    if quantity is not None:
        product.quantity = quantity
    if sku is not None:
        # ensure unique sku or same as existing
        existing = db.query(Product).filter(Product.sku == sku, Product.id != product.id).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='SKU already in use')
        product.sku = sku
    if category is not None:
        product.category = category

    # Handle image replacement
    if file is not None:
        if file.content_type not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='File type not allowed')

        file_extension = file.filename.split('.')[-1]
        unique_filename = f"{uuid.uuid4()}.{file_extension}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)

        try:
            content = await file.read()
            with open(file_path, 'wb') as f:
                f.write(content)
        except Exception:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail='Fail to save picture')
        finally:
            await file.close()

        # remove old image file if present
        try:
            if product.image_url:
                # image_url stored as /upload/product_image/<filename>
                old_filename = Path(product.image_url).name
                old_path = os.path.join(UPLOAD_DIR, old_filename)
                if os.path.exists(old_path):
                    os.remove(old_path)
        except Exception:
            logger.exception('Failed removing old product image')

        product.image_url = f"/upload/product_image/{unique_filename}"

    db.add(product)
    db.commit()
    db.refresh(product)

    return product


@router.delete('/product/{product_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product_id: int, db: Session = Depends(get_db), current_user = Depends(require_vendor)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Product not found')

    store = db.query(Store).filter(Store.id == product.store_id, Store.vendor_id == current_user.id).first()
    if not store:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Not authorized to delete this product')

    # delete image file if exists
    try:
        if product.image_url:
            filename = Path(product.image_url).name
            path = os.path.join(UPLOAD_DIR, filename)
            if os.path.exists(path):
                os.remove(path)
    except Exception:
        logger.exception('Failed removing product image on delete')

    db.delete(product)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)