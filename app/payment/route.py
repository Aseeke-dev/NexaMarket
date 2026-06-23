import hmac
import hashlib
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.orders.model import Order, OrderStatus
from .model import Transaction, Refund, VendorPayout
from .schema import VendorPayoutOut
from .service import PaystackService
from app.auth.utils import require_customer, require_vendor
from app.auth.model import User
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


@router.get('/vendor/payouts', response_model=list[VendorPayoutOut])
async def get_vendor_payouts(db: Session = Depends(get_db), current_vendor = Depends(require_vendor)):
    payouts = db.query(VendorPayout).filter(VendorPayout.vendor_id == current_vendor.id).all()
    return payouts


@router.get('/vendor/payouts/{payout_id}', response_model=VendorPayoutOut)
async def get_vendor_payout_detail(payout_id: int, db: Session = Depends(get_db), current_vendor = Depends(require_vendor)):
    payout = db.query(VendorPayout).filter(VendorPayout.id == payout_id, VendorPayout.vendor_id == current_vendor.id).first()
    if not payout:
        raise HTTPException(status_code=404, detail="Payout not found")
    return payout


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
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        
        tx.status = "success"
        tx.raw_payload = event_data
        order.status = OrderStatus.paid

        db.commit()

        customer = db.query(User).filter(User.id == order.user_id).first()
        if customer:
            send_status_update_email.delay(customer_email=customer.email, order_id=order.id, new_status='paid')

        await manager.send_status_update(
            user_id=order.user_id,
            message={
                "order_id": order.id,
                "status": "paid",
                "message": "Payment verified successfully! Your order is now confirmed."
            }
        )

        # Create vendor payout records for each vendor involved in the order
        for item in order.items:
            product = item.product
            if not product or not product.stores or not product.stores.user:
                continue
            vendor_id = product.stores.user.id
            vendor_amount = item.quantity * item.price_at_purchase
            payout_reference = f"PAYOUT-{uuid.uuid4().hex[:12].upper()}"
            existing = db.query(VendorPayout).filter(VendorPayout.order_id == order.id, VendorPayout.vendor_id == vendor_id).first()
            if existing:
                continue
            payout = VendorPayout(
                vendor_id=vendor_id,
                order_id=order.id,
                amount=vendor_amount,
                status="pending",
                reference=payout_reference,
            )
            db.add(payout)
        db.commit()

    return {"status": "webhook captured cleanly"}


@router.post('/refund')
async def request_refund(order_id: int, amount: float, reason: str | None = None, db: Session = Depends(get_db), current_user = Depends(require_customer)):
    tx = db.query(Transaction).filter(Transaction.order_id == order_id, Transaction.status == "success").first()
    if not tx:
        raise HTTPException(status_code=404, detail="Successful transaction not found for order")

    refund = Refund(transaction_id=tx.id, order_id=order_id, amount=amount, reason=reason, status="requested")
    db.add(refund)
    db.commit()
    db.refresh(refund)

    amount_in_kobo = int(amount * 100)
    res_data = await paystack_service.refund_transaction(tx.reference, amount_in_kobo)
    if not res_data.get("status"):
        refund.status = "failed"
        db.commit()
        raise HTTPException(status_code=400, detail=f"Refund failed: {res_data.get('message')}")

    refund.status = "success"
    db.commit()

    return {
        "status": "refund_processed",
        "refund_id": refund.id,
        "paystack": res_data.get("data", {})
    }