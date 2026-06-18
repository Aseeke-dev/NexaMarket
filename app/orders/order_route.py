from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session, joinedload
from app.core.database import SessionLocal
from .model import OrderItem, Order, OrderStatus
from .schema import OrderOut, OrderItemOut
from typing import List
from app.auth.utils import require_customer, require_vendor
from app.core.logger import logger
from app.store.model import Product, Store
from app.cart.tasks import process_cancellation_notifications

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
    # 1. Fetch the order ensuring it belongs to the user and is still pending/paid (cannot cancel already cancelled orders)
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
        # 2. Iterate through items to restock inventory units
        for item in order.items:
            # Safely query and lock the product row to re-add stock units
            product = db.query(Product).filter(Product.id == item.product_id).with_for_update().first()
            
            if product:
                product.quantity += item.quantity  # 💡 Restock the items back to the vendor
                
                task_items_payload.append({
                    "name": product.name,
                    "quantity": item.quantity
                })
                
                if product.stores and product.stores.user:
                    vendor_emails_set.add(product.stores.user.email)

        # 3. Update the global order status flag
        order.status = OrderStatus.cancelled
        db.commit()

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Cancellation transaction aborted: {str(e)}")

    # 4. 💡 ASYNC TRIGGER: Hand over email loops entirely to Celery/Redis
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
    # Query orders, but join down to the Store table to filter by the vendor_id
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
    # 1. Fetch the order wrapper and load items along with their nested product and stores relationships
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

    # 2. Filter out items belonging to other vendors
    order.items = [
        item for item in order.items 
        if item.product and item.product.stores and item.product.stores.vendor_id == current_vendor.id
    ]

    logger.info(f"Vendor Order {order_id} details viewed by vendor: {current_vendor.email}")
    return order