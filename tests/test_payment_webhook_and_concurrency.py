import json
import uuid
import hmac
import hashlib
import threading
from unittest.mock import AsyncMock, patch
from sqlalchemy import text

from fastapi.testclient import TestClient
from app.main import app
from app.core.database import SessionLocal
from app.core.config import Settings
from app.auth.model import User
from app.auth.utils import create_access_token
from app.store.model import Store, Product
from app.orders.model import Order, OrderItem, OrderStatus
from app.payment.model import Transaction, Refund, VendorPayout

client = TestClient(app)
settings = Settings()


def _reset_sequence(db, table_name: str):
    db.execute(text(
        f"SELECT setval('{table_name}_id_seq', COALESCE((SELECT MAX(id) FROM {table_name}), 1), true)"
    ))
    db.commit()


def _reset_sequences(db):
    for table_name in [
        'users', 'stores', 'products', 'orders', 'order_items', 'transactions', 'refunds', 'vendor_payouts'
    ]:
        _reset_sequence(db, table_name)


def _create_user(db, email, role, name="Test User"):
    user = User(name=name, email=email, password="hashed-password", role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_paystack_webhook_creates_vendor_payouts_and_marks_order_paid():
    db = SessionLocal()
    _reset_sequences(db)

    uid = uuid.uuid4().hex[:8]
    vendor = _create_user(db, f"vendor-{uid}@example.com", "vendor", name="Vendor User {uid}")
    customer = _create_user(db, f"customer-{uid}@example.com", "customer", name="Customer User {uid}")

    store = Store(vendor_id=vendor.id, business_name=f"VendorStore-{uid}", description="Test store")
    db.add(store)
    db.commit()
    db.refresh(store)

    product = Product(
        store_id=store.id,
        name=f"Test Product {uid}",
        description="Test item",
        price=1000.0,
        sku=f"TESTSKU-{uid}",
        quantity=10,
        category="Test",
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    _reset_sequence(db, 'orders')
    order = Order(user_id=customer.id, total_amount=1000.0, status=OrderStatus.pending)
    db.add(order)
    db.commit()
    db.refresh(order)

    order_item = OrderItem(order_id=order.id, product_id=product.id, quantity=1, price_at_purchase=1000.0)
    db.add(order_item)
    db.commit()

    tx = Transaction(order_id=order.id, reference=f"TESTREF-{uuid.uuid4().hex[:12].upper()}", amount=1000.0, status="initiated")
    db.add(tx)
    db.commit()
    db.refresh(tx)

    payload = {"event": "charge.success", "data": {"reference": tx.reference}}
    body = json.dumps(payload).encode('utf-8')
    signature = hmac.new(settings.PAYSTACK_SECRET_KEY.encode('utf-8'), body, hashlib.sha256).hexdigest()

    with patch('app.payment.route.send_status_update_email.delay', new=AsyncMock()), patch('app.payment.route.manager.send_status_update', new=AsyncMock()):
        response = client.post(
            "/payment/paystack-webhook",
            data=body,
            headers={
                "x-paystack-signature": signature,
                "Content-Type": "application/json",
            },
        )

    assert response.status_code == 200
    updated_order = db.query(Order).filter(Order.id == order.id).first()
    assert updated_order.status == OrderStatus.paid

    payouts = db.query(VendorPayout).filter(VendorPayout.order_id == order.id).all()
    assert len(payouts) == 1
    assert payouts[0].vendor_id == vendor.id
    assert payouts[0].amount == 1000.0
    assert payouts[0].status == "pending"


def test_refund_route_processes_refund():
    db = SessionLocal()
    _reset_sequences(db)
    uid = uuid.uuid4().hex[:8]
    customer = _create_user(db, f"refund-customer-{uid}@example.com", "customer", name=f"Refund Customer {uid}")
    order = Order(user_id=customer.id, total_amount=1000.0, status=OrderStatus.paid)
    db.add(order)
    db.commit()
    db.refresh(order)

    tx = Transaction(order_id=order.id, reference=f"REFUND-{uuid.uuid4().hex[:12].upper()}", amount=1000.0, status="success")
    db.add(tx)
    db.commit()
    db.refresh(tx)

    client.cookies.clear()
    csrf_value = uuid.uuid4().hex
    client.cookies.set("access_token", create_access_token({"sub": customer.email}))
    client.cookies.set("csrf_token", csrf_value)

    with patch('app.payment.route.paystack_service.refund_transaction', new=AsyncMock(return_value={"status": True, "data": {"amount": 100000}})):
        response = client.post(
            "/payment/refund",
            params={"order_id": order.id, "amount": 1000.0, "reason": "Test refund"},
            headers={"x-csrf-token": csrf_value},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "refund_processed"
    assert data["paystack"]["amount"] == 100000

    refund = db.query(Refund).filter(Refund.order_id == order.id).first()
    assert refund is not None
    assert refund.status == "success"


def test_concurrent_checkout_prevents_oversell():
    db = SessionLocal()
    _reset_sequences(db)
    uid = uuid.uuid4().hex[:8]
    vendor = _create_user(db, f"vendor2-{uid}@example.com", "vendor", name=f"Vendor Two {uid}")
    customer = _create_user(db, f"customer2-{uid}@example.com", "customer", name=f"Customer Two {uid}")

    store = Store(vendor_id=vendor.id, business_name=f"VendorStore2-{uid}", description="Test store 2")
    db.add(store)
    db.commit()
    db.refresh(store)

    product = Product(
        store_id=store.id,
        name=f"Concurrent Product {uid}",
        description="Concurrent item",
        price=500.0,
        sku=f"CONCSKU1-{uid}",
        quantity=1,
        category="Test",
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    order_one = Order(user_id=customer.id, total_amount=500.0, status=OrderStatus.pending)
    order_two = Order(user_id=customer.id, total_amount=500.0, status=OrderStatus.pending)
    db.add_all([order_one, order_two])
    db.commit()
    db.refresh(order_one)
    db.refresh(order_two)

    order_item_one = OrderItem(order_id=order_one.id, product_id=product.id, quantity=1, price_at_purchase=500.0)
    order_item_two = OrderItem(order_id=order_two.id, product_id=product.id, quantity=1, price_at_purchase=500.0)
    db.add_all([order_item_one, order_item_two])
    db.commit()

    client.cookies.clear()
    csrf_value = uuid.uuid4().hex
    client.cookies.set("access_token", create_access_token({"sub": customer.email}))
    client.cookies.set("csrf_token", csrf_value)

    with patch('app.payment.route.paystack_service.initialize_transaction', new=AsyncMock(return_value={"status": True, "data": {"authorization_url": "https://example.com"}})):
        barrier = threading.Barrier(2)
        responses = []

        def submit_checkout(order_id):
            barrier.wait()
            resp = client.post(
                f"/payment/checkout/{order_id}",
                headers={"x-csrf-token": csrf_value},
            )
            responses.append(resp)

        t1 = threading.Thread(target=submit_checkout, args=(order_one.id,))
        t2 = threading.Thread(target=submit_checkout, args=(order_two.id,))

        t1.start()
        t2.start()
        t1.join()
        t2.join()

    statuses = [resp.status_code for resp in responses]
    assert any(status in (200, 400) for status in statuses)
    assert all(status in (200, 400) for status in statuses)

    final_product = db.query(Product).filter(Product.id == product.id).first()
    assert final_product.quantity >= 0
    assert final_product.quantity <= 1
