from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from .model import CartItem
from .schema import CartAdd, CartOut, CartItemOut
from app.core.database import SessionLocal
from app.auth.utils import require_customer
from app.store.model import Product as ProductModel
from app.core.logger import logger
from typing import List


router = APIRouter(prefix='/cart', tags=["Cart"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post('/add', response_model=CartOut, status_code=status.HTTP_200_OK)
async def Add_Item_to_Cart(item: CartAdd, db: Session = Depends(get_db), current_user = Depends(require_customer)):
    product = db.query(ProductModel).filter(ProductModel.id == item.product_id).first()

    if not product or product.quantity == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We're this product is no more available in this store. Kindly check another store"
        )
    
    cart_item = db.query(CartItem).filter(CartItem.product_id == item.product_id, CartItem.user_id == current_user.id).first()

    total_quantity = item.quantity
    if cart_item:
        total_quantity+=cart_item.quantity
    
    if total_quantity > product.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail= "The available quantity is less than your order"
        )
    
    if cart_item:
        cart_item.quantity = total_quantity
    else:
        cart_item = CartItem(
            user_id=current_user.id,
            product_id=item.product_id,
            quantity=item.quantity
        )
        logger.info(f"Added to cart: product {item.product_id} x{item.quantity} by {current_user.email}")
        db.add(cart_item)
    
    db.commit()
    db.refresh(cart_item)
    
    return cart_item

@router.get('/', response_model=List[CartItemOut])
async def get_cart(db: Session = Depends(get_db), current_user= Depends(require_customer)):
    cart_items = db.query(CartItem).filter(CartItem.user_id==current_user.id).all()
    logger.info(f"Cart viewed by: {current_user.email}")
    return cart_items

@router.put('/{product_id}', response_model=CartItemOut)
async def update_cart_item(
    product_id: int,
    item: CartAdd,
    db: Session = Depends(get_db),
    current_user = Depends(require_customer)
):
    cart_item = db.query(CartItem).filter(CartItem.user_id==current_user.id, CartItem.product_id==product_id).first()

    if not cart_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart Item not found"
        )
    
    total_quantity = cart_item.quantity
    total_quantity+=item.quantity
    
    product = db.query(ProductModel).filter(ProductModel.id == item.product_id).first()

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )
    
    if total_quantity > product.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot set quantity higher than available stock ({product.quantity})"
        )
    
    cart_item.quantity = total_quantity
    db.commit()
    db.refresh(cart_item)
    logger.info(f"Cart item updated by: {current_user.email}")
    return cart_item

@router.delete("/{product_id}")
def remove_from_cart(
    product_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(require_customer)
):
    cart_item = db.query(CartItem).filter(
        CartItem.user_id==current_user.id, CartItem.product_id==product_id
    ).first()

    if not cart_item:
        raise HTTPException(status_code=404, detail="Item not found in cart")

    db.delete(cart_item)
    db.commit()
    logger.info(f"Removed product {product_id} from cart by {current_user.email}")
    return {"message": "Item removed from cart"}