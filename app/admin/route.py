from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from app.core.database import SessionLocal
from app.auth.utils import require_admin, require_csrf_header
from app.orders.model import Order, OrderItem, OrderStatus
from app.payment.model import VendorPayout
from app.auth.model import User
from app.payment.service import PaystackService
from app.core.config import Settings
import uuid
from app.cart.tasks import send_status_update_email
from app.orders.utils import manager

router = APIRouter(prefix='/admin', tags=['Admin'])
settings = Settings()
paystack_service = PaystackService()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get('/orders')
async def get_all_orders(db: Session = Depends(get_db), current_admin: User = Depends(require_admin)):
    orders = db.query(Order).options(joinedload(Order.items)).all()
    return orders


@router.get('/orders/{order_id}')
async def get_order_detail(order_id: int, db: Session = Depends(get_db), current_admin: User = Depends(require_admin)):
    order = db.query(Order).options(joinedload(Order.items)).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    return order


# @router.patch('/orders/{order_id}/status')
# async def admin_set_order_status(order_id: int, new_status: OrderStatus, db: Session = Depends(get_db), current_admin: User = Depends(require_admin)):
#     order = db.query(Order).filter(Order.id == order_id).first()
#     if not order:
#         raise HTTPException(status_code=404, detail='Order not found')

#     order.status = new_status
#     db.commit()
#     return {'status': 'success', 'message': f'Order status updated to {new_status}', 'order_id': order.id}

@router.patch('/orders/{order_id}/status', status_code=status.HTTP_200_OK)
async def admin_update_order_status(
    order_id: int,
    new_status: OrderStatus,
    db: Session = Depends(get_db),
    current_admin = Depends(require_admin),
    csrf_token: str = Depends(require_csrf_header),
):
    order = db.query(Order).filter(Order.id == order_id).first()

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


@router.get('/vendor-payouts')
async def get_all_vendor_payouts(db: Session = Depends(get_db), current_admin: User = Depends(require_admin)):
    payouts = db.query(VendorPayout).all()
    return payouts


@router.post('/vendor-payouts/{payout_id}/disburse')
async def disburse_vendor_payout(
    payout_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
    csrf_token: str = Depends(require_csrf_header),
):
    payout = db.query(VendorPayout).filter(VendorPayout.id == payout_id).first()
    if not payout:
        raise HTTPException(status_code=404, detail='Payout not found')
    if payout.status != 'pending':
        raise HTTPException(status_code=400, detail='Payout has already been processed')

    vendor = db.query(User).filter(User.id == payout.vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail='Vendor not found')
    if not vendor.bank_account_number or not vendor.bank_code:
        raise HTTPException(status_code=400, detail='Vendor bank details are required for payout disbursement')

    if not vendor.recipient_code:
        recipient_res = await paystack_service.create_transfer_recipient(
            name=vendor.name or vendor.email,
            account_number=vendor.bank_account_number,
            bank_code=vendor.bank_code,
        )

        if not recipient_res.get('status'):
            raise HTTPException(status_code=400, detail=f"Could not create vendor recipient: {recipient_res.get('message')}")

        vendor.recipient_code = recipient_res['data']['recipient_code']
        db.commit()

    transfer_ref = f"TRANSFER-{uuid.uuid4().hex[:12].upper()}"
    transfer_res = await paystack_service.transfer_to_recipient(
        amount_in_kobo=int(payout.amount * 100),
        recipient_code=vendor.recipient_code,
        reason=f"Vendor payout for order {payout.order_id}",
        reference=transfer_ref,
    )

    if not transfer_res.get('status'):
        raise HTTPException(status_code=400, detail=f"Transfer failed: {transfer_res.get('message')}")

    payout.status = 'paid'
    payout.transfer_code = transfer_res['data'].get('reference') or transfer_res['data'].get('transfer_code')
    payout.payload = transfer_res['data']
    db.commit()

    return {
        'status': 'paid',
        'payout_id': payout.id,
        'transfer': payout.transfer_code,
        'detail': transfer_res['data'],
    }
