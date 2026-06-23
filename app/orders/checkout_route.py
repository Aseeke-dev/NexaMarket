from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.auth.utils import require_customer
from app.cart.model import CartItem
from app.orders.model import Order, OrderItem, OrderStatus
from app.store.model import Product
from app.cart.tasks import process_order_notifications
from decimal import Decimal

router = APIRouter(prefix="/checkout", tags=["Checkout"])

def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()

@router.post("/", status_code=status.HTTP_201_CREATED)
async def checkout_cart(db: Session = Depends(get_db), current_user = Depends(require_customer)):
    
    cart_items = db.query(CartItem).filter(CartItem.user_id == current_user.id).all()
    if not cart_items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your shopping cart is empty")
        
    total_amount = Decimal("0.0")
    task_items_payload = []
    vendor_emails_set = set()
    
    try:
        new_order = Order(user_id=current_user.id, total_amount=0.0, status="pending")
        db.add(new_order)
        db.flush()
        
        for item in cart_items:
            product = db.query(Product).filter(Product.id == item.product_id).with_for_update().first()
            
            if not product:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
                
            if product.quantity < item.quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail=f"Insufficient stock for product: {product.name}. Only {product.quantity} left."
                )
                 
            product.quantity -= item.quantity
    
            item_total_price = Decimal(str(product.price)) * item.quantity
            total_amount += item_total_price
            
            order_item = OrderItem(
                order_id=new_order.id,
                product_id=product.id,
                quantity=item.quantity,
                price_at_purchase=float(product.price)
            )
            db.add(order_item)
            task_items_payload.append({
                "name": product.name,
                "quantity": item.quantity,
                "price": float(product.price)
            })
            
            if product.stores and product.stores.user:
                vendor_emails_set.add(product.stores.user.email)
                
        new_order.total_amount = float(total_amount)
        # Keep order as pending until payment verification is completed
        new_order.status = OrderStatus.pending
        db.query(CartItem).filter(CartItem.user_id == current_user.id).delete()
        db.commit()
        
    except Exception as e:
        db.rollback()
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Checkout execution failed: {str(e)}")

    
    process_order_notifications.delay(
        order_id=new_order.id,
        customer_email=current_user.email,
        customer_name=getattr(current_user, "name", "Valued Customer"),
        total_amount=float(total_amount),
        items=task_items_payload,
        vendor_emails=list(vendor_emails_set)
    )
    
    return {
        "status": "success", 
        "message": "Order successfully created! Invoice is processing in background.", 
        "order_id": new_order.id
    }