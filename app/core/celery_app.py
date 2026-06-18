from celery import Celery

# Initialize Celery using Redis as both the broker and result backend
celery_app = Celery(
    "nexa_market_tasks",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/0",
    include=["app.cart.tasks"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)