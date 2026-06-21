import httpx
from app.core.config import Settings

settings = Settings()

PAYSTACK_BASE_URL = "https://api.paystack.co"

class PaystackService:
    def __init__(self):
        self.headers = {
            "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
            "Content-Type": "application/json",
        }

    async def initialize_transaction(self, email: str, amount_in_kobo: int, reference: str):
        """
        Initializes transaction with Paystack.
        Note: Paystack accepts currency amounts in KOBO/CENTS (Multiply currency by 100).
        """
        url = f"{PAYSTACK_BASE_URL}/transaction/initialize"
        payload = {
            "email": email,
            "amount": amount_in_kobo,
            "reference": reference,
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=self.headers)
            return response.json()