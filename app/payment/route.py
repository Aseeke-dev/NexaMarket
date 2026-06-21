import hmac
import hashlib
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.orders.model import Order, OrderStatus
from .model import Transaction
from .service import PaystackService
from app.auth.utils import require_customer
from app.core.config import Settings
import uuid
from app.orders.utils import manager
from app.cart.tasks import send_status_update_email

router = APIRouter(prefix='/payment', tags=['Payments'])
settings = Settings()
paystack_service = PaystackService()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/checkout/{order_id}")
async def checkout_order(order_id: int, db: Session = Depends(get_db), current_user = Depends(require_customer)):
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == current_user.id).with_for_update().first()
    
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != OrderStatus.pending:
        raise HTTPException(status_code=400, detail="Order is already processed or expired")

    # Generate a secure unique tracking payment reference code
    tx_reference = f"NEXA-{uuid.uuid4().hex[:12].upper()}"
    amount_in_kobo = int(order.total_amount * 100)

    res_data = await paystack_service.initialize_transaction(current_user.email, amount_in_kobo, tx_reference)
    
    if not res_data.get("status"):
        raise HTTPException(status_code=400, detail="Failed to initialize payment gateway gateway")

    new_tx = Transaction(order_id=order.id, reference=tx_reference, amount=order.total_amount, status="initiated")
    db.add(new_tx)
    db.commit()

    return {"checkout_url": res_data["data"]["authorization_url"], "reference": tx_reference}


@router.post("/paystack-webhook")
async def paystack_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Asynchronous Webhook processing worker endpoint.
    Paystack signs event objects headers using your Secret Key to prove authenticity.
    """
    payload_body = await request.body()
    paystack_signature = request.headers.get("x-paystack-signature")
    
    if not paystack_signature:
        raise HTTPException(status_code=401, detail="Missing origin webhook token key")

    computed_signature = hmac.new(
        settings.PAYSTACK_SECRET_KEY.encode('utf-8'),
        payload_body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed_signature, paystack_signature):
        raise HTTPException(status_code=401, detail="Tampered payload signature rejected")
    event_data = await request.json()
    
    if event_data.get("event") == "charge.success":
        data = event_data["data"]
        tx_reference = data["reference"]
        
        tx = db.query(Transaction).filter(Transaction.reference == tx_reference).first()
        if not tx or tx.status == "success":
            return {"status": "already processed or ignored"}
        
        order = db.query(Order).filter(Order.id == tx.order_id).first()
        
        
        tx.status = "success"
        tx.raw_payload = event_data
        order.status = OrderStatus.paid

        db.commit()

        send_status_update_email.delay(customer_email='oyekunleajani88@gmail.com',order_id=order.id, new_status='paid')

        await manager.send_status_update(
            user_id=order.user_id,
            message={
                "order_id": order.id,
                "status": "paid",
                "message": "Payment verified successfully! Your order is now confirmed."
            }
        )

    return {"status": "webhook captured cleanly"}