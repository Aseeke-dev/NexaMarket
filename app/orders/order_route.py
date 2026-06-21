from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session, joinedload
from app.core.database import SessionLocal
from .model import OrderItem, Order, OrderStatus
from .schema import OrderOut, OrderItemOut
from typing import List
from app.auth.utils import require_customer, require_vendor
from app.core.logger import logger
from app.store.model import Product, Store
from app.cart.tasks import process_cancellation_notifications, send_status_update_email
from .utils import manager
from app.auth.model import User

router = APIRouter(prefix='/order', tags=["Order"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get('/customer', response_model=List[OrderOut], status_code=status.HTTP_200_OK)
def get_order_history(
    db: Session = Depends(get_db),
    current_user = Depends(require_customer)
):
    orders = db.query(Order)\
        .options(joinedload(Order.items))\
        .filter(Order.user_id==current_user.id).all()
    logger.info(f"Order list viewed by: {current_user.email}")
    return orders

@router.get("/customer/{order_id}", response_model=OrderOut)
def get_order_details(
    order_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(require_customer)
):
    order = db.query(Order)\
        .options(joinedload(Order.items))\
        .filter(Order.id==order_id, Order.user_id==current_user.id).first()
    if not order:
        logger.info(f"Order not found {order_id} viewed by: {current_user.email}")
        raise HTTPException(status_code=404, detail="Order not found")
    logger.info(f"Order {order_id} viewed by: {current_user.email}")
    return order

@router.post("custome/{order_id}/cancel", status_code=status.HTTP_200_OK)
def cancel_order(
    order_id: int, 
    db: Session = Depends(get_db), 
    current_user = Depends(require_customer)
):
    
    order = db.query(Order)\
        .filter(Order.id == order_id, Order.user_id == current_user.id)\
        .options(joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.stores))\
        .with_for_update(of=Order)\
        .first()
        
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        
    if order.status == OrderStatus.cancelled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order is already cancelled")

    task_items_payload = []
    vendor_emails_set = set()

    try:
        
        for item in order.items:
        
            product = db.query(Product).filter(Product.id == item.product_id).with_for_update().first()
            
            if product:
                product.quantity += item.quantity
                
                task_items_payload.append({
                    "name": product.name,
                    "quantity": item.quantity
                })
                
                if product.stores and product.stores.user:
                    vendor_emails_set.add(product.stores.user.email)

        order.status = OrderStatus.cancelled
        db.commit()

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Cancellation transaction aborted: {str(e)}")

    process_cancellation_notifications.delay(
        order_id=order.id,
        customer_email=current_user.email,
        customer_name=getattr(current_user, "name", "Valued Customer"),
        items=task_items_payload,
        vendor_emails=list(vendor_emails_set)
    )

    return {"status": "success", "message": "Order successfully cancelled. Inventory restocked."}

@router.get('/vendor', response_model=list[OrderOut])
def get_vendor_order_history(
    db: Session = Depends(get_db),
    current_vendor = Depends(require_vendor)
):
    orders = db.query(Order)\
        .join(OrderItem, Order.id == OrderItem.order_id)\
        .join(Product, OrderItem.product_id == Product.id)\
        .join(Store, Product.store_id == Store.id)\
        .filter(Store.vendor_id == current_vendor.id)\
        .options(joinedload(Order.items))\
        .distinct()\
        .all()
        
    logger.info(f"Vendor order history viewed by vendor user: {current_vendor.email}")
    return orders

@router.get("/vendor/{order_id}", response_model=OrderOut)
def get_vendor_order_details(
    order_id: int,
    db: Session = Depends(get_db),
    current_vendor = Depends(require_vendor)
):
    order = db.query(Order)\
        .join(OrderItem, Order.id == OrderItem.order_id)\
        .join(Product, OrderItem.product_id == Product.id)\
        .join(Store, Product.store_id == Store.id)\
        .filter(Order.id == order_id, Store.vendor_id == current_vendor.id)\
        .options(
            joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.stores)
        )\
        .first()

    if not order:
        logger.info(f"Vendor Order {order_id} not found for vendor: {current_vendor.email}")
        raise HTTPException(status_code=404, detail="Order not found")

    order.items = [
        item for item in order.items 
        if item.product and item.product.stores and item.product.stores.vendor_id == current_vendor.id
    ]

    logger.info(f"Vendor Order {order_id} details viewed by vendor: {current_vendor.email}")
    return order

@router.patch("/{order_id}/status", status_code=status.HTTP_200_OK)
async def vendor_update_order_status(
    order_id: int,
    new_status: OrderStatus,
    db: Session = Depends(get_db),
    current_vendor = Depends(require_vendor)
):
    order = db.query(Order)\
        .join(OrderItem, Order.id == OrderItem.order_id)\
        .join(Product, OrderItem.product_id == Product.id)\
        .join(Store, Product.store_id == Store.id)\
        .filter(Order.id == order_id, Store.vendor_id == current_vendor.id)\
        .first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found or unauthorized")

    order.status = new_status
    db.commit()

    await manager.send_status_update(
        user_id=order.user_id,
        message={"order_id": order_id, "status": new_status, "message": f"Your order is now {new_status}!"}
    )

    customer = db.query(User).filter(User.id == order.user_id).first()
    
    if customer:
        send_status_update_email.delay(
        customer_email=customer.email,
        order_id=order.id,
        new_status=new_status.value
    )

    return {"status": "success", "message": f"Order status updated to {new_status}."}