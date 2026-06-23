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

    async def refund_transaction(self, transaction_reference: str, amount_in_kobo: int):
        url = f"{PAYSTACK_BASE_URL}/refund"
        payload = {
            "transaction": transaction_reference,
            "amount": amount_in_kobo,
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=self.headers)
            return response.json()

    async def create_transfer_recipient(self, name: str, account_number: str, bank_code: str, currency: str = "NGN", type: str = "nuban"):
        url = f"{PAYSTACK_BASE_URL}/transferrecipient"
        payload = {
            "type": type,
            "name": name,
            "account_number": account_number,
            "bank_code": bank_code,
            "currency": currency,
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=self.headers)
            return response.json()

    async def transfer_to_recipient(self, amount_in_kobo: int, recipient_code: str, reason: str, reference: str):
        url = f"{PAYSTACK_BASE_URL}/transfer"
        payload = {
            "source": "balance",
            "amount": amount_in_kobo,
            "recipient": recipient_code,
            "reason": reason,
            "reference": reference,
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=self.headers)
            return response.json()